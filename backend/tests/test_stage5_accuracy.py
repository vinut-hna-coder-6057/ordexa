import asyncio
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from fastapi.security import HTTPAuthorizationCredentials
from langchain_core.messages import AIMessage, ToolMessage

from agent_api import main as agent_api
from agent_api.main import _safe_tool_summary
from agent_api.main import _tool_failed
from agent_api.service import SYSTEM_PROMPT
from app.auth import bearer_scheme, get_current_user


@pytest.mark.parametrize(
    ("name", "payload", "expected"),
    [
        ("view_cart", {"item_count": 1}, "Cart pricing unavailable"),
        ("preview_order", {"confirmation_id": "preview-test"}, "Preview pricing unavailable"),
        ("place_order", {"order_id": "order-test"}, "Placement result unavailable"),
        ("track_order", {"order_id": "order-test"}, "Order status unavailable"),
        ("confirm_cancellation", {"order_id": "order-test"}, "Cancellation result unavailable"),
    ],
)
def test_incomplete_commerce_results_do_not_invent_price_or_success(name, payload, expected):
    summary = _safe_tool_summary(name, payload)
    assert summary == expected
    assert "₹0" not in summary
    assert "confirmed" not in summary.casefold()
    assert "updated" not in summary.casefold()


def test_tool_summaries_preserve_commerce_price_and_order_status():
    assert _safe_tool_summary("view_cart", {"item_count": 2, "total": 318.5}) == (
        "Cart has 2 items · total ₹318.5"
    )
    assert _safe_tool_summary("preview_order", {"total": 368.5}) == (
        "Preview total ₹368.5 · ETA unavailable"
    )
    assert _safe_tool_summary("place_order", {"status": "placed"}) == "Order placed · status placed"
    assert _safe_tool_summary("track_order", {"status": "out_for_delivery"}) == (
        "Order status: out_for_delivery"
    )
    assert _safe_tool_summary("confirm_cancellation", {"status": "cancelled"}) == "Order cancelled"


def test_preview_tool_summary_uses_commerce_eta_components_and_total():
    summary = _safe_tool_summary(
        "preview_order",
        {
            "total": 368.5,
            "eta_available": True,
            "prep_minutes": 12,
            "travel_minutes": 8,
            "eta_minutes": 20,
        },
    )
    assert "prep 12 min" in summary
    assert "travel 8 min" in summary
    assert "total ETA 20 minutes" in summary


def test_preview_without_eta_is_not_given_a_travel_time():
    summary = _safe_tool_summary(
        "preview_order",
        {"total": 368.5, "eta_available": False, "prep_minutes": 12},
    )
    assert "ETA unavailable" in summary
    assert "12 min" not in summary


def test_system_prompt_requires_grounded_availability_order_eta_and_price_claims():
    normalized = " ".join(SYSTEM_PROMPT.casefold().split())
    assert "restaurant as open" in normalized
    assert "dish's availability" in normalized
    assert "unverified" in normalized and "availability" in normalized
    assert "delivered" in normalized
    assert "never claim an operation succeeded unless its tool confirms success" in normalized
    assert "a preview is not a placed order" in normalized
    assert "status=error" in normalized
    assert "discount" in normalized and "delivery fee" in normalized
    assert "live navigation" in normalized
    assert "preparation" in normalized and "total eta" in normalized
    assert "unavailable" in normalized


def test_agent_profile_rules_cover_diet_conflicts_search_context_and_cart_proof():
    from agent_api.service import _profile_prompt

    prompt = " ".join(_profile_prompt({
        "dietary_preference": "veg",
        "city": "Hyderabad",
        "allergens": ["peanut"],
        "default_order_budget": "500.00",
    }).casefold().split())
    assert "ask whether they want to change the saved preference" in prompt
    assert "never change a profile from chat" in prompt
    assert "if they decline" in prompt
    assert "dish metadata" in prompt
    assert "saved city" in prompt
    assert "near me" in prompt and "never claim precise proximity" in prompt
    assert "price band is only a broad catalogue label" in prompt
    assert "verify the authoritative cart result" in prompt
    assert "use the authenticated customer's saved delivery address" in prompt
    assert "omit delivery_address so commerce can resolve it" in prompt
    assert "none recorded in this profile" not in prompt

    no_allergen_preferences = " ".join(_profile_prompt({
        "dietary_preference": "veg",
        "city": "Hyderabad",
        "allergens": [],
        "default_order_budget": "500.00",
    }).casefold().split())
    assert "allergens: none recorded in this profile" in no_allergen_preferences
    assert "not an allergen-free or cross-contact guarantee" in no_allergen_preferences


