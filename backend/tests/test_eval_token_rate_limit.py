from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app.evaluation import token_rate_limit
from app.main import app
from app.models import EvaluationTokenRateLimit, User


PAYLOAD = {"diet": "veg", "city": "Pune", "allergens": [], "budget": 500}


def test_eval_token_limit_allows_requests_then_returns_429_and_does_not_affect_other_routes(
    commerce_client, test_database, monkeypatch
):
    monkeypatch.setenv("ORDEXA_EVAL_TOKEN_RATE_LIMIT", "2")
    monkeypatch.setenv("ORDEXA_EVAL_TOKEN_RATE_WINDOW_SECONDS", "60")
    assert commerce_client.post("/api/eval/token", json=PAYLOAD).status_code == 200
    assert commerce_client.post("/api/eval/token", json=PAYLOAD).status_code == 200

    limited = commerce_client.post("/api/eval/token", json=PAYLOAD)
    assert limited.status_code == 429
    assert limited.headers["retry-after"] == "60"
    assert limited.json() == {
        "detail": "Too many evaluation-token requests. Try again after the rate-limit window."
    }
    assert commerce_client.get("/api/v1/health").status_code == 200
    assert commerce_client.get("/api/v1/restaurants", params={"city": "Pune"}).status_code == 200

    with test_database["session_factory"]() as session:
        assert session.scalar(
            select(func.count()).select_from(User).where(User.is_evaluation.is_(True))
        ) == 2


def test_eval_token_rate_limit_window_expiry(commerce_client, monkeypatch):
    current = {"value": 120}
    monkeypatch.setattr(token_rate_limit.time, "time", lambda: current["value"])
    monkeypatch.setenv("ORDEXA_EVAL_TOKEN_RATE_LIMIT", "1")
    monkeypatch.setenv("ORDEXA_EVAL_TOKEN_RATE_WINDOW_SECONDS", "10")
    client = commerce_client
    assert client.post("/api/eval/token", json=PAYLOAD).status_code == 200
    assert client.post("/api/eval/token", json=PAYLOAD).status_code == 429
    current["value"] = 130
    assert client.post("/api/eval/token", json=PAYLOAD).status_code == 200


def test_eval_token_rate_limit_is_atomic_across_concurrent_sessions(tmp_path, monkeypatch):
    monkeypatch.setenv("ORDEXA_JWT_SECRET", "k7Vq2mN9xL4pR8tW3yB6cF1hJ5sD0aZq")
    engine = create_engine(
        f"sqlite:///{(tmp_path / 'rate-limit.sqlite3').as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 20},
    )
    EvaluationTokenRateLimit.__table__.create(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)

    def consume(_):
        with sessions() as session:
            return token_rate_limit.consume_evaluation_token_quota(
                session, "test-client", limit=5, window_seconds=60, now=180
            )

    try:
        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(consume, range(20)))
        assert sum(results) == 5
    finally:
        engine.dispose()


def test_eval_token_backend_failure_returns_safe_503(commerce_client, monkeypatch):
    monkeypatch.setenv("ORDEXA_EVAL_TOKEN_RATE_LIMIT", "3")

    def fail(*args, **kwargs):
        raise SQLAlchemyError("private database diagnostic")

    monkeypatch.setattr(
        "app.routers.evaluation.consume_evaluation_token_quota", fail
    )
    response = commerce_client.post("/api/eval/token", json=PAYLOAD)
    assert response.status_code == 503
    assert response.json() == {
        "detail": "Evaluation token issuance is temporarily unavailable."
    }
    assert "private database diagnostic" not in response.text


def test_rate_limit_configuration_has_defaults_and_rejects_unsafe_values():
    assert token_rate_limit.rate_limit_settings({}) == (60, 60)
    assert token_rate_limit.rate_limit_settings(
        {
            token_rate_limit.LIMIT_ENV_NAME: "9",
            token_rate_limit.WINDOW_ENV_NAME: "120",
        }
    ) == (9, 120)
    for invalid in ("0", "-1", "not-a-number", "100001"):
        with pytest.raises(ValueError):
            token_rate_limit.rate_limit_settings(
                {token_rate_limit.LIMIT_ENV_NAME: invalid}
            )
