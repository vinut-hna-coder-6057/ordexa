from decimal import Decimal

import pytest

from app.services import cart_service, order_service


def _headers(response):
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _add(client, headers, dish_id):
    return client.post(
        "/api/v1/cart/items", headers=headers,
        json={"dish_id": dish_id, "quantity": 1},
    )


def _preview(client, headers):
    return client.post(
        "/api/v1/orders/preview", headers=headers,
        json={"delivery_address": "123 Test Street", "total": 0},
    )


def _approve(client, headers, preview):
    return client.post(
        "/api/v1/orders/approval", headers=headers,
        json={"confirmation_id": preview["confirmation_id"]},
    )


def _ack(client, headers, preview, kind, total=None):
    return client.post(
        "/api/v1/orders/acknowledgement", headers=headers,
        json={
            "confirmation_id": preview["confirmation_id"],
            "acknowledgement_type": kind,
            "acknowledged_total": preview["total"] if total is None else total,
        },
    )


def _patch_catalog_price(monkeypatch, price):
    original_cart_loader = cart_service.load_dishes
    original_order_loader = order_service.load_dishes
    def changed():
        return [
            {**dish, "price": price} if dish["id"] == "D0001" else dish
            for dish in original_cart_loader()
        ]

    monkeypatch.setattr(cart_service, "load_dishes", changed)
    monkeypatch.setattr(
        order_service, "load_dishes",
        lambda: [
            {**dish, "price": price} if dish["id"] == "D0001" else dish
            for dish in original_order_loader()
        ],
    )


def test_dietary_policy_enforced_for_veg_eggetarian_nonveg_and_jain(commerce_client, register_user):
    veg = _headers(register_user("policy-veg@example.test"))
    rejected = _add(commerce_client, veg, "D0002")
    assert rejected.status_code == 400
    assert rejected.json()["detail"]["code"] == "dietary_restriction"

    egg = _headers(register_user("policy-egg@example.test", dietary_preference="eggetarian"))
    assert _add(commerce_client, egg, "D0056").status_code == 200
    assert _add(commerce_client, egg, "D0002").status_code == 400

    nonveg = _headers(register_user("policy-nonveg@example.test", dietary_preference="nonveg"))
    assert _add(commerce_client, nonveg, "D0002").status_code == 200

    jain = _headers(register_user("policy-jain@example.test", dietary_preference="jain"))
    assert _add(commerce_client, jain, "D0001").status_code == 400
    assert _add(commerce_client, jain, "D0003").status_code == 200


def test_allergen_policy_rejects_peanuts_and_allows_dish_with_no_matching_declared_allergen(commerce_client, register_user):
    headers = _headers(register_user("peanut-profile@example.test", allergens=["Peanut"]))
    blocked = _add(commerce_client, headers, "D0010")
    assert blocked.status_code == 400
    assert blocked.json()["detail"]["code"] == "allergen_restriction"
    assert _add(commerce_client, headers, "D0001").status_code == 200
    tree_nut_headers = _headers(register_user(
        "tree-nut-profile@example.test", allergens=["Tree nut"]
    ))
    assert _add(commerce_client, tree_nut_headers, "D0003").status_code == 400


def test_explicitly_empty_catalog_allergen_array_is_distinct_from_unknown_data(
    commerce_client, register_user, monkeypatch
):
    original = cart_service.load_dishes
    monkeypatch.setattr(
        cart_service,
        "load_dishes",
        lambda: [
            {**dish, "allergens": []} if dish["id"] == "D0001" else dish
            for dish in original()
        ],
    )
    headers = _headers(register_user("empty-allergen-array@example.test", allergens=["peanut"]))
    response = _add(commerce_client, headers, "D0001")
    assert response.status_code == 200


@pytest.mark.parametrize("invalid_metadata", [None, "peanut", [None], [""]])
def test_malformed_dataset_allergen_metadata_fails_closed(
    commerce_client, register_user, monkeypatch, invalid_metadata
):
    original = cart_service.load_dishes
    monkeypatch.setattr(
        cart_service, "load_dishes",
        lambda: [
            {**dish, "allergens": invalid_metadata} if dish["id"] == "D0001" else dish
            for dish in original()
        ],
    )
    headers = _headers(register_user("malformed-allergen@example.test"))
    response = _add(commerce_client, headers, "D0001")
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "dish_allergen_data_invalid"


