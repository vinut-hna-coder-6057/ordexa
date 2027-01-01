from datetime import datetime, timedelta, timezone

from app.models import PendingCancellationConfirmation
from app.services import order_service


def _headers(response):
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _place_order(commerce_client, headers):
    commerce_client.post(
        "/api/v1/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 1},
    )
    preview = commerce_client.post(
        "/api/v1/orders/preview",
        headers=headers,
        json={"delivery_address": "123 Test Street, Bengaluru"},
    )
    confirmation_id = preview.json()["confirmation_id"]
    commerce_client.post(
        "/api/v1/orders/approval",
        headers=headers,
        json={"confirmation_id": confirmation_id},
    )
    placed = commerce_client.post(
        "/api/v1/orders",
        headers=headers,
        json={"confirmation_id": confirmation_id},
    )
    assert placed.status_code == 201
    return placed.json()["order_id"]


def test_cancellation_preview_confirm_and_replay(
    commerce_client, register_user
):
    user = register_user("cancel-success@example.test")
    headers = _headers(user)
    order_id = _place_order(commerce_client, headers)

    preview = commerce_client.post(
        f"/api/v1/orders/{order_id}/cancellation-preview", headers=headers
    )
    assert preview.status_code == 200
    confirmation_id = preview.json()["confirmation_id"]

    confirmed = commerce_client.post(
        f"/api/v1/orders/{order_id}/cancellation-confirmation",
        headers=headers,
        json={"confirmation_id": confirmation_id},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "cancelled"

    replay = commerce_client.post(
        f"/api/v1/orders/{order_id}/cancellation-confirmation",
        headers=headers,
        json={"confirmation_id": confirmation_id},
    )
    assert replay.status_code == 400


def test_cancellation_is_user_isolated_and_order_status_is_stale_checked(
    commerce_client, register_user, monkeypatch
):
    user_a = register_user("cancel-a@example.test")
    user_b = register_user("cancel-b@example.test")
    headers_a = _headers(user_a)
    headers_b = _headers(user_b)
    monkeypatch.setenv("ORDEXA_ENVIRONMENT", "development")
    monkeypatch.setenv("ORDER_SIMULATOR_ENABLED", "true")
    monkeypatch.setenv(
        "ORDER_SIMULATOR_USER_IDS", user_a.json()["user"]["id"]
    )
    order_id = _place_order(commerce_client, headers_a)

    preview = commerce_client.post(
        f"/api/v1/orders/{order_id}/cancellation-preview", headers=headers_a
    )
    confirmation_id = preview.json()["confirmation_id"]

    stolen = commerce_client.post(
        f"/api/v1/orders/{order_id}/cancellation-confirmation",
        headers=headers_b,
        json={"confirmation_id": confirmation_id},
    )
    assert stolen.status_code == 404

    wrong_order = commerce_client.post(
        f"/api/v1/orders/ORD-different/cancellation-confirmation",
        headers=headers_a,
        json={"confirmation_id": confirmation_id},
    )
    assert wrong_order.status_code == 404

    advance = commerce_client.post(
        f"/api/v1/orders/{order_id}/advance", headers=headers_a
    )
    assert advance.status_code == 200
    stale = commerce_client.post(
        f"/api/v1/orders/{order_id}/cancellation-confirmation",
        headers=headers_a,
        json={"confirmation_id": confirmation_id},
    )
    assert stale.status_code == 400


def test_cancellation_expiry_is_rejected(
    commerce_client, register_user, test_database, monkeypatch
):
    user = register_user("cancel-expired@example.test")
    headers = _headers(user)
    order_id = _place_order(commerce_client, headers)
    preview = commerce_client.post(
        f"/api/v1/orders/{order_id}/cancellation-preview", headers=headers
    )
    confirmation_id = preview.json()["confirmation_id"]

    session = test_database["session_factory"]()
    pending = session.get(PendingCancellationConfirmation, confirmation_id)
    pending.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    session.commit()
    session.close()

    expired = commerce_client.post(
        f"/api/v1/orders/{order_id}/cancellation-confirmation",
        headers=headers,
        json={"confirmation_id": confirmation_id},
    )
    assert expired.status_code == 400
    assert "expired" in expired.json()["detail"].lower()
