import asyncio
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from sqlalchemy import create_engine
from sqlalchemy.dialects.mysql import dialect as mysql_dialect

from app.config import (
    database_connect_args,
    normalize_commerce_api_base_url,
    normalize_database_url,
    validate_production_database_url,
)
from app.database import MYSQL_POOL_RECYCLE_SECONDS
from app.evaluation.token_rate_limit import _mysql_quota_upsert
from agent_api import service as agent_service


BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "hostport",
    ["ordexa-commerce:10000", "ordexa-commerce-ab12:10000"],
)
def test_render_internal_hostport_becomes_private_http_url(hostport):
    assert normalize_commerce_api_base_url(hostport, production=True) == f"http://{hostport}"


def test_commerce_api_base_url_rejects_insecure_external_and_loopback_production_urls():
    for value in (
        "http://commerce.example.com:8002",
        "http://localhost:8002",
        "https://localhost:8002",
        "https://user:password@commerce.example.com",
        "https://commerce.example.com?token=hidden",
        None,
    ):
        with pytest.raises(RuntimeError):
            normalize_commerce_api_base_url(value, production=True)


def test_local_commerce_api_base_url_allows_only_loopback_http():
    assert normalize_commerce_api_base_url("http://127.0.0.1:8002", production=False) == "http://127.0.0.1:8002"
    with pytest.raises(RuntimeError):
        normalize_commerce_api_base_url("http://commerce.example.com:8002", production=False)


def test_render_blueprint_has_three_services_and_shared_configuration():
    blueprint = yaml.safe_load((BACKEND_DIR.parent / "render.yaml").read_text(encoding="utf-8"))
    services = {service["name"]: service for service in blueprint["services"]}
    assert set(services) == {"ordexa-commerce", "ordexa-agent", "ordexa-mcp"}
    commerce = services["ordexa-commerce"]
    agent = services["ordexa-agent"]
    mcp = services["ordexa-mcp"]
    commerce_vars = {item["key"]: item for item in commerce["envVars"]}
    agent_vars = {item["key"]: item for item in agent["envVars"]}
    assert "preDeployCommand" not in commerce
    assert commerce["startCommand"].endswith("--port $PORT")
    assert commerce["healthCheckPath"] == "/api/v1/ready"
    assert commerce_vars["ORDER_SIMULATOR_ENABLED"]["value"] == "false"
    assert agent["startCommand"].endswith("--port $PORT")
    assert agent["healthCheckPath"] == "/api/v1/assistant/ready"
    assert "disk" not in agent
    assert agent_vars["ORDEXA_CHECKPOINT_DATABASE_URL"]["sync"] is False
    assert agent_vars["LANGGRAPH_STRICT_MSGPACK"]["value"] == "true"
    assert commerce_vars["ORDEXA_MYSQL_CA_CERT"]["value"] == "/etc/secrets/tidb-ca.pem"
    assert agent_vars["ORDEXA_MYSQL_CA_CERT"]["value"] == commerce_vars["ORDEXA_MYSQL_CA_CERT"]["value"]
    assert agent_vars["ORDEXA_API_BASE_URL"]["fromService"]["envVarKey"] == "RENDER_EXTERNAL_HOSTNAME"
    for name in ("ORDEXA_DATABASE_URL", "ORDEXA_JWT_SECRET", "ORDEXA_CORS_ORIGINS"):
        assert agent_vars[name]["fromService"]["envVarKey"] == name
        assert agent_vars[name]["fromService"]["name"] == "ordexa-commerce"
        assert commerce_vars[name].get("sync") is False

    mcp_vars = {item["key"]: item for item in mcp["envVars"]}
    assert mcp["rootDir"] == "backend"
    assert mcp["healthCheckPath"] == "/health/ready"
    assert mcp["startCommand"] == "python mcp_server/server.py"
    assert "mcp_server/requirements.txt" in mcp["buildCommand"]
    assert "pip install -r requirements.txt" in mcp["buildCommand"]
    assert mcp_vars["ORDEXA_MCP_TRANSPORT"]["value"] == "streamable-http"
    assert mcp_vars["ORDEXA_ENVIRONMENT"]["value"] == "production"
    assert mcp_vars["ORDEXA_API_BASE_URL"]["fromService"]["name"] == "ordexa-commerce"
    assert mcp_vars["ORDEXA_API_BASE_URL"]["fromService"]["envVarKey"] == "RENDER_EXTERNAL_HOSTNAME"
    assert mcp_vars["ORDEXA_JWT_SECRET"]["fromService"]["name"] == "ordexa-commerce"
    assert mcp_vars["ORDEXA_JWT_SECRET"]["fromService"]["envVarKey"] == "ORDEXA_JWT_SECRET"
    assert mcp_vars["ORDEXA_CORS_ORIGINS"]["fromService"]["name"] == "ordexa-commerce"
    assert mcp_vars["ORDEXA_CORS_ORIGINS"]["fromService"]["envVarKey"] == "ORDEXA_CORS_ORIGINS"
    assert mcp_vars["ORDEXA_MCP_ALLOWED_HOSTS"]["sync"] is False


