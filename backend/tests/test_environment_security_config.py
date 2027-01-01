import asyncio
import secrets
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.config import (
    load_environment,
    order_simulator_authorized,
    order_simulator_enabled,
)
from app.security import create_access_token, decode_access_token, jwt_secret


def _valid_secret():
    return secrets.token_urlsafe(48)


def test_order_simulator_defaults_off_and_cannot_be_enabled_in_production(
    monkeypatch,
):
    monkeypatch.delenv("ORDER_SIMULATOR_ENABLED", raising=False)
    monkeypatch.delenv("ORDER_SIMULATOR_USER_IDS", raising=False)
    monkeypatch.setenv("ORDEXA_ENVIRONMENT", "development")
    assert order_simulator_enabled() is False
    assert order_simulator_authorized("demo-user") is False

    monkeypatch.setenv("ORDER_SIMULATOR_ENABLED", "true")
    monkeypatch.setenv("ORDER_SIMULATOR_USER_IDS", "demo-user")
    monkeypatch.setenv("ORDEXA_ENVIRONMENT", "production")
    assert order_simulator_enabled() is False
    assert order_simulator_authorized("demo-user") is False


def test_order_simulator_requires_server_configured_allowlist(
    monkeypatch,
):
    monkeypatch.setenv("ORDEXA_ENVIRONMENT", "development")
    monkeypatch.setenv("ORDER_SIMULATOR_ENABLED", "true")
    monkeypatch.setenv("ORDER_SIMULATOR_USER_IDS", "demo-user,another-demo")
    assert order_simulator_enabled() is True
    assert order_simulator_authorized("demo-user") is True
    assert order_simulator_authorized("ordinary-user") is False


def test_root_env_secret_is_shared_by_commerce_agent_and_mcp(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    secret = _valid_secret()
    env_file.write_text(f"ORDEXA_JWT_SECRET={secret}\n", encoding="utf-8")
    monkeypatch.delenv("ORDEXA_JWT_SECRET", raising=False)

    assert load_environment(env_file) is True
    assert jwt_secret() == secret
    token = create_access_token("temporary-user")
    assert decode_access_token(token)["sub"] == "temporary-user"

    from app.auth import decode_access_token as commerce_decode
    from agent_api import service

    assert commerce_decode(token)["sub"] == "temporary-user"
    # MCP uses the same app.security decoder in its separate process. Its
    # integration suite verifies that the token is accepted end to end.
    assert decode_access_token(token)["sub"] == "temporary-user"

    captured = {}
    names = {
        "search_restaurants", "get_menu", "add_to_cart", "view_cart",
        "remove_from_cart", "preview_order", "place_order", "track_order",
        "preview_cancellation",
        "confirm_cancellation",
    }

    class FakeMCPClient:
        def __init__(self, config):
            captured.update(config)

        async def get_tools(self):
            return [SimpleNamespace(name=name) for name in names]

    monkeypatch.setattr(service, "ChatGoogleGenerativeAI", lambda **kwargs: object())
    monkeypatch.setattr(service, "MultiServerMCPClient", FakeMCPClient)
    monkeypatch.setattr(service, "create_agent", lambda **kwargs: kwargs)
    asyncio.run(service.build_agent(checkpointer=None))

    assert captured["ordexa"]["env"]["ORDEXA_JWT_SECRET"] == secret


def test_process_environment_secret_takes_precedence_over_root_env(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    process_secret = _valid_secret()
    file_secret = _valid_secret()
    env_file.write_text(f"ORDEXA_JWT_SECRET={file_secret}\n", encoding="utf-8")
    monkeypatch.setenv("ORDEXA_JWT_SECRET", process_secret)

    load_environment(env_file)

    assert jwt_secret() == process_secret


@pytest.mark.parametrize(
    "bad_secret",
    [None, "change-me-this-is-not-a-real-secret-123456", "x" * 48, "tiny-secret"],
    ids=["missing", "placeholder", "low-entropy", "short"],
)
def test_jwt_secret_rejects_missing_placeholder_weak_and_short_values(
    monkeypatch, bad_secret
):
    if bad_secret is None:
        monkeypatch.delenv("ORDEXA_JWT_SECRET", raising=False)
    else:
        monkeypatch.setenv("ORDEXA_JWT_SECRET", bad_secret)

    with pytest.raises(RuntimeError, match="non-placeholder, high-entropy"):
        jwt_secret()


def test_commerce_health_starts_without_dotenv_when_production_env_is_unset(
    monkeypatch, tmp_path
):
    from app.main import app

    monkeypatch.delenv("ORDEXA_JWT_SECRET", raising=False)
    assert load_environment(tmp_path / "no-production-dotenv") is False

    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
    with pytest.raises(RuntimeError):
        jwt_secret()


def test_agent_startup_without_dotenv_uses_process_environment(monkeypatch, tmp_path):
    from agent_api import main as agent_api

    secret = _valid_secret()
    monkeypatch.setenv("ORDEXA_JWT_SECRET", secret)
    monkeypatch.setattr(
        agent_api, "CHECKPOINT_DB_PATH", tmp_path / "production-style-checkpoints.sqlite3"
    )
    assert load_environment(tmp_path / "no-agent-dotenv") is False

    async def build_without_external_ai(checkpointer, **kwargs):
        return object()

    monkeypatch.setattr(agent_api, "build_agent", build_without_external_ai)
    with TestClient(agent_api.app) as client:
        health = client.get("/api/v1/assistant/health")

    assert health.status_code == 200
    assert health.json()["agent_ready"] is True
    assert jwt_secret() == secret