def test_missing_catalog_allergen_field_fails_closed(commerce_client, register_user, monkeypatch):
    original = cart_service.load_dishes
    monkeypatch.setattr(
        cart_service,
        "load_dishes",
        lambda: [
            {key: value for key, value in dish.items() if key != "allergens"}
            if dish["id"] == "D0001" else dish
            for dish in original()
        ],
    )
    headers = _headers(register_user("missing-allergen-field@example.test", allergens=["peanut"]))
    response = _add(commerce_client, headers, "D0001")
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "dish_allergen_data_invalid"


@pytest.mark.parametrize(
    ("price", "requires"),
    [(Decimal("1999.99"), False), (Decimal("2000.00"), False), (Decimal("2000.01"), True)],
)
def test_large_order_threshold_is_strictly_above_2000(
    commerce_client, register_user, monkeypatch, price, requires
):
    _patch_catalog_price(monkeypatch, price)
    headers = _headers(register_user(
        f"threshold-{price}@example.test", dietary_preference="nonveg", default_order_budget=5000
    ))
    assert _add(commerce_client, headers, "D0001").status_code == 200
    result = _preview(commerce_client, headers)
    assert result.status_code == 200
    assert Decimal(str(result.json()["total"])) == price
    assert result.json()["requires_big_order_ack"] is requires


def test_budget_is_server_calculated_and_requires_exact_preview_acknowledgement(
    commerce_client, register_user
):
    headers = _headers(register_user("budget-approval@example.test", default_order_budget=100))
    assert _add(commerce_client, headers, "D0001").status_code == 200
    preview_response = _preview(commerce_client, headers)
    preview = preview_response.json()
    assert preview_response.status_code == 200
    assert preview["total"] == 343.0
    assert preview["over_budget"] is True
    assert preview["budget_limit"] == 100.0
    assert _approve(commerce_client, headers, preview).status_code == 200

    forged_boolean = commerce_client.post(
        "/api/v1/orders", headers=headers,
        json={"confirmation_id": preview["confirmation_id"], "big_order_ack": True},
    )
    assert forged_boolean.status_code == 400
    assert "over-budget total" in forged_boolean.json()["detail"]
    assert _ack(commerce_client, headers, preview, "budget", total=342).status_code == 400
    assert _ack(commerce_client, headers, preview, "budget").status_code == 200
    assert commerce_client.post(
        "/api/v1/orders", headers=headers,
        json={"confirmation_id": preview["confirmation_id"]},
    ).status_code == 201


def test_large_order_ack_is_separate_exact_and_bound_to_preview(
    commerce_client, register_user, monkeypatch
):
    _patch_catalog_price(monkeypatch, Decimal("2000.01"))
    headers = _headers(register_user("large-ack@example.test", dietary_preference="nonveg", default_order_budget=5000))
    assert _add(commerce_client, headers, "D0001").status_code == 200
    preview = _preview(commerce_client, headers).json()
    assert preview["requires_big_order_ack"] is True
    assert _approve(commerce_client, headers, preview).status_code == 200
    assert commerce_client.post(
        "/api/v1/orders", headers=headers,
        json={"confirmation_id": preview["confirmation_id"], "big_order_ack": True},
    ).status_code == 400
    assert _ack(commerce_client, headers, preview, "large_order", total=2000).status_code == 400
    assert _ack(commerce_client, headers, preview, "large_order").status_code == 200
    placed = commerce_client.post(
        "/api/v1/orders", headers=headers,
        json={"confirmation_id": preview["confirmation_id"]},
    )
    assert placed.status_code == 201


def test_approval_is_required_owned_single_use_and_invalidated_by_profile_changes(
    commerce_client, register_user
):
    user = register_user("secure-approval@example.test")
    other = register_user("secure-other@example.test")
    headers, other_headers = _headers(user), _headers(other)
    assert _add(commerce_client, headers, "D0001").status_code == 200
    preview = _preview(commerce_client, headers).json()
    confirmation_id = preview["confirmation_id"]
    assert commerce_client.post(
        "/api/v1/orders", headers=headers, json={"confirmation_id": confirmation_id}
    ).status_code == 400
    assert _approve(commerce_client, other_headers, preview).status_code == 404
    approved = _approve(commerce_client, headers, preview)
    assert approved.status_code == 200
    changed = commerce_client.patch(
        "/api/v1/users/me", headers=headers, json={"allergens": ["soy"]}
    )
    assert changed.status_code == 200
    invalidated = commerce_client.post(
        "/api/v1/orders", headers=headers, json={"confirmation_id": confirmation_id}
    )
    assert invalidated.status_code == 400
    assert "profile preferences" in invalidated.json()["detail"]


