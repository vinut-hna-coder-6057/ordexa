
import os
import logging
import sys
import json
import math
from contextvars import ContextVar
from pathlib import Path
import httpx

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.security import decode_access_token
from app.config import cors_origins, load_environment, normalize_commerce_api_base_url, production_mode
from mcp_server.config import remote_http_settings
from mcp_server.health import CommerceReadinessMiddleware
from mcp_server.responses import (
    cancellation_response as validate_cancellation_response,
    cancellation_preview_response as validate_cancellation_preview_response,
    cart_response as validate_cart_response,
    menu_response as validate_menu_response,
    order_response as validate_order_response,
    preview_response as validate_preview_response,
)
from mcp.server.mcpserver import MCPServer

mcp = MCPServer("Ordexa")
logger = logging.getLogger("ordexa-mcp-server")

load_environment()
_configured_api_base = os.getenv("ORDEXA_API_BASE_URL")
API_BASE_URL = (
    normalize_commerce_api_base_url(
        _configured_api_base,
        production=production_mode(),
    )
    if _configured_api_base or production_mode()
    else "http://127.0.0.1:8002"
)
_request_access_token: ContextVar[str | None] = ContextVar(
    "ordexa_mcp_access_token", default=None
)


def _commerce_headers() -> dict[str, str]:
    token = _request_access_token.get() or os.getenv("ORDEXA_ACCESS_TOKEN")
    if not token:
        return {}
    decode_access_token(token)
    return {"Authorization": f"Bearer {token}"}


@mcp.tool()
async def search_restaurants(
    city: str = "",
    cuisine: str = "",
    min_rating: float = 0,
    open_only: bool = False,
    max_price_band: int = 4,
    limit: int = 10
) -> dict:
    """
    Search Ordexa restaurants by city, cuisine, minimum rating, restaurant
    open status, and broad restaurant price band. The restaurant open status
    does not establish availability of any individual dish. A price band is
    not a dish price or order total; inspect menu results for actual dish
    prices and dietary/allergen metadata.
    """

    if not 0 <= min_rating <= 5:
        raise ValueError("Rating must be between 0 and 5")

    if not 1 <= max_price_band <= 4:
        raise ValueError("Price band must be between 1 and 4")

    if not 1 <= limit <= 50:
        raise ValueError("Limit must be between 1 and 50")

    restaurants = []

    try:
        async with httpx.AsyncClient(timeout=15, headers=_commerce_headers()) as client:
            offset = 0
            while True:
                response = await client.get(
                    f"{API_BASE_URL}/api/v1/restaurants",
                    params={"limit": 100, "offset": offset},
                )
                response.raise_for_status()
                payload = response.json()

                if isinstance(payload, list):
                    restaurants = payload
                    break

                if not isinstance(payload, dict):
                    raise ValueError("Unexpected restaurant search response")

                # The Commerce API returns a paginated `results` envelope.
                # Keep accepting `restaurants` for older API response shapes.
                page = payload.get("restaurants", payload.get("results"))
                if not isinstance(page, list):
                    raise ValueError("Unexpected restaurant search response")

                restaurants.extend(page)
                total = payload.get("total")
                if not page or total is None or len(restaurants) >= total:
                    break

                offset += len(page)
    except Exception:
        logger.exception("MCP tool search_restaurants failed")
        raise

    results = []

    for restaurant in restaurants:
        if city and city.casefold() not in restaurant["city"].casefold():
            continue

        if cuisine and cuisine.casefold() not in restaurant["cuisine"].casefold():
            continue

        if restaurant["rating"] < min_rating:
            continue

        if open_only and not restaurant["is_open"]:
            continue

        if restaurant["price_band"] > max_price_band:
            continue

        results.append(restaurant)

    return {
        "count": min(len(results), limit),
        "restaurants": results[:limit]
    }


@mcp.tool()
async def get_menu(restaurant_id: str) -> dict:
    """
    Get the complete catalog menu for a restaurant using its ID. Each dish
    includes catalog fields such as price, veg_type, jain_friendly, allergens,
    and prep_minutes. Use the actual returned fields to check the customer's
    constraints; never infer vegetarian or Jain status from a name. An empty
    allergens array means no known allergens are declared in this catalog,
    not allergen-free or cross-contact safe. Missing or malformed allergen
    data is unknown. The dataset has no per-dish availability field, so a
    restaurant being open does not mean each dish is currently available.
    """

    if not restaurant_id.strip():
        raise ValueError("Restaurant ID cannot be empty")

    async with httpx.AsyncClient(timeout=15, headers=_commerce_headers()) as client:
        response = await client.get(
            f"{API_BASE_URL}/api/v1/restaurants/{restaurant_id}/menu"
        )

    if response.status_code == 404:
        raise ValueError(
            f"Restaurant {restaurant_id} was not found"
        )

    response.raise_for_status()

    return validate_menu_response(response.json())

