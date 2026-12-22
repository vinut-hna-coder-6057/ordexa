
import os
import httpx

from mcp.server import MCPServer

mcp = MCPServer("Ordexa")

API_BASE_URL = os.getenv(
    "ORDEXA_API_BASE_URL",
    "http://127.0.0.1:8000"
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

    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get(
            f"{API_BASE_URL}/api/v1/restaurants"
        )
        response.raise_for_status()

    payload = response.json()

    restaurants = (
        payload if isinstance(payload, list)
        else payload["restaurants"]
    )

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