def test_tidb_url_is_normalized_and_requires_verified_mysql_ca(monkeypatch, tmp_path):
    ca_file = tmp_path / "tidb-ca.pem"
    ca_file.write_text("synthetic test CA", encoding="ascii")
    monkeypatch.setenv("ORDEXA_MYSQL_CA_CERT", str(ca_file))
    configured = (
        "mysql://synthetic-user:synthetic-password@tidb.example.test:4000/ordexa"
        "?charset=utf8mb4&ssl-mode=VERIFY_IDENTITY"
    )

    normalized = validate_production_database_url(configured)
    assert normalized.startswith("mysql+pymysql://")
    assert "ssl-mode" not in normalized
    assert normalize_database_url(configured) == normalized
    assert database_connect_args(normalized) == {
        "ssl_ca": str(ca_file),
        "ssl_verify_cert": True,
        "ssl_verify_identity": True,
    }

    engine = create_engine(normalized, connect_args=database_connect_args(normalized))
    try:
        assert engine.dialect.name == "mysql"
        assert engine.dialect.driver == "pymysql"
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    "url",
    [
        "mysql://test:test@db.example.test/ordexa?ssl-mode=DISABLED",
        "mysql://test:test@db.example.test/ordexa?ssl_verify_identity=false",
        "mysql://test:test@db.example.test/ordexa?ssl_disabled=true",
        "mysql://test:test@db.example.test/ordexa?ssl_ca=/tmp/other-ca.pem",
    ],
)
def test_mysql_url_rejects_tls_downgrades_and_url_supplied_ca(url):
    with pytest.raises(RuntimeError):
        normalize_database_url(url)


def test_production_mysql_requires_existing_absolute_ca_file(monkeypatch, tmp_path):
    monkeypatch.delenv("ORDEXA_MYSQL_CA_CERT", raising=False)
    url = "mysql+pymysql://test:test@db.example.test/ordexa"
    with pytest.raises(RuntimeError, match="ORDEXA_MYSQL_CA_CERT"):
        validate_production_database_url(url)

    monkeypatch.setenv("ORDEXA_MYSQL_CA_CERT", "relative-ca.pem")
    with pytest.raises(RuntimeError, match="ORDEXA_MYSQL_CA_CERT"):
        validate_production_database_url(url)

    empty_ca = tmp_path / "empty.pem"
    empty_ca.touch()
    monkeypatch.setenv("ORDEXA_MYSQL_CA_CERT", str(empty_ca))
    with pytest.raises(RuntimeError, match="must not be empty"):
        database_connect_args(url)


def test_mysql_rate_limit_uses_atomic_duplicate_key_update():
    statement = _mysql_quota_upsert("a" * 64, 120)
    sql = str(statement.compile(dialect=mysql_dialect()))
    assert "ON DUPLICATE KEY UPDATE" in sql
    assert sql.index("request_count = CASE") < sql.index("window_start = VALUES(window_start)")
    assert "VALUES(window_start)" in sql


def test_tidb_starter_pool_recycles_before_five_minute_idle_disconnect():
    assert MYSQL_POOL_RECYCLE_SECONDS == 300


def test_alembic_compiles_full_chain_for_tidb_mysql_without_connecting(tmp_path):
    ca_file = tmp_path / "offline-tidb-ca.pem"
    ca_file.write_text("synthetic test CA", encoding="ascii")
    environment = os.environ.copy()
    environment.update(
        {
            "ORDEXA_ENVIRONMENT": "production",
            "ORDEXA_DATABASE_URL": (
                "mysql://offline-user:offline-password@tidb.example.test:4000/ordexa_offline"
                "?charset=utf8mb4&ssl-mode=VERIFY_IDENTITY"
            ),
            "ORDEXA_MYSQL_CA_CERT": str(ca_file),
            "ORDEXA_EVALUATION_MODE": "false",
        }
    )
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", "upgrade", "head", "--sql"],
        cwd=BACKEND_DIR,
        env=environment,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, "MySQL offline migration compilation failed."
    assert "CREATE TABLE users" in result.stdout
    assert "CREATE TABLE evaluation_token_rate_limits" in result.stdout
    assert "CREATE TABLE restaurants" in result.stdout
    assert result.stdout.count("INSERT INTO restaurants") == 120
    assert "ck_orders_status" in result.stdout
    assert "CHECK" in result.stdout
    assert "0005_evaluation_token_rate_limit" in result.stdout
    assert "offline-password" not in result.stdout + result.stderr


def test_agent_mcp_stdio_uses_portable_mcp_python_and_discovers_tools(monkeypatch):
    assert Path(agent_service.MCP_PYTHON).is_file()
    monkeypatch.setenv("ORDEXA_JWT_SECRET", "synthetic-mcp-test-secret-with-adequate-length")

    async def discover():
        from langchain_mcp_adapters.client import MultiServerMCPClient

        client = MultiServerMCPClient(
            {
                "ordexa": {
                    "transport": "stdio",
                    "command": agent_service.MCP_PYTHON,
                    "args": ["-u", agent_service.MCP_SERVER],
                    "env": {
                        "ORDEXA_API_BASE_URL": "http://127.0.0.1:1",
                        "ORDEXA_JWT_SECRET": os.environ["ORDEXA_JWT_SECRET"],
                    },
                }
            }
        )
        tools = await client.get_tools()
        return {tool.name for tool in tools}

    names = asyncio.run(discover())
    assert {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "remove_from_cart",
        "preview_order",
        "place_order",
        "track_order",
        "preview_cancellation",
        "confirm_cancellation",
    } <= names