@mcp.tool()
async def add_to_cart(
    dish_id: str,
    quantity: int = 1
) -> dict:
    """
    Add a dish to the customer's shopping cart.
    Requires a valid dish ID and quantity.
    """

    if not dish_id.strip():
        raise ValueError("Dish ID cannot be empty")

    if not 1 <= quantity <= 20:
        raise ValueError("Quantity must be between 1 and 20")

    async with httpx.AsyncClient(timeout=15, headers=_commerce_headers()) as client:
        before_response = await client.get(f"{API_BASE_URL}/api/v1/cart")
        before_response.raise_for_status()
        before = validate_cart_response(before_response.json())
        if not _is_complete_cart(before):
            return {
                "status": "error",
                "error": "The current Commerce cart could not be verified; no item was added.",
            }
        before_item = next(
            (item for item in before["items"] if item["dish_id"] == dish_id),
            None,
        )
        previous_quantity = before_item["quantity"] if before_item else 0
        response = await client.post(
            f"{API_BASE_URL}/api/v1/cart/items",
            json={
                "dish_id": dish_id,
                "quantity": quantity
            }
        )

    error_result = _commerce_error_result(response)
    if error_result is not None:
        return error_result

    updated_cart = validate_cart_response(response.json())
    if not _is_complete_cart(updated_cart):
        return {
            "status": "error",
            "error": "Commerce returned incomplete cart data; the add could not be verified.",
        }
    added_item = next(
        (item for item in updated_cart["items"] if item["dish_id"] == dish_id),
        None,
    )
    if added_item is None or added_item["quantity"] < previous_quantity + quantity:
        return {
            "status": "error",
            "error": "Commerce did not confirm the requested dish and quantity in the cart.",
        }
    return updated_cart


def _is_complete_cart(value) -> bool:
    if not isinstance(value, dict):
        return False
    items = value.get("items")
    item_count = value.get("item_count")
    total = value.get("total")
    if not isinstance(items, list) or not isinstance(item_count, int) or isinstance(item_count, bool):
        return False
    if not isinstance(total, (int, float)) or isinstance(total, bool) or not math.isfinite(total) or total < 0:
        return False
    quantities = [
        item.get("quantity")
        for item in items
        if isinstance(item, dict)
        and isinstance(item.get("quantity"), int)
        and not isinstance(item.get("quantity"), bool)
        and item.get("quantity") > 0
    ]
    return len(quantities) == len(items) and sum(quantities) == item_count

@mcp.tool()
async def view_cart() -> dict:
    """
    Retrieve the customer's current shopping cart,
    including items, quantities and total price.
    """

    async with httpx.AsyncClient(timeout=15, headers=_commerce_headers()) as client:
        response = await client.get(
            f"{API_BASE_URL}/api/v1/cart"
        )

    response.raise_for_status()

    return validate_cart_response(response.json())


@mcp.tool()
async def remove_from_cart(
    dish_id: str,
    quantity: int = 1,
    remove_all: bool = False,
) -> dict:
    """Remove units of a dish from the cart and return its updated contents.

    Use the dish ID from the current cart. The default removes one unit.
    Set remove_all only when the customer explicitly asks to remove all
    quantities of that dish.
    """
    if not dish_id.strip():
        return {"status": "error", "error": "Dish ID cannot be empty"}
    if not 1 <= quantity <= 20:
        return {
            "status": "error",
            "error": "Quantity must be between 1 and 20",
        }

    try:
        async with httpx.AsyncClient(timeout=15, headers=_commerce_headers()) as client:
            cart_response = await client.get(f"{API_BASE_URL}/api/v1/cart")
            if cart_response.is_error:
                return _cart_removal_api_error(cart_response)
            cart = validate_cart_response(cart_response.json())
            item = next(
                (entry for entry in cart["items"] if entry["dish_id"] == dish_id),
                None,
            )
            if item is None:
                return {"status": "error", "error": "Dish is not in the cart"}

            current_quantity = item["quantity"]
            if quantity > current_quantity and not remove_all:
                return {
                    "status": "error",
                    "error": (
                        f"Cannot remove {quantity}; only "
                        f"{current_quantity} in the cart"
                    ),
                }

            if remove_all or quantity == current_quantity:
                response = await client.delete(
                    f"{API_BASE_URL}/api/v1/cart/items/{dish_id}"
                )
            else:
                response = await client.patch(
                    f"{API_BASE_URL}/api/v1/cart/items/{dish_id}",
                    json={"quantity": current_quantity - quantity},
                )

            if response.is_error:
                return _cart_removal_api_error(response)

            updated_cart = await client.get(f"{API_BASE_URL}/api/v1/cart")
            if updated_cart.is_error:
                return _cart_removal_api_error(updated_cart)
            return validate_cart_response(updated_cart.json())
    except httpx.RequestError as error:
        logger.exception("MCP tool remove_from_cart could not reach Commerce API")
        return {
            "status": "error",
            "error": f"Commerce API network request failed ({type(error).__name__})",
        }


