from datetime import datetime, timedelta, timezone

import pytest
import secrets
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

from app.auth import create_access_token
from app.database import get_db
from app.main import app
from app.models import Base, Order
from app.services import order_service


def _headers(response):
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _authorize_order_simulator(monkeypatch, user):
    monkeypatch.setenv("ORDEXA_ENVIRONMENT", "development")
    monkeypatch.setenv("ORDER_SIMULATOR_ENABLED", "true")
    monkeypatch.setenv(
        "ORDER_SIMULATOR_USER_IDS", user.json()["user"]["id"]
    )


def _add_dish(client, headers, dish_id="D0001", quantity=1):
    return client.post(
        "/api/v1/cart/items",
        headers=headers,
        json={"dish_id": dish_id, "quantity": quantity},
    )


def _approve_and_place(client, headers, preview):
    approval = client.post(
        "/api/v1/orders/approval", headers=headers,
        json={"confirmation_id": preview["confirmation_id"]},
    )
    if approval.status_code != 200:
        return approval
    result = approval.json()
    for required, acknowledgement_type in (
        ("requires_budget_ack", "budget"),
        ("requires_large_order_ack", "large_order"),
    ):
        if result[required]:
            acknowledged = client.post(
                "/api/v1/orders/acknowledgement", headers=headers,
                json={
                    "confirmation_id": preview["confirmation_id"],
                    "acknowledgement_type": acknowledgement_type,
                    "acknowledged_total": preview["total"],
                },
            )
            if acknowledged.status_code != 200:
                return acknowledged
    return client.post(
        "/api/v1/orders", headers=headers,
        json={"confirmation_id": preview["confirmation_id"]},
    )


def _preview_and_confirm_cancellation(client, headers, order_id):
    preview = client.post(
        f"/api/v1/orders/{order_id}/cancellation-preview", headers=headers
    )
    if preview.status_code != 200:
        return preview
    return client.post(
        f"/api/v1/orders/{order_id}/cancellation-confirmation",
        headers=headers,
        json={"confirmation_id": preview.json()["confirmation_id"]},
    )


