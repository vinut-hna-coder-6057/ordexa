
import os
import logging
import httpx

from mcp.server import MCPServer

mcp = MCPServer("Ordexa")
logger = logging.getLogger("ordexa-mcp-server")

API_BASE_URL = os.getenv(
    "ORDEXA_API_BASE_URL",
    "http://127.0.0.1:8002"
)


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
    Search Ordexa restaurants by city, cuisine,
    minimum rating, availability and price band.
    """

    if not 0 <= min_rating <= 5:
        raise ValueError("Rating must be between 0 and 5")

    if not 1 <= max_price_band <= 4:
        raise ValueError("Price band must be between 1 and 4")

    if not 1 <= limit <= 50:
        raise ValueError("Limit must be between 1 and 50")

    restaurants = []

    try:
        async with httpx.AsyncClient(timeout=15) as client:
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
    Get the complete menu for a restaurant using its ID.
    Returns restaurant details and available dishes.
    """

    if not restaurant_id.strip():
        raise ValueError("Restaurant ID cannot be empty")

    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get(
            f"{API_BASE_URL}/api/v1/restaurants/{restaurant_id}/menu"
        )

    if response.status_code == 404:
        raise ValueError(
            f"Restaurant {restaurant_id} was not found"
        )

    response.raise_for_status()

    return response.json()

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

    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(
            f"{API_BASE_URL}/api/v1/cart/items",
            json={
                "dish_id": dish_id,
                "quantity": quantity
            }
        )

    response.raise_for_status()

    return response.json()

@mcp.tool()
async def view_cart() -> dict:
    """
    Retrieve the customer's current shopping cart,
    including items, quantities and total price.
    """

    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get(
            f"{API_BASE_URL}/api/v1/cart"
        )

    response.raise_for_status()

    return response.json()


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
        async with httpx.AsyncClient(timeout=15) as client:
            cart_response = await client.get(f"{API_BASE_URL}/api/v1/cart")
            if cart_response.is_error:
                return _cart_removal_api_error(cart_response)
            cart = cart_response.json()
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
            return updated_cart.json()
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
    if response.status_code in (400, 404, 422) and isinstance(detail, str):
        return {"status": "error", "error": detail}
    return {
        "status": "error",
        "error": f"Commerce API returned HTTP {response.status_code}",
    }

@mcp.tool()
async def preview_order(delivery_address: str) -> dict:
    """
    Preview the order, including items, pricing
    and confirmation details, before placing it.
    """

    if not delivery_address.strip():
        raise ValueError("Delivery address cannot be empty")

    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(
            f"{API_BASE_URL}/api/v1/orders/preview",
            json={
                "delivery_address": delivery_address
            }
        )

    response.raise_for_status()

    return response.json()

@mcp.tool()
async def place_order(
    confirmation_id: str,
    big_order_ack: bool = False
) -> dict:
    """
    Place an order using a valid preview confirmation.
    The customer must explicitly approve checkout
    before the agent calls this tool.
    """

    if not confirmation_id.strip():
        raise ValueError("Confirmation ID cannot be empty")

    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(
            f"{API_BASE_URL}/api/v1/orders",
            json={
                "confirmation_id": confirmation_id,
                "big_order_ack": big_order_ack
            }
        )

    response.raise_for_status()

    return response.json()

@mcp.tool()
async def track_order(order_id: str) -> dict:
    """
    Retrieve the current status and details of an order.
    """

    if not order_id.strip():
        raise ValueError("Order ID cannot be empty")

    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get(
            f"{API_BASE_URL}/api/v1/orders/{order_id}"
        )

    response.raise_for_status()

    return response.json()

@mcp.tool()
async def cancel_order(order_id: str) -> dict:
    """
    Request cancellation of an existing order.
    Only cancel after the customer explicitly confirms.
    """

    if not order_id.strip():
        raise ValueError("Order ID cannot be empty")

    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(
            f"{API_BASE_URL}/api/v1/orders/{order_id}/cancel"
        )

    response.raise_for_status()

    return response.json()

if __name__ == "__main__":
    mcp.run()
