import asyncio
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, text

from app.config import (
    LOCAL_CORS_ORIGINS,
    cors_origins,
    initialize_sqlite_parent,
    production_mode,
    validate_production_checkpoint_path,
    validate_production_database_url,
)
from app import main as commerce_main
from app.schemas.user import EvaluationTokenRequest
from mcp_server.config import remote_http_settings
from mcp_server import health as mcp_health


def test_cors_origins_uses_explicit_exact_http_origins():
    assert cors_origins("https://genie.example.test,https://admin.example.test/") == [
        "https://genie.example.test",
        "https://admin.example.test",
    ]


@pytest.mark.parametrize(
    "value",
    [
        "*",
        "https://*.example.test",
        "http://genie.example.test",
        "https://genie.example.test/path",
        "https://user:pass@genie.example.test",
        "https://genie.example.test,https://genie.example.test",
    ],
)
def test_cors_origins_rejects_wildcards_or_non_origins(value):
    with pytest.raises(RuntimeError):
        cors_origins(value)


def test_cors_origins_keeps_local_development_defaults():
    assert cors_origins("") == list(LOCAL_CORS_ORIGINS)


def test_production_persistence_requires_absolute_durable_sqlite_paths(tmp_path):
    assert production_mode("production") is True
    assert production_mode("development") is False
    durable_root = Path.home().parent / "ordexa-persistent-volume"
    commerce_url = f"sqlite:///{durable_root.as_posix()}/commerce.sqlite3"
    assert validate_production_database_url(commerce_url) == commerce_url
    checkpoint = validate_production_checkpoint_path(durable_root / "agent-checkpoints.sqlite3")
    assert checkpoint.is_absolute()

    for invalid in (
        None,
        "",
        "sqlite:///:memory:",
        "sqlite:///private-cache.db?mode=memory&uri=true",
        "sqlite:///relative.sqlite3",
        "postgresql://db/name",
    ):
        with pytest.raises(RuntimeError):
            validate_production_database_url(invalid)
    with pytest.raises(RuntimeError):
        validate_production_checkpoint_path(None)
    with pytest.raises(RuntimeError):
        validate_production_checkpoint_path("relative-checkpoints.sqlite3")
    with pytest.raises(RuntimeError):
        validate_production_checkpoint_path(
            durable_root / "commerce.sqlite3", commerce_url
        )


def test_sqlite_parent_directory_is_created_for_configured_database(tmp_path):
    database = tmp_path / "persistent" / "commerce.sqlite3"
    initialize_sqlite_parent(f"sqlite:///{database.as_posix()}")
    assert database.parent.is_dir()


def test_evaluation_token_input_normalizes_city_and_rejects_blank_or_invalid_values():
    request = EvaluationTokenRequest(diet="veg", city="  Pune  ", allergens=["Peanut"], budget=500)
    assert request.city == "Pune"
    assert request.allergens == ["peanut"]
    for payload in (
        {"diet": "unknown", "city": "Pune", "budget": 500},
        {"diet": "veg", "city": "   ", "budget": 500},
        {"diet": "veg", "city": "Pune", "allergens": ["\n"], "budget": 500},
        {"diet": "veg", "city": "Pune", "budget": 0},
    ):
        with pytest.raises(ValidationError):
            EvaluationTokenRequest(**payload)


def test_mcp_uses_platform_port_and_exact_reverse_proxy_host_allowlist():
    host, port, allowed = remote_http_settings({
        "PORT": "9080",
        "ORDEXA_MCP_ALLOWED_HOSTS": "mcp.example.test,mcp.example.test:443",
    })
    assert host == "0.0.0.0"
    assert port == 9080
    assert allowed == ["mcp.example.test", "mcp.example.test:443"]


def test_mcp_port_override_and_loopback_hosts_remain_available_for_local_tests():
    host, port, allowed = remote_http_settings({
        "ORDEXA_MCP_HOST": "127.0.0.1",
        "ORDEXA_MCP_PORT": "8123",
        "PORT": "9999",
    })
    assert host == "127.0.0.1"
    assert port == 8123
    assert allowed == ["127.0.0.1:8123", "localhost:8123"]


