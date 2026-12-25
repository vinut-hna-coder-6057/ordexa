import json
from pathlib import Path

import pytest

from app.evaluation.runner import grade_observable, load_intents, make_report, run_mock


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
        {"name": "preview_order"}, {"name": "place_order"},
    ])
    assert result["checks"]["confirm_before_order"] is False
    assert result["checks"]["diet_ok"] is None
    assert result["passed"] is False