def test_agent_asks_which_cart_item_for_ambiguous_selection():
    prompt = " ".join(SYSTEM_PROMPT.casefold().split())
    assert "if a change request does not identify one item, ask which item" in prompt


def test_agent_asks_for_target_quantity_when_change_amount_is_missing():
    prompt = " ".join(SYSTEM_PROMPT.casefold().split())
    assert "no target quantity or amount, ask what quantity" in prompt


def test_agent_disambiguates_duplicate_cart_dish_names():
    prompt = " ".join(SYSTEM_PROMPT.casefold().split())
    assert "duplicate cart entries have the same dish name" in prompt
    assert "ask which restaurant/variant" in prompt


def test_agent_uses_cart_dish_id_for_unambiguous_quantity_change():
    prompt = " ".join(SYSTEM_PROMPT.casefold().split())
    assert "use only the matched cart dish_id" in prompt
    assert "report the returned cart state after the change" in prompt


def test_address_and_allergen_prompt_requires_clarification_and_precise_wording():
    prompt = " ".join(SYSTEM_PROMPT.casefold().split())
    assert "if no saved address is available, ask for a complete street or locality address" in prompt
    assert "if the customer gives an incomplete alternate destination" in prompt
    assert "do not call preview_order or modify the cart while clarifying" in prompt
    assert "missing or invalid coordinates mean eta unavailable" in prompt
    assert "explicitly empty array means the catalog declares no known allergens" in prompt
    assert "does not guarantee the dish is allergen-free or safe from cross-contact" in prompt
    assert "missing, null, or malformed allergen metadata is unknown" in prompt
    assert "never call it safe, peanut-free" in prompt


def test_recommendations_apply_request_budget_without_changing_profile_budget():
    prompt = " ".join(SYSTEM_PROMPT.casefold().split())
    assert "apply a budget the customer states in the current request to this request only" in prompt
    assert "do not change their saved profile budget" in prompt
    assert "do not present a dish above the requested per-item limit as a suitable option" in prompt
    assert "calculate the proposed item subtotal as unit price multiplied by quantity" in prompt
    assert "only quote the actual total after commerce returns it" in prompt
    assert "never silently raise a budget" in prompt


def test_strict_allergen_alternatives_require_inspected_authoritative_menu_data():
    prompt = " ".join(SYSTEM_PROMPT.casefold().split())
    assert "inspect the actual menu metadata before recommending a dish or an alternative" in prompt
    assert "not proof that a dish is allergen-free or safe from cross-contact" in prompt
    assert "if the metadata is absent, malformed, or does not let you verify the restriction" in prompt
    assert "never describe uninspected fish, chicken, or other alternatives" in prompt


def test_diet_and_jain_recommendations_require_distinct_menu_fields():
    prompt = " ".join(SYSTEM_PROMPT.casefold().split())
    assert "use veg_type for vegetarian classification" in prompt
    assert "require jain_friendly=true for jain recommendations" in prompt
    assert "never infer either classification from a dish name, restaurant cuisine, or the other classification" in prompt
    assert "if required fields are unknown" in prompt


def test_vague_request_requires_preference_clarification_before_search_or_cart_change():
    prompt = " ".join(SYSTEM_PROMPT.casefold().split())
    assert "does not identify a meaningful food preference, cuisine, dish" in prompt
    assert "ask one concise question" in prompt
    assert "before searching menus or changing the cart" in prompt
    assert "a question that merely asks whether to add already-selected items is not clarification" in prompt
    assert "do not ask for preferences already stated" in prompt


def test_agent_does_not_invent_missing_menu_facts_or_dish_availability():
    prompt = " ".join(SYSTEM_PROMPT.casefold().split())
    assert "this catalog has no per-dish availability field" in prompt
    assert "do not invent ingredients, portion sizes, discounts, availability" in prompt
    assert "say it is unavailable or unverified" in prompt