def _cart_removal_api_error(response: httpx.Response) -> dict:
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        detail = None
    if isinstance(detail, dict):
        detail = detail.get("message")
    if response.status_code in (400, 404, 422) and isinstance(detail, str):
        return {"status": "error", "error": detail}
    return {
        "status": "error",
        "error": f"Commerce API returned HTTP {response.status_code}",
    }


def _commerce_error_result(response: httpx.Response) -> dict | None:
    if not response.is_error:
        return None
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        detail = None
    code = None
    if isinstance(detail, dict):
        code = detail.get("code")
        detail = detail.get("message")
    if response.status_code in (400, 404, 422) and isinstance(detail, str):
        result = {"status": "error", "error": detail}
        if isinstance(code, str):
            result["code"] = code
        return result
    response.raise_for_status()
    return {"status": "error", "error": f"Commerce API returned HTTP {response.status_code}"}


_CITY_ONLY_ADDRESSES = {
    "bengaluru", "bangalore", "mumbai", "delhi", "new delhi",
    "hyderabad", "chennai", "pune",
}


def _normalized_address(value: str) -> str:
    return " ".join("".join(char.casefold() if char.isalnum() else " " for char in value).split())


def _valid_coordinates(latitude, longitude) -> bool:
    return (
        isinstance(latitude, (int, float))
        and not isinstance(latitude, bool)
        and isinstance(longitude, (int, float))
        and not isinstance(longitude, bool)
        and math.isfinite(latitude)
        and math.isfinite(longitude)
        and -90 <= latitude <= 90
        and -180 <= longitude <= 180
    )

@mcp.tool()
async def preview_order(
    delivery_address: str = "",
    delivery_latitude: float | None = None,
    delivery_longitude: float | None = None,
) -> dict:
    """
    Preview the order, including items, pricing
    and confirmation details, before placing it. If delivery_address is
    omitted, use the authenticated customer's saved Commerce profile address.
    """

    address = delivery_address.strip() if isinstance(delivery_address, str) else ""
    headers = _commerce_headers()
    async with httpx.AsyncClient(timeout=15, headers=headers) as client:
        if not address:
            profile_response = await client.get(f"{API_BASE_URL}/api/v1/users/me")
            profile_response.raise_for_status()
            profile = profile_response.json()
            address = (
                profile.get("delivery_address", "").strip()
                if isinstance(profile, dict)
                and isinstance(profile.get("delivery_address"), str)
                else ""
            )

    normalized_address = _normalized_address(address)
    if len(address) < 5 or normalized_address.removesuffix(" india") in _CITY_ONLY_ADDRESSES:
        return {
            "status": "needs_clarification",
            "code": "delivery_address_incomplete",
            "message": (
                "Please provide the street or locality and any house/building details. "
                "A city name alone is not enough to create an order preview."
            ),
        }

    coordinate_warning = (delivery_latitude is not None or delivery_longitude is not None) and not _valid_coordinates(
        delivery_latitude, delivery_longitude
    )
    if coordinate_warning:
        # Keep the preview possible, but make the missing ETA explicit. Never
        # repair invalid coordinates or infer replacement values.
        delivery_latitude = None
        delivery_longitude = None

    async with httpx.AsyncClient(timeout=15, headers=headers) as client:
        response = await client.post(
            f"{API_BASE_URL}/api/v1/orders/preview",
            json={
                "delivery_address": address,
                "delivery_latitude": delivery_latitude,
                "delivery_longitude": delivery_longitude,
            }
        )

    error_result = _commerce_error_result(response)
    if error_result is not None:
        return error_result

    result = validate_preview_response(response.json())
    if coordinate_warning and isinstance(result, dict):
        result["eta_available"] = False
        result["travel_minutes"] = None
        result["eta_minutes"] = None
        result["distance_km"] = None
        result["eta_unavailable_reason"] = (
            "The supplied destination coordinates were invalid or incomplete; no ETA was calculated."
        )
    return result