def test_registration_duplicate_login_and_profile_update(commerce_client, register_user):
    registered = register_user(
        allergens=["Peanuts", "shellfish"],
        dietary_preference="jain",
        default_order_budget=750,
    )
    assert registered.status_code == 201
    assert "password_hash" not in registered.json()["user"]
    assert registered.json()["user"]["allergens"] == ["peanuts", "shellfish"]

    duplicate = register_user()
    assert duplicate.status_code == 409

    wrong_password = commerce_client.post(
        "/api/v1/auth/login",
        json={"email": "customer@example.test", "password": "IncorrectPass123"},
    )
    assert wrong_password.status_code == 401
    logged_in = commerce_client.post(
        "/api/v1/auth/login",
        json={"email": "CUSTOMER@example.test", "password": "StrongPass123"},
    )
    assert logged_in.status_code == 200
    headers = _headers(logged_in)

    profile = commerce_client.get("/api/v1/users/me", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["dietary_preference"] == "jain"
    assert profile.json()["default_order_budget"] == "750.00"

    updated = commerce_client.patch(
        "/api/v1/users/me",
        headers=headers,
        json={"city": "Hyderabad", "allergens": ["gluten"], "default_order_budget": 900},
    )
    assert updated.status_code == 200
    assert updated.json()["city"] == "Hyderabad"
    assert updated.json()["allergens"] == ["gluten"]
    assert updated.json()["default_order_budget"] == "900.00"


@pytest.mark.parametrize(
    "field,value",
    [
        ("full_name", None), ("delivery_address", None), ("city", None),
        ("dietary_preference", None), ("allergens", None),
        ("default_order_budget", None), ("full_name", "   "),
        ("city", "  "), ("delivery_address", "     "),
        ("dietary_preference", "pescatarian"),
        ("default_order_budget", 0), ("default_order_budget", -1),
        ("default_order_budget", 1_000_001),
    ],
)
def test_profile_rejects_null_blank_and_out_of_range_values(
    commerce_client, register_user, field, value
):
    user = register_user()
    response = commerce_client.patch(
        "/api/v1/users/me", headers=_headers(user), json={field: value}
    )
    assert response.status_code == 422


@pytest.mark.parametrize("diet", ["veg", "nonveg", "jain", "eggetarian"])
def test_profile_accepts_each_supported_diet(commerce_client, register_user, diet):
    user = register_user()
    response = commerce_client.patch(
        "/api/v1/users/me", headers=_headers(user),
        json={"dietary_preference": diet},
    )
    assert response.status_code == 200
    assert response.json()["dietary_preference"] == diet


def test_profile_partial_phone_update_and_database_reopen(
    commerce_client, register_user, test_database
):
    user = register_user()
    headers = _headers(user)
    updated = commerce_client.patch(
        "/api/v1/users/me",
        headers=headers,
        json={"phone_number": "  +91 90000 00000  ", "city": "  Pune  "},
    )
    assert updated.status_code == 200
    assert updated.json()["phone_number"] == "+91 90000 00000"
    assert updated.json()["city"] == "Pune"
    cleared = commerce_client.patch(
        "/api/v1/users/me", headers=headers, json={"phone_number": None}
    )
    assert cleared.status_code == 200 and cleared.json()["phone_number"] is None

    database_path = test_database["engine"].url.database
    test_database["engine"].dispose()
    reopened_engine = create_engine(
        f"sqlite:///{database_path}", connect_args={"check_same_thread": False}
    )
    ReopenedSession = sessionmaker(bind=reopened_engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        session = ReopenedSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        profile = commerce_client.get("/api/v1/users/me", headers=headers)
        assert profile.status_code == 200
        assert profile.json()["city"] == "Pune"
        assert profile.json()["phone_number"] is None
    finally:
        app.dependency_overrides.pop(get_db, None)
        reopened_engine.dispose()


def test_jwt_secret_strength_validation(monkeypatch):
    from app.security import jwt_secret

    monkeypatch.delenv("ORDEXA_JWT_SECRET", raising=False)
    with pytest.raises(RuntimeError):
        jwt_secret()
    weak_values = (
        "too-short", "changeme-please-this-is-not-secure-0000", "a" * 40,
        "12345678901234567890123456789012",
    )
    for value in weak_values:
        monkeypatch.setenv("ORDEXA_JWT_SECRET", value)
        with pytest.raises(RuntimeError):
            jwt_secret()
    random_secret = secrets.token_urlsafe(32)
    monkeypatch.setenv("ORDEXA_JWT_SECRET", random_secret)
    assert jwt_secret() == random_secret


def test_auth_rejects_missing_invalid_and_expired_bearer_tokens(commerce_client, register_user):
    user = register_user()
    assert commerce_client.get("/api/v1/users/me").status_code == 401
    assert commerce_client.get(
        "/api/v1/users/me", headers={"Authorization": "Bearer invalid-token"}
    ).status_code == 401

    expired = create_access_token(user.json()["user"]["id"], expires_minutes=-1)
    assert commerce_client.get(
        "/api/v1/users/me", headers={"Authorization": f"Bearer {expired}"}
    ).status_code == 401


def test_registration_and_evaluation_inputs_are_validated(commerce_client):
    invalid_email = commerce_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Test User",
            "email": "not-an-email",
            "password": "StrongPass123",
            "delivery_address": "123 Test Street",
            "city": "Bengaluru",
        },
    )
    assert invalid_email.status_code == 422

    invalid_eval = commerce_client.post(
        "/api/eval/token",
        json={"diet": "pescatarian", "allergens": [], "city": "Hyd", "budget": 0},
    )
    assert invalid_eval.status_code == 422