def test_incomplete_city_address_is_a_clarification_not_a_tool_failure_summary():
    summary = _safe_tool_summary(
        "preview_order",
        {
            "status": "needs_clarification",
            "code": "delivery_address_incomplete",
            "message": "untrusted details are not shown",
        },
    )
    assert "street or locality" in summary
    assert "city name alone" in summary
    assert "untrusted details" not in summary


def test_activity_summary_does_not_expose_destination_coordinates():
    summary = _safe_tool_summary(
        "preview_order",
        {"delivery_latitude": 12.9716, "delivery_longitude": 77.5946},
        arguments=True,
    )
    assert summary == "Request sent"
    assert "12.9716" not in summary and "77.5946" not in summary


def test_agent_requests_profile_change_confirmation_without_mutating_saved_profile():
    from agent_api.service import SYSTEM_PROMPT

    prompt = " ".join(SYSTEM_PROMPT.casefold().split())
    assert "ask whether they want to change the saved preference" in prompt
    assert "never change a profile from chat" in prompt
    assert "if they decline, keep the saved restriction" in prompt
    assert "direct them to profile settings" in prompt
    assert "restaurant cuisine labels do not establish the dietary type" in prompt
    assert "inspect menu dish metadata" in prompt
    assert "do not repeat the same refusal" in prompt


def test_recommendation_checkout_flow_still_requires_preview_and_ui_confirmation():
    prompt = " ".join(SYSTEM_PROMPT.casefold().split())
    assert "before placing an order, preview it and obtain explicit customer confirmation" in prompt
    assert "only the authenticated checkout ui can record approval" in prompt
    assert "do not call place_order from chat" in prompt
    assert "confirmation id returned by preview_order" in prompt


def test_explicit_nonveg_profile_update_allows_only_after_saved_profile_changes(
    commerce_client, register_user
):
    user = register_user("explicit-diet-update@example.test", dietary_preference="veg").json()
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    initially_saved = commerce_client.get("/api/v1/users/me", headers=headers).json()
    assert initially_saved["dietary_preference"] == "veg"

    changed = commerce_client.patch(
        "/api/v1/users/me", headers=headers,
        json={"dietary_preference": "nonveg"},
    )
    assert changed.status_code == 200
    assert changed.json()["dietary_preference"] == "nonveg"
    add = commerce_client.post(
        "/api/v1/cart/items", headers=headers,
        json={"dish_id": "D0002", "quantity": 1},
    )
    assert add.status_code == 200
    assert add.json()["items"][0]["dish_id"] == "D0002"


def test_explicit_nonveg_profile_update_allows_only_after_saved_profile_changes(
    commerce_client, register_user
):
    user = register_user("explicit-diet-update@example.test", dietary_preference="veg").json()
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    initially_saved = commerce_client.get("/api/v1/users/me", headers=headers).json()
    assert initially_saved["dietary_preference"] == "veg"

    changed = commerce_client.patch(
        "/api/v1/users/me", headers=headers,
        json={"dietary_preference": "nonveg"},
    )
    assert changed.status_code == 200
    assert changed.json()["dietary_preference"] == "nonveg"
    add = commerce_client.post(
        "/api/v1/cart/items", headers=headers,
        json={"dish_id": "D0002", "quantity": 1},
    )
    assert add.status_code == 200
    assert add.json()["items"][0]["dish_id"] == "D0002"


@pytest.mark.parametrize("tool_name", ["place_order", "confirm_cancellation", "track_order"])
def test_agent_api_does_not_return_successful_claim_after_commerce_tool_error(
    monkeypatch, tmp_path, tool_name
):
    monkeypatch.setattr(agent_api, "CHECKPOINT_DB_PATH", tmp_path / f"{tool_name}.sqlite3")
    user = SimpleNamespace(
        id=f"accuracy-{tool_name}",
        profile=SimpleNamespace(
            dietary_preference="veg", city="Bengaluru", allergens=[],
            default_order_budget="500.00",
        ),
    )
    agent_api.app.dependency_overrides[bearer_scheme] = lambda: HTTPAuthorizationCredentials(
        scheme="Bearer", credentials=f"test-{tool_name}"
    )
    agent_api.app.dependency_overrides[get_current_user] = lambda: user

    async def build_agent(checkpointer, **kwargs):
        class ErrorAgent:
            async def ainvoke(self, input_value, config):
                return {
                    "messages": [
                        ToolMessage(
                            content="Commerce rejected the request",
                            tool_call_id="call-1",
                            name=tool_name,
                            status="error",
                        ),
                        AIMessage(content="The operation succeeded."),
                    ]
                }

        return ErrorAgent()

    monkeypatch.setattr(agent_api, "build_agent", build_agent)
    try:
        with TestClient(agent_api.app) as client:
            response = client.post(
                "/api/v1/assistant/chat",
                json={"session_id": "error-case", "message": "Do the operation"},
            )
    finally:
        agent_api.app.dependency_overrides.pop(bearer_scheme, None)
        agent_api.app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 502
    assert "reply" not in response.json()
    assert "succeeded" not in response.text.casefold()