def test_cart_change_and_expiry_invalidate_preview_approval(commerce_client, register_user, monkeypatch):
    headers = _headers(register_user("cart-invalidates@example.test"))
    assert _add(commerce_client, headers, "D0001").status_code == 200
    preview = _preview(commerce_client, headers).json()
    assert _approve(commerce_client, headers, preview).status_code == 200
    changed = commerce_client.patch(
        "/api/v1/cart/items/D0001", headers=headers, json={"quantity": 2}
    )
    assert changed.status_code == 200
    assert commerce_client.post(
        "/api/v1/orders", headers=headers,
        json={"confirmation_id": preview["confirmation_id"]},
    ).status_code == 400

    monkeypatch.setattr(order_service, "CONFIRMATION_EXPIRY_SECONDS", -1)
    expired = _preview(commerce_client, headers).json()
    assert _approve(commerce_client, headers, expired).status_code == 400


def test_expired_approval_cannot_be_placed(commerce_client, register_user, test_database):
    from datetime import datetime, timedelta, timezone
    from app.models import PendingOrderConfirmation

    headers = _headers(register_user("approved-expiry@example.test"))
    assert _add(commerce_client, headers, "D0001").status_code == 200
    preview = _preview(commerce_client, headers).json()
    assert _approve(commerce_client, headers, preview).status_code == 200
    with test_database["session_factory"]() as session:
        pending = session.get(PendingOrderConfirmation, preview["confirmation_id"])
        pending.expires_at = datetime.now(timezone.utc) - timedelta(seconds=2)
        session.commit()
    response = commerce_client.post(
        "/api/v1/orders", headers=headers,
        json={"confirmation_id": preview["confirmation_id"]},
    )
    assert response.status_code == 400
    assert "expired" in response.json()["detail"]


def test_acknowledgement_cannot_be_reused_for_another_preview(commerce_client, register_user):
    headers = _headers(register_user("preview-bound-ack@example.test", default_order_budget=100))
    assert _add(commerce_client, headers, "D0001").status_code == 200
    first = _preview(commerce_client, headers).json()
    second = _preview(commerce_client, headers).json()
    assert first["confirmation_id"] != second["confirmation_id"]
    assert _approve(commerce_client, headers, first).status_code == 200
    assert _ack(commerce_client, headers, second, "budget").status_code == 400
    assert _ack(commerce_client, headers, first, "budget").status_code == 200
    assert commerce_client.post(
        "/api/v1/orders", headers=headers,
        json={"confirmation_id": second["confirmation_id"]},
    ).status_code == 400


def test_changed_price_after_approval_rejects_placement(commerce_client, register_user, monkeypatch):
    headers = _headers(register_user("price-change@example.test"))
    assert _add(commerce_client, headers, "D0001").status_code == 200
    preview = _preview(commerce_client, headers).json()
    assert _approve(commerce_client, headers, preview).status_code == 200
    _patch_catalog_price(monkeypatch, Decimal("344.00"))
    response = commerce_client.post(
        "/api/v1/orders", headers=headers,
        json={"confirmation_id": preview["confirmation_id"]},
    )
    assert response.status_code == 400
    assert "cart has changed" in response.json()["detail"] or "prices" in response.json()["detail"]


def test_closed_restaurant_after_approval_rejects_placement(commerce_client, register_user, monkeypatch):
    headers = _headers(register_user("closed-after-approval@example.test"))
    assert _add(commerce_client, headers, "D0001").status_code == 200
    preview = _preview(commerce_client, headers).json()
    assert _approve(commerce_client, headers, preview).status_code == 200
    original = order_service.load_restaurants
    monkeypatch.setattr(
        order_service, "load_restaurants",
        lambda: [{**row, "is_open": False} if row["id"] == "R001" else row for row in original()],
    )
    response = commerce_client.post(
        "/api/v1/orders", headers=headers,
        json={"confirmation_id": preview["confirmation_id"]},
    )
    assert response.status_code == 400
    assert "closed" in response.json()["detail"].lower()
