from datetime import datetime, timezone
from decimal import Decimal
from secrets import token_urlsafe
from time import monotonic

from app.services import cart_service
from app.data.loader import load_restaurants


# Configuration
CONFIRMATION_EXPIRY_SECONDS = 300
BIG_ORDER_THRESHOLD = Decimal("2000")
DELIVERY_FEE = Decimal("0.00")

# Temporary in-memory storage
_pending_confirmations = {}
_orders = {}


def _money(value):
    return Decimal(str(value)).quantize(Decimal("0.01"))


def _get_current_cart():
    cart = cart_service.get_cart()

    if not cart["items"]:
        raise ValueError("Your cart is empty")

    restaurant_ids = {
        item["restaurant_id"]
        for item in cart["items"]
    }

    if len(restaurant_ids) != 1:
        raise ValueError(
            "All items in an order must belong to one restaurant"
        )

    restaurant_id = next(iter(restaurant_ids))

    restaurant = next(
        (
            item for item in load_restaurants()
            if item["id"] == restaurant_id
        ),
        None
    )

    if restaurant is None:
        raise LookupError("Restaurant not found")

    if not restaurant["is_open"]:
        raise ValueError("Restaurant is currently closed")

    return cart, restaurant


def _cart_snapshot(cart, restaurant):
    """
    Creates a stable snapshot of the cart.
    This is used to ensure the cart has not changed
    after the customer previews the order.
    """

    return {
        "restaurant_id": restaurant["id"],
        "items": sorted(
            [
                {
                    "dish_id": item["dish_id"],
                    "quantity": item["quantity"],
                    "unit_price": str(_money(item["unit_price"]))
                }
                for item in cart["items"]
            ],
            key=lambda item: item["dish_id"]
        )
    }


def preview_order(delivery_address):
    if not delivery_address or not delivery_address.strip():
        raise ValueError("Delivery address is required")

    cart, restaurant = _get_current_cart()

    subtotal = _money(cart["total"])
    delivery_fee = DELIVERY_FEE
    total = subtotal + delivery_fee

    confirmation_id = token_urlsafe(24)

    snapshot = _cart_snapshot(cart, restaurant)

    _pending_confirmations[confirmation_id] = {
        "snapshot": snapshot,
        "delivery_address": delivery_address.strip(),
        "restaurant_name": restaurant["name"],
        "items": cart["items"],
        "item_count": cart["item_count"],
        "subtotal": float(subtotal),
        "delivery_fee": float(delivery_fee),
        "total": float(total),
        "expires_at": monotonic() + CONFIRMATION_EXPIRY_SECONDS
    }

    return {
        "confirmation_id": confirmation_id,
        "expires_in_seconds": CONFIRMATION_EXPIRY_SECONDS,
        "delivery_address": delivery_address.strip(),
        "restaurant_name": restaurant["name"],
        "items": cart["items"],
        "item_count": cart["item_count"],
        "subtotal": float(subtotal),
        "delivery_fee": float(delivery_fee),
        "total": float(total),
        "requires_big_order_ack": total > BIG_ORDER_THRESHOLD
    }


def place_order(confirmation_id, big_order_ack=False):
    confirmation = _pending_confirmations.get(confirmation_id)

    if confirmation is None:
        raise LookupError(
            "Invalid or already used confirmation ID"
        )

    if monotonic() > confirmation["expires_at"]:
        del _pending_confirmations[confirmation_id]
        raise ValueError("Order confirmation has expired")

    if (
        confirmation["total"] > BIG_ORDER_THRESHOLD
        and not big_order_ack
    ):
        raise ValueError(
            "Orders above ₹2,000 require explicit acknowledgement"
        )

    current_cart, restaurant = _get_current_cart()

    current_snapshot = _cart_snapshot(
        current_cart,
        restaurant
    )

    if current_snapshot != confirmation["snapshot"]:
        raise ValueError(
            "Your cart has changed. Please preview your order again."
        )

    # Create order
    order_id = "ORD-" + token_urlsafe(8)

    order = {
        "order_id": order_id,
        "confirmation_id": confirmation_id,
        "status": "placed",
        "delivery_address": confirmation["delivery_address"],
        "restaurant_name": confirmation["restaurant_name"],
        "items": confirmation["items"],
        "item_count": confirmation["item_count"],
        "subtotal": confirmation["subtotal"],
        "delivery_fee": confirmation["delivery_fee"],
        "total": confirmation["total"],
        "created_at": datetime.now(timezone.utc).isoformat()
    }

    _orders[order_id] = order

    # Consume confirmation so it cannot be reused
    del _pending_confirmations[confirmation_id]

    # Clear the cart after successful placement
    cart_service.clear_cart()

    return order


def get_order(order_id):
    order = _orders.get(order_id)

    if order is None:
        raise LookupError("Order not found")

    return order


def cancel_order(order_id):
    order = _orders.get(order_id)

    if order is None:
        raise LookupError("Order not found")

    if order["status"] not in ("placed", "confirmed"):
        raise ValueError(
            "This order can no longer be cancelled"
        )

    order["status"] = "cancelled"

    return {
        "order_id": order_id,
        "status": "cancelled",
        "message": "Order cancelled successfully"
    }