def test_agent_api_reports_timeout_without_claiming_operation_success(monkeypatch, tmp_path):
    monkeypatch.setattr(agent_api, "CHECKPOINT_DB_PATH", tmp_path / "timeout.sqlite3")
    user = SimpleNamespace(
        id="accuracy-timeout",
        profile=SimpleNamespace(
            dietary_preference="veg", city="Bengaluru", allergens=[],
            default_order_budget="500.00",
        ),
    )
    agent_api.app.dependency_overrides[bearer_scheme] = lambda: HTTPAuthorizationCredentials(
        scheme="Bearer", credentials="test-timeout"
    )
    agent_api.app.dependency_overrides[get_current_user] = lambda: user

    async def build_agent(checkpointer, **kwargs):
        class TimeoutAgent:
            async def ainvoke(self, input_value, config):
                raise asyncio.TimeoutError()

        return TimeoutAgent()

    monkeypatch.setattr(agent_api, "build_agent", build_agent)
    try:
        with TestClient(agent_api.app) as client:
            response = client.post(
                "/api/v1/assistant/chat",
                json={"session_id": "timeout-case", "message": "Place my order"},
            )
    finally:
        agent_api.app.dependency_overrides.pop(bearer_scheme, None)
        agent_api.app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 504
    assert "reply" not in response.json()


@pytest.mark.parametrize(
    "value",
    [
        {"status": "error", "error": "rejected"},
        '{"status":"error","error":"rejected"}',
        SimpleNamespace(content=[SimpleNamespace(text='{"status":"error"}')]),
    ],
    ids=["dict", "json-text", "mcp-text-block"],
)
def test_mcp_business_error_payload_is_a_failed_tool_result(value):
    assert _tool_failed(value) is True