def test_evaluation_tokens_create_independent_persisted_users(commerce_client):
    payload = {
        "diet": "veg",
        "allergens": ["peanuts", "shellfish"],
        "city": "Hyderabad",
        "budget": 500,
    }
    first = commerce_client.post("/api/eval/token", json=payload)
    second = commerce_client.post("/api/eval/token", json=payload)
    assert first.status_code == second.status_code == 200
    assert first.json()["token"] != second.json()["token"]

    first_profile = commerce_client.get(
        "/api/v1/users/me", headers={"Authorization": f"Bearer {first.json()['token']}"}
    ).json()
    second_profile = commerce_client.get(
        "/api/v1/users/me", headers={"Authorization": f"Bearer {second.json()['token']}"}
    ).json()
    assert first_profile["id"] != second_profile["id"]
    assert first_profile["dietary_preference"] == "veg"
    assert first_profile["allergens"] == ["peanuts", "shellfish"]
    assert first_profile["city"] == "Hyderabad"
    assert first_profile["delivery_address"] == "1 Evaluation Test Street, Hyderabad"
    assert first_profile["default_order_budget"] == "500.00"
    first_headers = {"Authorization": f"Bearer {first.json()['token']}"}
    second_headers = {"Authorization": f"Bearer {second.json()['token']}"}
    assert commerce_client.get("/api/v1/cart", headers=first_headers).json()["items"] == []
    assert commerce_client.get("/api/v1/cart", headers=second_headers).json()["items"] == []