@pytest.mark.parametrize("value", ["*", "https://mcp.example.test", "mcp.example.test/path"])
def test_mcp_rejects_non_exact_allowed_hosts(value):
    with pytest.raises(RuntimeError):
        remote_http_settings({"ORDEXA_MCP_ALLOWED_HOSTS": value})


def test_commerce_readiness_requires_current_migration_and_health_stays_live(monkeypatch, tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'commerce-ready.sqlite3').as_posix()}")
    monkeypatch.setattr(commerce_main, "engine", engine)
    try:
        with TestClient(commerce_main.app) as client:
            assert client.get("/api/v1/health").json()["status"] == "healthy"
            not_migrated = client.get("/api/v1/ready")
            assert not_migrated.status_code == 503
            assert not_migrated.json()["reason"] == "database_unavailable_or_unversioned"

            from alembic.config import Config
            from alembic.script import ScriptDirectory

            config = Config(str(commerce_main.BACKEND_DIR / "alembic.ini"))
            config.set_main_option("script_location", str(commerce_main.BACKEND_DIR / "migrations"))
            head = ScriptDirectory.from_config(config).get_current_head()
            with engine.begin() as connection:
                connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
                connection.execute(text("INSERT INTO alembic_version (version_num) VALUES (:revision)"), {"revision": head})
            ready = client.get("/api/v1/ready")
            assert ready.status_code == 200
            assert ready.json()["ready"] is True
            assert ready.json()["schema_current"] is True
            assert head not in ready.text
    finally:
        engine.dispose()


def test_commerce_readiness_rejects_outdated_migration(monkeypatch, tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'commerce-old.sqlite3').as_posix()}")
    monkeypatch.setattr(commerce_main, "engine", engine)
    try:
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
            connection.execute(text("INSERT INTO alembic_version (version_num) VALUES ('outdated')"))
        with TestClient(commerce_main.app) as client:
            response = client.get("/api/v1/ready")
        assert response.status_code == 503
        assert response.json()["reason"] == "database_migration_required"
    finally:
        engine.dispose()


def _call_mcp_readiness(monkeypatch, response=None, error=None, method="GET"):
    class FakeResponse:
        status_code = response[0] if response else 0

        def json(self):
            if error == "malformed":
                raise ValueError("invalid JSON")
            return response[1]

    class FakeClient:
        def __init__(self, timeout):
            assert timeout == 3.0

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url):
            assert url == "http://commerce.internal/api/v1/ready"
            if error == "offline":
                import httpx

                raise httpx.ConnectError("private upstream detail", request=httpx.Request("GET", url))
            return FakeResponse()

    monkeypatch.setattr(mcp_health.httpx, "AsyncClient", FakeClient)
    middleware = mcp_health.CommerceReadinessMiddleware(
        lambda *_: pytest.fail("health path unexpectedly delegated"),
        "http://commerce.internal/",
    )
    messages = []

    async def receive():
        return {"type": "http.request", "body": b""}

    async def send(message):
        messages.append(message)

    asyncio.run(middleware({"type": "http", "path": "/health/ready", "method": method}, receive, send))
    status = next(message["status"] for message in messages if message["type"] == "http.response.start")
    body = json.loads(next(message["body"] for message in messages if message["type"] == "http.response.body"))
    return status, body


def test_mcp_readiness_requires_commerce_readiness(monkeypatch):
    status, body = _call_mcp_readiness(monkeypatch, response=(200, {"ready": True}))
    assert status == 200
    assert body == {"status": "ready", "service": "Ordexa MCP", "commerce_ready": True}

    status, body = _call_mcp_readiness(
        monkeypatch,
        response=(503, {"ready": False, "detail": "internal-secret"}),
    )
    assert status == 503
    assert body["commerce_ready"] is False
    assert "internal-secret" not in json.dumps(body)


@pytest.mark.parametrize("failure", ["malformed", "offline"])
def test_mcp_readiness_fails_closed_on_malformed_or_unreachable_commerce(monkeypatch, failure):
    status, body = _call_mcp_readiness(
        monkeypatch,
        response=(200, None),
        error=failure,
    )
    assert status == 503
    assert body["reason"] == "commerce_unavailable_or_unready"


def test_mcp_readiness_rejects_non_get_methods(monkeypatch):
    status, body = _call_mcp_readiness(monkeypatch, method="POST")
    assert status == 405
    assert body["status"] == "method_not_allowed"
