from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import OperationalError

from app.auth import decode_access_token
from app.database import get_db
from app.main import app


def _registration_payload(**overrides):
    return {
        "full_name": "Synthetic Account",
        "email": "new-user@example.test",
        "password": "StrongPass123",
        "delivery_address": "123 Test Street, Pune",
        "city": "Pune",
        "phone_number": "   ",
        "dietary_preference": "veg",
        "allergens": [],
        "default_order_budget": 500,
        **overrides,
    }


def test_registration_login_and_protected_profile_round_trip(commerce_client):
    registered = commerce_client.post(
        "/api/v1/auth/register", json=_registration_payload()
    )
    assert registered.status_code == 201
    body = registered.json()
    assert "password_hash" not in body["user"]
    assert body["user"]["phone_number"] is None
    claims = decode_access_token(body["access_token"])
    assert claims["sub"] == body["user"]["id"]
    assert claims["iss"] == "ordexa"
    assert claims["aud"] == "ordexa-api"
    assert datetime.fromtimestamp(claims["exp"], tz=timezone.utc) > datetime.now(timezone.utc)

    login = commerce_client.post(
        "/api/v1/auth/login",
        json={"email": " NEW-USER@EXAMPLE.TEST ", "password": "StrongPass123"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    profile = commerce_client.get("/api/v1/users/me", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["email"] == "new-user@example.test"
    assert profile.json()["full_name"] == "Synthetic Account"


@pytest.mark.parametrize(
    "password",
    [
        "password123",       # missing uppercase
        "PASSWORD123",       # missing lowercase
        "PasswordOnly",      # missing number
        "Aa1x",              # below the eight-character boundary
        "Aa1" + "x" * 126,  # 129 characters
    ],
    ids=["missing-uppercase", "missing-lowercase", "missing-number", "too-short", "too-long"],
)
def test_registration_rejects_passwords_the_frontend_must_not_submit(
    commerce_client, password
):
    response = commerce_client.post(
        "/api/v1/auth/register", json=_registration_payload(password=password)
    )
    assert response.status_code == 422
    assert any(item.get("loc", [])[-1:] == ["password"] for item in response.json()["detail"])


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("full_name", "   "),
        ("delivery_address", "     "),
        ("city", "  "),
        ("email", "not-an-email"),
    ],
    ids=["blank-name", "blank-address", "blank-city", "malformed-email"],
)
def test_registration_rejects_blank_required_strings_and_bad_email(
    commerce_client, field, value
):
    response = commerce_client.post(
        "/api/v1/auth/register", json=_registration_payload(**{field: value})
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    "payload",
    [{"email": "user@example.test"}, {"password": "StrongPass123"},
     {"email": "", "password": "StrongPass123"},
     {"email": "not-an-email", "password": "StrongPass123"},
     {"email": "user@example.test", "password": ""}],
    ids=["missing-password", "missing-email", "empty-email", "bad-email", "empty-password"],
)
def test_login_rejects_missing_empty_and_malformed_fields(commerce_client, payload):
    response = commerce_client.post("/api/v1/auth/login", json=payload)
    assert response.status_code == 422


def test_registration_database_failure_rolls_back_and_returns_safe_error(
    commerce_client, monkeypatch
):
    rolled_back = []

    class BrokenQuery:
        def filter(self, *_args):
            return self

        def first(self):
            return None

    class BrokenSession:
        def query(self, *_args):
            return BrokenQuery()

        def add(self, _value):
            return None

        def commit(self):
            raise OperationalError("commit", {}, Exception("sensitive database detail"))

        def refresh(self, _value):
            raise AssertionError("refresh must not run after failed commit")

        def rollback(self):
            rolled_back.append(True)

        def close(self):
            return None

    session = BrokenSession()

    def broken_db():
        yield session

    previous = app.dependency_overrides[get_db]
    app.dependency_overrides[get_db] = broken_db
    try:
        response = commerce_client.post(
            "/api/v1/auth/register", json=_registration_payload()
        )
    finally:
        app.dependency_overrides[get_db] = previous

    assert response.status_code == 503
    assert response.json()["detail"] == "Registration is temporarily unavailable. Please try again."
    assert "sensitive database detail" not in response.text
    assert rolled_back == [True]


def test_auth_openapi_documents_password_complexity_and_required_registration_fields():
    schemas = app.openapi()["components"]["schemas"]
    register = schemas["RegisterRequest"]
    assert set(register["required"]) == {
        "full_name", "email", "password", "delivery_address", "city",
    }
    assert "lowercase, uppercase, and numeric" in register["properties"]["password"]["description"]
    login = schemas["LoginRequest"]
    assert set(login["required"]) == {"email", "password"}
