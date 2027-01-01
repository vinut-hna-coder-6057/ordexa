"""Fail-closed shape checks for successful Commerce responses."""

import math

ORDER_STATUSES = {
    "placed",
    "accepted",
    "preparing",
    "out_for_delivery",
    "delivered",
    "cancelled",
}


def _object(value, operation: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"Commerce returned an invalid {operation} response.")
    return value


def _number(value) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0
    )


def _items(value, operation: str) -> list:
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise ValueError(f"Commerce returned invalid {operation} items.")
    return value


def menu_response(value) -> dict:
    result = _object(value, "menu")
    _items(result.get("dishes"), "menu")
    return result


def cart_response(value) -> dict:
    result = _object(value, "cart")
    items = _items(result.get("items"), "cart")
    count = result.get("item_count")
    total = result.get("total")
    if (
        not isinstance(count, int)
        or isinstance(count, bool)
        or count < 0
        or not _number(total)
        or any(
            not isinstance(item.get("dish_id"), str)
            or not item["dish_id"]
            or not isinstance(item.get("quantity"), int)
            or isinstance(item.get("quantity"), bool)
            or item["quantity"] <= 0
            for item in items
        )
        or sum(item["quantity"] for item in items) != count
    ):
        raise ValueError("Commerce returned incomplete cart data.")
    return result


def preview_response(value) -> dict:
    result = _object(value, "order preview")
    if (
        not isinstance(result.get("confirmation_id"), str)
        or not result["confirmation_id"]
        or not isinstance(result.get("item_count"), int)
        or isinstance(result.get("item_count"), bool)
        or result["item_count"] <= 0
        or not _items(result.get("items"), "order preview")
        or not _number(result.get("total"))
        or not _number(result.get("subtotal"))
        or not _number(result.get("delivery_fee"))
    ):
        raise ValueError("Commerce returned incomplete order preview data.")
    return result


def order_response(value, operation: str = "order") -> dict:
    result = _object(value, operation)
    if (
        not isinstance(result.get("order_id"), str)
        or not result["order_id"]
        or not isinstance(result.get("confirmation_id"), str)
        or not result["confirmation_id"]
        or not isinstance(result.get("status"), str)
        or result["status"] not in ORDER_STATUSES
        or not isinstance(result.get("item_count"), int)
        or isinstance(result.get("item_count"), bool)
        or result["item_count"] <= 0
        or not _items(result.get("items"), operation)
        or not _number(result.get("total"))
    ):
        raise ValueError(f"Commerce returned incomplete {operation} data.")
    if operation == "placed order" and result["status"] != "placed":
        raise ValueError("Commerce did not confirm order placement.")
    return result


def cancellation_preview_response(value) -> dict:
    result = _object(value, "cancellation preview")
    if (
        not isinstance(result.get("order_id"), str)
        or not result["order_id"]
        or not isinstance(result.get("confirmation_id"), str)
        or not result["confirmation_id"]
        or not isinstance(result.get("expires_at"), str)
        or not result["expires_at"]
        or not isinstance(result.get("items"), list)
    ):
        raise ValueError("Commerce returned an incomplete cancellation preview.")
    return result


def cancellation_response(value) -> dict:
    result = _object(value, "cancellation")
    if (
        not isinstance(result.get("order_id"), str)
        or not result["order_id"]
        or result.get("status") != "cancelled"
        or not isinstance(result.get("message"), str)
        or not result["message"]
    ):
        raise ValueError("Commerce did not confirm order cancellation.")
    return result