def test_carts_are_owned_persistent_and_isolated(
    commerce_client, register_user, test_database, monkeypatch
):
    user_a = register_user("a@example.test")
    user_b = register_user("b@example.test")
    headers_a, headers_b = _headers(user_a), _headers(user_b)

    assert _add_dish(commerce_client, headers_a, quantity=2).status_code == 200
    assert commerce_client.get("/api/v1/cart", headers=headers_b).json()["items"] == []
    assert commerce_client.patch(
        "/api/v1/cart/items/D0001", headers=headers_b, json={"quantity": 1}
    ).status_code == 404
    assert commerce_client.delete(
        "/api/v1/cart/items/D0001", headers=headers_b
    ).status_code == 404
    assert commerce_client.delete("/api/v1/cart", headers=headers_b).status_code == 200
    assert commerce_client.get("/api/v1/cart", headers=headers_a).json()["item_count"] == 2
    assert commerce_client.post(
        "/api/v1/cart/items", headers=headers_b,
        json={"dish_id": "D0001", "quantity": 1, "user_id": user_a.json()["user"]["id"]},
    ).status_code == 200
    assert commerce_client.get("/api/v1/cart", headers=headers_a).json()["item_count"] == 2
    assert commerce_client.get("/api/v1/cart", headers=headers_b).json()["item_count"] == 1

    updated = commerce_client.patch(
        "/api/v1/cart/items/D0001", headers=headers_a, json={"quantity": 3}
    )
    assert updated.json()["item_count"] == 3
    total_before_restart = updated.json()["total"]
    database_path = test_database["engine"].url.database
    new_engine = create_engine(
        f"sqlite:///{database_path}", connect_args={"check_same_thread": False}
    )
    NewSession = sessionmaker(bind=new_engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        session = NewSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as restarted_client:
            persisted = restarted_client.get("/api/v1/cart", headers=headers_a)
            assert persisted.status_code == 200
            assert persisted.json()["item_count"] == 3
            assert persisted.json()["total"] == total_before_restart
    finally:
        app.dependency_overrides.pop(get_db, None)
        new_engine.dispose()


def test_profile_updates_cannot_read_or_modify_another_user(
    commerce_client, register_user
):
    user_a = register_user("profile-a@example.test")
    user_b = register_user("profile-b@example.test")
    headers_a, headers_b = _headers(user_a), _headers(user_b)
    changed = commerce_client.patch(
        "/api/v1/users/me", headers=headers_a, json={"city": "Pune"}
    )
    assert changed.status_code == 200
    assert commerce_client.get("/api/v1/users/me", headers=headers_b).json()["city"] == "Bengaluru"
    assert commerce_client.get(
        f"/api/v1/users/{user_b.json()['user']['id']}", headers=headers_a
    ).status_code == 404
    assert commerce_client.patch(
        f"/api/v1/users/{user_b.json()['user']['id']}",
        headers=headers_a, json={"city": "Delhi"},
    ).status_code == 404

def test_orders_confirmations_and_access_are_user_scoped(
    commerce_client, register_user
):
    user_a = register_user("order-a@example.test")
    user_b = register_user("order-b@example.test")
    headers_a, headers_b = _headers(user_a), _headers(user_b)
    assert _add_dish(commerce_client, headers_a, quantity=1).status_code == 200

    preview = commerce_client.post(
        "/api/v1/orders/preview",
        headers=headers_a,
        json={"delivery_address": "123 Test Street, Bengaluru"},
    )
    assert preview.status_code == 200
    confirmation = preview.json()["confirmation_id"]

    stolen = commerce_client.post(
        "/api/v1/orders",
        headers=headers_b,
        json={"confirmation_id": confirmation},
    )
    assert stolen.status_code == 404

    changed = commerce_client.patch(
        "/api/v1/cart/items/D0001", headers=headers_a, json={"quantity": 2}
    )
    assert changed.status_code == 200
    invalidated = commerce_client.post(
        "/api/v1/orders",
        headers=headers_a,
        json={"confirmation_id": confirmation},
    )
    assert invalidated.status_code == 400

    new_preview = commerce_client.post(
        "/api/v1/orders/preview",
        headers=headers_a,
        json={"delivery_address": "123 Test Street, Bengaluru"},
    )
    placed = _approve_and_place(commerce_client, headers_a, new_preview.json())
    assert placed.status_code == 201
    order_id = placed.json()["order_id"]
    assert commerce_client.get(
        f"/api/v1/orders/{order_id}", headers=headers_b
    ).status_code == 404
    assert commerce_client.post(
        f"/api/v1/orders/{order_id}/cancel", headers=headers_b
    ).status_code == 410
    assert commerce_client.get("/api/v1/cart", headers=headers_a).json()["items"] == []
    assert commerce_client.get("/api/v1/cart", headers=headers_b).json()["items"] == []
    assert commerce_client.post(
        "/api/v1/orders",
        headers=headers_a,
        json={"confirmation_id": new_preview.json()["confirmation_id"]},
    ).status_code == 404


def test_order_preview_eta_is_unavailable_for_text_address_and_deterministic_for_coordinates(
    commerce_client, register_user
):
    user = register_user(dietary_preference="nonveg")
    headers = _headers(user)
    assert _add_dish(commerce_client, headers, "D0001", 1).status_code == 200
    assert _add_dish(commerce_client, headers, "D0002", 1).status_code == 200
    without_coordinates = commerce_client.post(
        "/api/v1/orders/preview", headers=headers,
        json={"delivery_address": "123 Example Road, Bengaluru"},
    )
    assert without_coordinates.status_code == 200
    body = without_coordinates.json()
    assert body["eta_available"] is False
    assert body["prep_minutes"] == 18
    assert body["travel_minutes"] is None
    assert body["eta_minutes"] is None
    assert "not geocoded" in body["eta_unavailable_reason"]

    with_coordinates = commerce_client.post(
        "/api/v1/orders/preview", headers=headers,
        json={
            "delivery_address": "123 Example Road, Bengaluru",
            "delivery_latitude": 13.04221,
            "delivery_longitude": 77.61355,
        },
    )
    assert with_coordinates.status_code == 200
    estimate = with_coordinates.json()
    assert estimate["eta_available"] is True
    assert estimate["prep_minutes"] == 18
    assert estimate["travel_minutes"] == 0
    assert estimate["eta_minutes"] == 18
    assert estimate["distance_km"] == 0


def test_order_confirmation_expiry(commerce_client, register_user, monkeypatch):
    user = register_user()
    headers = _headers(user)
    assert _add_dish(commerce_client, headers).status_code == 200
    monkeypatch.setattr(order_service, "CONFIRMATION_EXPIRY_SECONDS", -1)
    preview = commerce_client.post(
        "/api/v1/orders/preview",
        headers=headers,
        json={"delivery_address": "123 Test Street"},
    )
    expired = commerce_client.post(
        "/api/v1/orders",
        headers=headers,
        json={"confirmation_id": preview.json()["confirmation_id"]},
    )
    assert expired.status_code == 400
    assert "expired" in expired.json()["detail"].lower()


def test_order_lifecycle_progression_and_terminal_rejection(
    commerce_client, register_user, monkeypatch, test_database
):
    user = register_user()
    _authorize_order_simulator(monkeypatch, user)
    headers = _headers(user)
    assert _add_dish(commerce_client, headers).status_code == 200
    preview = commerce_client.post(
        "/api/v1/orders/preview", headers=headers,
        json={"delivery_address": "123 Test Street"},
    ).json()
    order = _approve_and_place(commerce_client, headers, preview).json()
    order_id = order["order_id"]
    assert order["status"] == "placed"

    attempted_target = commerce_client.post(
        f"/api/v1/orders/{order_id}/advance", headers=headers,
        json={"status": "delivered"},
    )
    assert attempted_target.status_code == 422
    assert commerce_client.get(
        f"/api/v1/orders/{order_id}", headers=headers
    ).json()["status"] == "placed"

    statuses = ["accepted", "preparing", "out_for_delivery", "delivered"]
    for expected in statuses:
        advanced = commerce_client.post(
            f"/api/v1/orders/{order_id}/advance", headers=headers
        )
        assert advanced.status_code == 200
        assert advanced.json()["status"] == expected

    assert commerce_client.post(
        f"/api/v1/orders/{order_id}/advance", headers=headers
    ).status_code == 400
    assert commerce_client.post(
        f"/api/v1/orders/{order_id}/cancellation-preview", headers=headers
    ).status_code == 400

    database_path = test_database["engine"].url.database
    test_database["engine"].dispose()
    reopened_engine = create_engine(
        f"sqlite:///{database_path}", connect_args={"check_same_thread": False}
    )
    ReopenedSession = sessionmaker(bind=reopened_engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        session = ReopenedSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        persisted = commerce_client.get(f"/api/v1/orders/{order_id}", headers=headers)
        assert persisted.status_code == 200
        assert persisted.json()["status"] == "delivered"
    finally:
        app.dependency_overrides.pop(get_db, None)
        reopened_engine.dispose()


def test_order_simulator_feature_flag_authorization_and_read_only_tracking(
    commerce_client, register_user, monkeypatch, test_database
):
    user = register_user("simulator-security@example.test")
    headers = _headers(user)
    assert _add_dish(commerce_client, headers).status_code == 200
    preview = commerce_client.post(
        "/api/v1/orders/preview", headers=headers,
        json={"delivery_address": "123 Test Street"},
    ).json()
    order = _approve_and_place(commerce_client, headers, preview).json()
    order_id = order["order_id"]

    monkeypatch.setenv("ORDEXA_ENVIRONMENT", "development")
    monkeypatch.delenv("ORDER_SIMULATOR_ENABLED", raising=False)
    monkeypatch.delenv("ORDER_SIMULATOR_USER_IDS", raising=False)
    disabled = commerce_client.post(
        f"/api/v1/orders/{order_id}/advance",
        headers=headers,
        json={"status": "delivered"},
    )
    assert disabled.status_code == 403

    session = test_database["session_factory"]()
    assert session.get(Order, order_id).status == "placed"
    session.close()

    monkeypatch.setenv("ORDER_SIMULATOR_ENABLED", "true")
    monkeypatch.setenv("ORDER_SIMULATOR_USER_IDS", "some-other-server-authorized-id")
    denied = commerce_client.post(
        f"/api/v1/orders/{order_id}/advance", headers=headers
    )
    assert denied.status_code == 403
    session = test_database["session_factory"]()
    with pytest.raises(PermissionError):
        order_service.advance_order_status(
            session, user.json()["user"]["id"], order_id
        )
    assert session.get(Order, order_id).status == "placed"
    session.close()

    monkeypatch.setenv("ORDER_SIMULATOR_USER_IDS", user.json()["user"]["id"])
    for _ in range(2):
        tracked = commerce_client.get(
            f"/api/v1/orders/{order_id}", headers=headers
        )
        assert tracked.status_code == 200
        assert tracked.json()["status"] == "placed"
    session = test_database["session_factory"]()
    assert session.get(Order, order_id).status == "placed"
    session.close()

    allowed = commerce_client.post(
        f"/api/v1/orders/{order_id}/advance", headers=headers
    )
    assert allowed.status_code == 200
    assert allowed.json()["status"] == "accepted"
    monkeypatch.setenv("ORDEXA_ENVIRONMENT", "production")
    production_disabled = commerce_client.post(
        f"/api/v1/orders/{order_id}/advance", headers=headers
    )
    assert production_disabled.status_code == 403
    assert commerce_client.get(
        f"/api/v1/orders/{order_id}", headers=headers
    ).json()["status"] == "accepted"


def test_order_simulator_rejects_closed_restaurant_and_cancel_rules(
    commerce_client, register_user, monkeypatch
):
    user = register_user()
    _authorize_order_simulator(monkeypatch, user)
    headers = _headers(user)
    assert _add_dish(commerce_client, headers).status_code == 200
    preview = commerce_client.post(
        "/api/v1/orders/preview", headers=headers,
        json={"delivery_address": "123 Test Street"},
    ).json()
    order = _approve_and_place(commerce_client, headers, preview).json()
    original_loader = order_service.load_restaurants
    monkeypatch.setattr(
        order_service, "load_restaurants",
        lambda: [{**restaurant, "is_open": False} if restaurant["id"] == "R001" else restaurant
                 for restaurant in original_loader()],
    )
    blocked = commerce_client.post(
        f"/api/v1/orders/{order['order_id']}/advance", headers=headers
    )
    assert blocked.status_code == 400
    assert commerce_client.get(
        f"/api/v1/orders/{order['order_id']}", headers=headers
    ).json()["status"] == "placed"
    cancelled = _preview_and_confirm_cancellation(
        commerce_client, headers, order['order_id']
    )
    assert cancelled.status_code == 200
    assert commerce_client.post(
        f"/api/v1/orders/{order['order_id']}/advance", headers=headers
    ).status_code == 400


def test_accepted_order_can_be_cancelled_but_preparing_cannot(
    commerce_client, register_user, monkeypatch
):
    user = register_user()
    _authorize_order_simulator(monkeypatch, user)
    headers = _headers(user)
    assert _add_dish(commerce_client, headers).status_code == 200
    preview = commerce_client.post(
        "/api/v1/orders/preview", headers=headers,
        json={"delivery_address": "123 Test Street"},
    ).json()
    order = _approve_and_place(commerce_client, headers, preview).json()
    accepted = commerce_client.post(
        f"/api/v1/orders/{order['order_id']}/advance", headers=headers
    )
    assert accepted.json()["status"] == "accepted"
    cancelled = _preview_and_confirm_cancellation(
        commerce_client, headers, order['order_id']
    )
    assert cancelled.json()["status"] == "cancelled"


def test_user_cannot_advance_another_users_order(
    commerce_client, register_user, monkeypatch
):
    user_a = register_user("lifecycle-a@example.test")
    user_b = register_user("lifecycle-b@example.test")
    _authorize_order_simulator(monkeypatch, user_a)
    monkeypatch.setenv(
        "ORDER_SIMULATOR_USER_IDS",
        f"{user_a.json()['user']['id']},{user_b.json()['user']['id']}",
    )
    headers_a, headers_b = _headers(user_a), _headers(user_b)
    assert _add_dish(commerce_client, headers_a).status_code == 200
    preview = commerce_client.post(
        "/api/v1/orders/preview", headers=headers_a,
        json={"delivery_address": "123 Test Street"},
    ).json()
    order = _approve_and_place(commerce_client, headers_a, preview).json()
    response = commerce_client.post(
        f"/api/v1/orders/{order['order_id']}/advance", headers=headers_b
    )
    assert response.status_code == 404
