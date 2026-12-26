import pytest

from mcp_server.responses import (
    cancellation_response,
    cart_response,
    menu_response,
    order_response,
    preview_response,
)


def test_menu_response_requires_a_dish_list_but_keeps_missing_metadata_unknown():
    menu = {"restaurant_id": "R1", "dishes": [{"id": "D1", "name": "Dish"}]}
    assert menu_response(menu) == menu
    with pytest.raises(ValueError, match="menu"):
        menu_response({"restaurant_id": "R1", "dishes": None})
    with pytest.raises(ValueError, match="menu"):
        menu_response([menu])


def test_cart_response_rejects_incomplete_or_inconsistent_success_payloads():
    valid = {
        "items": [{"dish_id": "D1", "quantity": 2}],
        "item_count": 2,
        "total": 500,
    }
    assert cart_response(valid) == valid
    with pytest.raises(ValueError, match="cart"):
        cart_response({**valid, "item_count": 1})
    with pytest.raises(ValueError, match="cart"):
        cart_response({**valid, "total": "unknown"})
    with pytest.raises(ValueError, match="cart"):
        cart_response({**valid, "items": [{"dish_id": "D1", "quantity": 0}]})


def test_order_preview_requires_authoritative_confirmation_and_total():
    valid = {
        "confirmation_id": "preview-1",
        "item_count": 1,
        "items": [{"dish_id": "D1", "quantity": 1}],
        "subtotal": 100,
        "delivery_fee": 20,
        "total": 120,
    }
    assert preview_response(valid) == valid
    with pytest.raises(ValueError, match="preview"):
        preview_response({**valid, "confirmation_id": ""})
    with pytest.raises(ValueError, match="preview"):
        preview_response({**valid, "total": None})


def test_order_and_cancellation_responses_must_confirm_real_commerce_state():
    order = {
        "order_id": "order-1",
        "confirmation_id": "preview-1",
        "status": "placed",
        "item_count": 1,
        "items": [{"dish_id": "D1", "quantity": 1}],
        "total": 120,
    }
    assert order_response(order)["status"] == "placed"
    with pytest.raises(ValueError, match="order"):
        order_response({**order, "order_id": None})
    with pytest.raises(ValueError, match="placement"):
        order_response({**order, "status": "accepted"}, "placed order")
    with pytest.raises(ValueError, match="cancellation"):
        cancellation_response({"order_id": "order-1", "status": "preparing", "message": "No"})
    assert cancellation_response({
        "order_id": "order-1", "status": "cancelled", "message": "Cancelled",
    })["status"] == "cancelled"