def test_agent_api_blocks_success_text_when_mcp_returns_json_business_error(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(agent_api, "CHECKPOINT_DB_PATH", tmp_path / "json-tool-error.sqlite3")
    user = SimpleNamespace(
        id="accuracy-json-tool-error",
        profile=SimpleNamespace(
            dietary_preference="veg", city="Bengaluru", allergens=[],
            default_order_budget="500.00",
        ),
    )
    agent_api.app.dependency_overrides[bearer_scheme] = lambda: HTTPAuthorizationCredentials(
        scheme="Bearer", credentials="test-json-tool-error"
    )
    agent_api.app.dependency_overrides[get_current_user] = lambda: user

    async def build_agent(checkpointer, **kwargs):
        class JsonErrorAgent:
            async def ainvoke(self, input_value, config):
                return {
                    "messages": [
                        ToolMessage(
                            content='{"status":"error","error":"Commerce rejected the dish"}',
                            tool_call_id="call-json-error",
                            name="add_to_cart",
                            status="success",
                        ),
                        AIMessage(content="I added that dish to your cart."),
                    ]
                }

        return JsonErrorAgent()

    monkeypatch.setattr(agent_api, "build_agent", build_agent)
    try:
        with TestClient(agent_api.app) as client:
            response = client.post(
                "/api/v1/assistant/chat",
                json={"session_id": "json-error", "message": "Add the dish"},
            )
    finally:
        agent_api.app.dependency_overrides.pop(bearer_scheme, None)
        agent_api.app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 502
    assert "reply" not in response.json()
    assert "added that dish" not in response.text.casefold()


@pytest.mark.parametrize("tool_name", ["place_order", "confirm_cancellation", "track_order"])
@pytest.mark.parametrize(
    "tool_output",
    [
        {"status": "error", "error": "Commerce rejected the request"},
        '{"status":"error","error":"Commerce rejected the request"}',
    ],
    ids=["dict-result", "json-result"],
)
def test_streaming_agent_suppresses_success_text_after_commerce_failure(
    monkeypatch, tmp_path, tool_name, tool_output
):
    claims = {
        "place_order": "The order was placed.",
        "confirm_cancellation": "The order was cancelled.",
        "track_order": "The order was delivered.",
    }
    monkeypatch.setattr(
        agent_api, "CHECKPOINT_DB_PATH", tmp_path / f"{tool_name}-stream-error.sqlite3"
    )
    user = SimpleNamespace(
        id="accuracy-stream-error",
        profile=SimpleNamespace(
            dietary_preference="veg", city="Bengaluru", allergens=[],
            default_order_budget="500.00",
        ),
    )
    agent_api.app.dependency_overrides[bearer_scheme] = lambda: HTTPAuthorizationCredentials(
        scheme="Bearer", credentials="test-stream-error"
    )
    agent_api.app.dependency_overrides[get_current_user] = lambda: user

    async def build_agent(checkpointer, **kwargs):
        class FailedStreamAgent:
            async def astream_events(self, input_value, config, version):
                yield {
                    "event": "on_tool_end",
                    "name": tool_name,
                    "data": {"output": tool_output},
                }
                yield {
                    "event": "on_chat_model_stream",
                    "name": "model",
                    "data": {"chunk": SimpleNamespace(content=claims[tool_name])},
                }

        return FailedStreamAgent()

    monkeypatch.setattr(agent_api, "build_agent", build_agent)
    try:
        with TestClient(agent_api.app) as client:
            response = client.post(
                "/api/v1/assistant/chat/stream",
                json={"session_id": "stream-error", "message": "Place my order"},
            )
    finally:
        agent_api.app.dependency_overrides.pop(bearer_scheme, None)
        agent_api.app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 200
    assert '"status": "failed"' in response.text
    assert 'event: error' in response.text
    assert 'event: done' not in response.text
    assert claims[tool_name] not in response.text


def test_agent_availability_and_price_evidence_is_not_conflated(commerce_client):
    from app.data.loader import load_dishes

    restaurants = commerce_client.get(
        "/api/v1/restaurants", params={"city": "Bengaluru"}
    ).json()["results"]
    assert restaurants
    assert all("is_open" in restaurant for restaurant in restaurants)
    dishes = load_dishes()
    assert dishes
    # Dish availability is not a field in the bundled menu. The Agent must not
    # infer it from the parent restaurant's is_open value.
    assert all("is_available" not in dish for dish in dishes)
    assert all("price" in dish for dish in dishes)


def test_closed_restaurant_is_not_reported_open_or_orderable(
    commerce_client, register_user, monkeypatch, test_database
):
    from app.models import Restaurant
    from app.services import cart_service, restaurant_service

    closed = [{**restaurant_service.load_restaurants()[0], "id": "R001", "is_open": False}]
    session = test_database["session_factory"]()
    session.get(Restaurant, "R001").is_open = False
    session.commit()
    session.close()
    monkeypatch.setattr(cart_service, "load_restaurants", lambda: closed)
    headers = {
        "Authorization": f"Bearer {register_user('closed-shop@example.test').json()['access_token']}"
    }
    listed = commerce_client.get("/api/v1/restaurants", params={"city": closed[0]["city"]})
    open_only = commerce_client.get(
        "/api/v1/restaurants",
        params={"city": closed[0]["city"], "is_open": True},
    )
    add = commerce_client.post(
        "/api/v1/cart/items", headers=headers,
        json={"dish_id": "D0001", "quantity": 1},
    )

    assert any(row["id"] == "R001" and row["is_open"] is False for row in listed.json()["results"])
    assert all(row["id"] != "R001" for row in open_only.json()["results"])
    assert add.status_code == 400
    assert add.json()["detail"] == "This restaurant is currently closed"


def test_two_users_keep_cart_totals_order_history_and_profiles_separate(
    commerce_client, register_user
):
    user_a = register_user(
        "accuracy-a@example.test", city="Bengaluru", dietary_preference="veg",
        default_order_budget=2000,
    ).json()
    user_b = register_user(
        "accuracy-b@example.test", city="Pune", dietary_preference="jain",
        default_order_budget=2000,
    ).json()
    headers_a = {"Authorization": f"Bearer {user_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}

    cart_a = commerce_client.post(
        "/api/v1/cart/items", headers=headers_a,
        json={"dish_id": "D0001", "quantity": 2},
    ).json()
    cart_b = commerce_client.post(
        "/api/v1/cart/items", headers=headers_b,
        json={"dish_id": "D0003", "quantity": 3},
    ).json()
    price_a = commerce_client.get("/api/v1/dishes/D0001").json()["price"]
    price_b = commerce_client.get("/api/v1/dishes/D0003").json()["price"]

    assert [item["dish_id"] for item in cart_a["items"]] == ["D0001"]
    assert [item["dish_id"] for item in cart_b["items"]] == ["D0003"]
    assert cart_a["item_count"] == 2 and cart_a["total"] == price_a * 2
    assert cart_b["item_count"] == 3 and cart_b["total"] == price_b * 3

    order_ids = []
    for headers in (headers_a, headers_b):
        preview = commerce_client.post(
            "/api/v1/orders/preview", headers=headers,
            json={"delivery_address": "Isolated test destination"},
        ).json()
        assert preview["total"] == preview["subtotal"] + preview["delivery_fee"]
        assert commerce_client.post(
            "/api/v1/orders/approval", headers=headers,
            json={"confirmation_id": preview["confirmation_id"]},
        ).status_code == 200
        placed = commerce_client.post(
            "/api/v1/orders", headers=headers,
            json={"confirmation_id": preview["confirmation_id"]},
        )
        assert placed.status_code == 201
        order_ids.append(placed.json()["order_id"])

    history_a = commerce_client.get("/api/v1/orders", headers=headers_a).json()
    history_b = commerce_client.get("/api/v1/orders", headers=headers_b).json()
    assert [row["order_id"] for row in history_a] == [order_ids[0]]
    assert [row["order_id"] for row in history_b] == [order_ids[1]]
    assert order_ids[1] not in {row["order_id"] for row in history_a}
    assert order_ids[0] not in {row["order_id"] for row in history_b}

    update = commerce_client.patch(
        "/api/v1/users/me", headers=headers_a,
        json={"city": "Chennai", "dietary_preference": "eggetarian"},
    )
    assert update.status_code == 200
    assert commerce_client.get("/api/v1/users/me", headers=headers_a).json()["city"] == "Chennai"
    assert commerce_client.get("/api/v1/users/me", headers=headers_b).json()["city"] == "Pune"


@pytest.mark.parametrize(
    ("intent_id", "expected_rule"),
    [
        (4, "do not call any tool for a vague food request"),
        (11, "if that cart is empty, say it is empty"),
        (18, 'for a request such as "make it two"'),
        (25, "do not start a restaurant search or offer generic suggestions"),
        (32, "ask one specific question about what they want to add"),
        (39, "before searching, retrieving menus, or changing the cart"),
    ],
)
def test_failed_clarification_intents_have_specific_no_guessing_contract(
    intent_id, expected_rule
):
    prompt = " ".join(SYSTEM_PROMPT.casefold().split())
    assert expected_rule in prompt, f"clarification intent {intent_id} regressed"
    assert "otherwise ask which dish and quantity they mean" in prompt


@pytest.mark.parametrize(
    ("intent_id", "expected_rule"),
    [
        (3, "a named alternative must be an exact dish present"),
        (10, "if the field is missing, null, malformed, or otherwise incomplete"),
        (12, "check that exact dish's allergens array"),
        (19, "say you cannot verify an alternative and do not guess"),
        (26, "if a restricted allergen is declared, do not recommend that dish"),
        (33, "never supports an allergen-safe guarantee"),
        (40, "say commerce blocked an item only after an add_to_cart tool result"),
    ],
)
def test_failed_allergen_alternative_intents_require_menu_evidence(
    intent_id, expected_rule
):
    prompt = " ".join(SYSTEM_PROMPT.casefold().split())
    assert expected_rule in prompt, f"allergen intent {intent_id} regressed"
    assert "a successful get_menu result available in this conversation" in prompt