@mcp.tool()
async def place_order(
    confirmation_id: str
) -> dict:
    """
    Place an order using a valid preview confirmation.
    The customer must explicitly approve checkout
    before the agent calls this tool.
    """

    if not confirmation_id.strip():
        raise ValueError("Confirmation ID cannot be empty")

    async with httpx.AsyncClient(timeout=20, headers=_commerce_headers()) as client:
        response = await client.post(
            f"{API_BASE_URL}/api/v1/orders",
            json={
                "confirmation_id": confirmation_id
            }
        )

    error_result = _commerce_error_result(response)
    if error_result is not None:
        return error_result

    return validate_order_response(response.json(), "placed order")

@mcp.tool()
async def track_order(order_id: str) -> dict:
    """
    Retrieve the current status and details of an order.
    """

    if not order_id.strip():
        raise ValueError("Order ID cannot be empty")

    async with httpx.AsyncClient(timeout=15, headers=_commerce_headers()) as client:
        response = await client.get(
            f"{API_BASE_URL}/api/v1/orders/{order_id}"
        )

    response.raise_for_status()

    return validate_order_response(response.json(), "tracked order")

@mcp.tool()
async def preview_cancellation(order_id: str) -> dict:
    """Create a server-side preview and confirmation token for cancelling an order."""
    if not order_id.strip():
        raise ValueError("Order ID cannot be empty")
    async with httpx.AsyncClient(timeout=15, headers=_commerce_headers()) as client:
        response = await client.post(
            f"{API_BASE_URL}/api/v1/orders/{order_id}/cancellation-preview"
        )
    error_result = _commerce_error_result(response)
    if error_result is not None:
        return error_result
    return validate_cancellation_preview_response(response.json())


@mcp.tool()
async def confirm_cancellation(order_id: str, confirmation_id: str) -> dict:
    """Confirm cancellation using the exact token returned by preview_cancellation."""
    if not order_id.strip():
        raise ValueError("Order ID cannot be empty")
    if not confirmation_id.strip():
        raise ValueError("Confirmation ID cannot be empty")
    async with httpx.AsyncClient(timeout=15, headers=_commerce_headers()) as client:
        response = await client.post(
            f"{API_BASE_URL}/api/v1/orders/{order_id}/cancellation-confirmation",
            json={"confirmation_id": confirmation_id},
        )
    error_result = _commerce_error_result(response)
    if error_result is not None:
        return error_result
    return validate_cancellation_response(response.json())

class BearerTokenMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path") not in ("/mcp", "/mcp/"):
            await self.app(scope, receive, send)
            return

        header_values = dict(scope.get("headers", []))
        authorization = header_values.get(b"authorization", b"").decode("latin-1")
        scheme, _, token = authorization.partition(" ")
        try:
            if scheme.lower() != "bearer" or not token:
                raise ValueError("Bearer token required")
            decode_access_token(token)
        except Exception:
            body = json.dumps({"detail": "A valid bearer token is required"}).encode()
            await send({
                "type": "http.response.start",
                "status": 401,
                "headers": [(b"content-type", b"application/json"), (b"www-authenticate", b"Bearer")],
            })
            await send({"type": "http.response.body", "body": body})
            return

        marker = _request_access_token.set(token)
        try:
            await self.app(scope, receive, send)
        finally:
            _request_access_token.reset(marker)


if __name__ == "__main__":
    if os.getenv("ORDEXA_MCP_TRANSPORT", "stdio").casefold() == "streamable-http":
        import uvicorn
        from app.security import jwt_secret
        from mcp.server.transport_security import TransportSecuritySettings

        jwt_secret()
        mcp_host, mcp_port, allowed_hosts = remote_http_settings()
        remote_app = mcp.streamable_http_app(
            transport_security=TransportSecuritySettings(
                allowed_hosts=allowed_hosts,
                allowed_origins=cors_origins(),
            ),
        )
        remote_app.add_middleware(
            CommerceReadinessMiddleware,
            commerce_api=API_BASE_URL,
        )
        remote_app.add_middleware(BearerTokenMiddleware)
        uvicorn.run(
            remote_app,
            host=mcp_host,
            port=mcp_port,
            log_level="info",
        )
    else:
        mcp.run(transport="stdio")
