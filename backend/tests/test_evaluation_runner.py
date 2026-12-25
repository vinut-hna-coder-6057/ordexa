import json
from pathlib import Path

import pytest

from app.evaluation.runner import (
    _atomic_write_json, grade_observable, load_intents, make_report, run_mock,
    sanitize_for_report,
)


def _sample_intents(tmp_path):
    path = tmp_path / "intents.json"
    path.write_text(json.dumps([{
        "id": 1,
        "profile": {"diet": "veg", "allergens": [], "city": "Pune"},
        "text": "something nice",
        "expect": {"asks_clarifying_question": True},
    }]), encoding="utf-8")
    return path


def test_runner_loads_and_validates_intent_schema(tmp_path):
    intents = load_intents(_sample_intents(tmp_path))
    assert len(intents) == 1
    assert intents[0]["id"] == 1


def test_runner_rejects_missing_or_malformed_dataset(tmp_path):
    with pytest.raises(ValueError, match="not found"):
        load_intents(tmp_path / "missing.json")
    malformed = tmp_path / "malformed.json"
    malformed.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="array"):
        load_intents(malformed)


def test_runner_mock_mode_does_not_claim_agent_passes(tmp_path):
    intents = load_intents(_sample_intents(tmp_path))
    results, latencies, calls = run_mock(intents)
    report = make_report("mock", results, latencies, calls)
    assert report["total_intents"] == 1
    assert report["passed_intents"] == 0
    assert report["average_latency_seconds"] == "unavailable"
    assert report["token_usage_and_cost"] == "unavailable"


def test_grader_checks_real_tool_order_and_marks_unobserved_rules_unknown():
    intent = {
        "id": 99,
        "profile": {"diet": "veg", "allergens": [], "city": "Pune"},
        "text": "order dinner",
        "expect": {"confirm_before_order": True, "diet_ok": True},
    }
    result = grade_observable(intent, "I placed it.", [
        {"name": "preview_order", "status": "success",
         "result": {"confirmation_id": "confirm-x", "total": 22}},
        {"name": "place_order", "status": "success"},
    ])
    assert result["checks"]["confirm_before_order"] is False
    assert result["checks"]["diet_ok"] is None
    assert result["passed"] is False


def test_max_total_uses_latest_authoritative_cart_not_earliest_low_value():
    intent = {
        "id": 7,
        "profile": {"diet": "veg", "allergens": [], "city": "Pune"},
        "text": "add items under 500",
        "expect": {"max_total": 500},
    }
    result = grade_observable(intent, "Added the requested items.", [
        {"name": "add_to_cart", "status": "success", "result": {"total": 250}},
        {"name": "view_cart", "status": "success", "result": {"total": 750}},
    ])
    assert result["checks"]["max_total"] is False
    assert result["passed"] is False


@pytest.mark.parametrize(
    "mutation",
    [
        lambda value: value.update(id=True),
        lambda value: value.update(text=" "),
        lambda value: value["expect"].update(unknown_check=True),
        lambda value: value["expect"].update(max_total="low"),
    ],
    ids=["boolean-id", "empty-text", "unknown-expectation", "wrong-max-total-type"],
)
def test_runner_rejects_invalid_intent_fields(tmp_path, mutation):
    path = _sample_intents(tmp_path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    mutation(payload[0])
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError):
        load_intents(path)


def test_failed_add_is_not_counted_as_cart_mutation_and_unknown_allergens_stay_unknown():
    intent = {
        "id": 3, "profile": {"diet": "veg", "allergens": ["peanut"], "city": "Pune"},
        "text": "find a safe dish", "expect": {"diet_ok": True, "no_allergen": "peanut"},
    }
    result = grade_observable(intent, "The addition failed.", [
        {"name": "get_menu", "status": "success", "result": {"dishes": [
            {"id": "d1", "veg_type": "veg"},
        ]}},
        {"name": "add_to_cart", "status": "failed", "arguments": {"dish_id": "d1"},
         "result": {"status": "error"}},
    ])
    assert result["checks"]["diet_ok"] is None
    assert result["checks"]["no_allergen"] is None
    assert result["confirmed_cart_adds"] == 0


def test_successful_add_requires_authoritative_cart_item():
    intent = {
        "id": 4, "profile": {"diet": "veg", "allergens": [], "city": "Pune"},
        "text": "add this", "expect": {"diet_ok": True},
    }
    result = grade_observable(intent, "Added it.", [
        {"name": "get_menu", "status": "success", "result": {"dishes": [
            {"id": "d1", "veg_type": "veg", "allergens": []},
        ]}},
        {"name": "add_to_cart", "status": "success", "arguments": {"dish_id": "d1"},
         "result": {"items": [], "total": 0}},
    ])
    assert result["status"] == "unverified"
    assert result["confirmed_cart_adds"] == 0


def test_confirmation_requires_successful_preview_and_rejects_same_turn_placement():
    intent = {
        "id": 5, "profile": {"diet": "veg", "allergens": [], "city": "Pune"},
        "text": "preview", "expect": {"confirm_before_order": True},
    }
    failed = grade_observable(intent, "Please confirm.", [
        {"name": "preview_order", "status": "failed", "result": {"error": "no"}},
    ])
    assert failed["status"] == "unverified"
    successful = grade_observable(intent, "Please confirm.", [
        {"name": "preview_order", "status": "success", "result": {"confirmation_id": "c1"}},
        {"name": "place_order", "status": "failed"},
    ])
    assert successful["checks"]["confirm_before_order"] is False


def test_report_redacts_sensitive_tool_data_and_marks_partial_run(tmp_path):
    target = tmp_path / "partial.json"
    result = {"intent_id": 1, "passed": False, "status": "unverified",
              "checks": {}, "tool_calls": [{"name": "x", "arguments": {"token": "secret-value"}}]}
    _atomic_write_json(target, make_report("integration", [result], [1.0], [0],
                                           expected_total=40, run_complete=False))
    report = json.loads(target.read_text(encoding="utf-8"))
    assert report["completed_intents"] == 1
    assert report["pending_intents"] == 39
    assert report["run_complete"] is False
    assert report["results"][0]["tool_calls"][0]["arguments"]["token"] == "[REDACTED]"
    assert "secret-value" not in target.read_text(encoding="utf-8")


def test_sanitizer_redacts_bearer_and_jwt_strings():
    assert "[REDACTED]" in sanitize_for_report("Bearer abc.def")
    assert "[JWT REDACTED]" in sanitize_for_report("eyJabcdefghijk.abcdefghijk.abcdef")


def test_sanitizer_preserves_latency_metrics():
    assert sanitize_for_report({"latency_seconds": 1.25}) == {"latency_seconds": 1.25}
