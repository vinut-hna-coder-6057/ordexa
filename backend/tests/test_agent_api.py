import asyncio
import logging
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from fastapi.testclient import TestClient
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from agent_api import main as agent_api
from agent_api.service import GeminiInitializationError
from app.auth import bearer_scheme, get_current_user
from app.database import get_db
from fastapi.security import HTTPAuthorizationCredentials


@pytest.mark.parametrize(
    ("status_code", "payload", "expected"),
    [
        (200, {"ready": True}, True),
        (503, {"ready": False}, False),
        (200, {"status": "healthy"}, False),
    ],
)
def test_production_agent_readiness_requires_commerce_readiness(
    monkeypatch,
    status_code,
    payload,
    expected,
):
    monkeypatch.setenv("ORDEXA_ENVIRONMENT", "production")
    monkeypatch.setenv("ORDEXA_API_BASE_URL", "ordexa-commerce:10000")

    class Response:
        def __init__(self):
            self.status_code = status_code

        def json(self):
            return payload

    class Client:
        def __init__(self, timeout):
            assert timeout == 3.0

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def get(self, url):
            assert url == "http://ordexa-commerce:10000/api/v1/ready"
            return Response()

    monkeypatch.setattr(agent_api.httpx, "AsyncClient", Client)
    assert asyncio.run(agent_api._commerce_is_ready()) is expected


@pytest.fixture(autouse=True)
def authenticated_agent_request_override():
    user = SimpleNamespace(
        id="test-agent-user",
        profile=SimpleNamespace(
            delivery_address="123 Saved Test Street, Bengaluru",
            dietary_preference="veg",
            city="Bengaluru",
            allergens=[],
            default_order_budget="500.00",
        ),
    )
    agent_api.app.dependency_overrides[get_current_user] = lambda: user
    agent_api.app.dependency_overrides[bearer_scheme] = lambda: HTTPAuthorizationCredentials(
        scheme="Bearer", credentials="test-only-agent-token"
    )
    yield
    agent_api.app.dependency_overrides.pop(get_current_user, None)
    agent_api.app.dependency_overrides.pop(bearer_scheme, None)


class CountingModel(BaseChatModel):
    @property
    def _llm_type(self):
        return "test-counting-model"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        user_messages = sum(isinstance(message, HumanMessage) for message in messages)
        response = AIMessage(content=f"I can see {user_messages} user message(s).")
        return ChatResult(generations=[ChatGeneration(message=response)])

    def bind_tools(self, tools, **kwargs):
        return self


def test_chat_threads_remain_separate_and_checkpointer_closes_on_shutdown(monkeypatch, tmp_path):
    database = tmp_path / "api-lifecycle.sqlite3"
    monkeypatch.setattr(agent_api, "CHECKPOINT_DB_PATH", database)

    async def build_test_agent(checkpointer, **kwargs):
        return create_agent(
            model=CountingModel(),
            tools=[],
            system_prompt="Count the user messages in the conversation.",
            checkpointer=checkpointer,
        )

    monkeypatch.setattr(agent_api, "build_agent", build_test_agent)

    with TestClient(agent_api.app) as client:
        health = client.get("/api/v1/assistant/health")
        assert agent_api.app.state.checkpointer is not None
        first = client.post(
            "/api/v1/assistant/chat",
            json={"session_id": "session_a", "message": "First turn"},
        )
        second = client.post(
            "/api/v1/assistant/chat",
            json={"session_id": "session_a", "message": "Second turn"},
        )
        separate = client.post(
            "/api/v1/assistant/chat",
            json={"session_id": "session_b", "message": "Independent turn"},
        )

    assert health.status_code == 200
    assert health.json()["agent_ready"] is True
    assert first.status_code == 200
    assert first.json()["reply"] == "I can see 1 user message(s)."
    assert second.status_code == 200
    assert second.json()["reply"] == "I can see 2 user message(s)."
    assert separate.status_code == 200
    assert separate.json()["reply"] == "I can see 1 user message(s)."
    assert agent_api.app.state.checkpointer is None
    assert database.is_file()
    assert not Path(f"{database}-wal").exists()
    assert not Path(f"{database}-shm").exists()
    with sqlite3.connect(database) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert {"checkpoints", "writes"}.issubset(tables)


def test_chat_rejects_blank_message(monkeypatch, tmp_path):
    monkeypatch.setattr(
        agent_api,
        "CHECKPOINT_DB_PATH",
        tmp_path / "blank-message.sqlite3",
    )

    async def build_test_agent(checkpointer, **kwargs):
        return create_agent(model=CountingModel(), tools=[], checkpointer=checkpointer)

    monkeypatch.setattr(agent_api, "build_agent", build_test_agent)

    with TestClient(agent_api.app) as client:
        response = client.post(
            "/api/v1/assistant/chat",
            json={"session_id": "session_a", "message": "   "},
        )

    assert response.status_code == 400


def test_chat_passes_address_availability_without_exposing_address_to_agent_context(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(
        agent_api, "CHECKPOINT_DB_PATH", tmp_path / "saved-address-context.sqlite3"
    )
    observed = {}

    class CapturingAgent:
        async def ainvoke(self, input_value, config):
            observed["message"] = input_value["messages"][0]["content"]
            return {"messages": [HumanMessage(content=observed["message"]), AIMessage(content="Ready.")]}

    async def build_capturing_agent(checkpointer, **kwargs):
        if "profile" in kwargs:
            observed["profile"] = kwargs["profile"]
        return CapturingAgent()

    monkeypatch.setattr(agent_api, "build_agent", build_capturing_agent)
    with TestClient(agent_api.app) as client:
        response = client.post(
            "/api/v1/assistant/chat",
            json={"session_id": "saved_address_context", "message": "Preview my cart"},
        )

    assert response.status_code == 200
    assert observed["message"] == "Preview my cart"
    assert observed["profile"]["delivery_address_available"] is True
    assert "delivery_address" not in observed["profile"]
    assert "123 Saved Test Street" not in str(observed["profile"])


def test_agent_factory_discovers_and_wires_all_mcp_tools(monkeypatch):
    from agent_api import service

    monkeypatch.setattr(service, "ChatGoogleGenerativeAI", lambda **kwargs: CountingModel())

    async def build_with_temp_saver():
        async with AsyncSqliteSaver.from_conn_string(":memory:") as checkpointer:
            await checkpointer.setup()
            return await service.build_agent(checkpointer)

    graph = asyncio.run(build_with_temp_saver())
    node_names = set(graph.get_graph().nodes)
    assert "tools" in node_names


def test_tool_execution_error_returns_useful_safe_detail(monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(
        agent_api,
        "CHECKPOINT_DB_PATH",
        tmp_path / "tool-error.sqlite3",
    )

    class FailedToolAgent:
        async def ainvoke(self, *args, **kwargs):
            return {
                "messages": [
                    HumanMessage(content="Search restaurants"),
                    ToolMessage(
                        content="Connection refused while reaching the Commerce API",
                        tool_call_id="call-1",
                        name="search_restaurants",
                        status="error",
                    ),
                    AIMessage(content="I could not search restaurants."),
                ]
            }

    async def build_failed_tool_agent(checkpointer, **kwargs):
        return FailedToolAgent()

    monkeypatch.setattr(agent_api, "build_agent", build_failed_tool_agent)
    caplog.set_level(logging.ERROR, logger="ordexa-agent-api")
    with TestClient(agent_api.app) as client:
        response = client.post(
            "/api/v1/assistant/chat",
            json={"session_id": "tool_error", "message": "Find restaurants"},
        )
    assert response.status_code == 502
    assert "Restaurant search" in response.json()["detail"]
    assert "port 8002" in response.json()["detail"]
    assert "search_restaurants" in caplog.text
    assert "Connection refused" in caplog.text


def test_cart_removal_tool_error_is_not_misreported_as_network_failure(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(
        agent_api,
        "CHECKPOINT_DB_PATH",
        tmp_path / "cart-remove-error.sqlite3",
    )

    class FailedRemovalAgent:
        async def ainvoke(self, *args, **kwargs):
            return {
                "messages": [
                    HumanMessage(content="Remove a dish"),
                    ToolMessage(
                        content="Dish is not in the cart",
                        tool_call_id="remove-call",
                        name="remove_from_cart",
                        status="error",
                    ),
                    AIMessage(content="Removal failed."),
                ]
            }

    async def build_failed_removal_agent(checkpointer, **kwargs):
        return FailedRemovalAgent()

    monkeypatch.setattr(agent_api, "build_agent", build_failed_removal_agent)
    with TestClient(agent_api.app) as client:
        response = client.post(
            "/api/v1/assistant/chat",
            json={"session_id": "remove_error", "message": "Remove a dish"},
        )

    assert response.status_code == 502
    detail = response.json()["detail"]
    assert "cart" in detail.lower()
    assert "quantity" in detail.lower()
    assert "could not reach" not in detail.lower()


def test_streaming_chat_emits_real_text_and_sanitized_tool_events(monkeypatch, tmp_path):
    monkeypatch.setattr(
        agent_api, "CHECKPOINT_DB_PATH", tmp_path / "stream-api.sqlite3"
    )
    observed = {}

    class StreamingAgent:
        async def astream_events(self, *args, **kwargs):
            observed.update(kwargs)
            yield {"event": "on_tool_start", "run_id": "trace-a", "name": "search_restaurants", "data": {
                "input": {"city": "Pune", "private": "must-not-be-shown"},
            }}
            yield {"event": "on_tool_end", "run_id": "trace-a", "name": "search_restaurants", "data": {
                "output": {"count": 3, "restaurants": []},
            }}
            yield {"event": "on_chat_model_stream", "name": "model", "data": {
                "chunk": AIMessageChunk(content="Found three places."),
            }}

    async def build_streaming_agent(checkpointer, **kwargs):
        return StreamingAgent()

    from langchain_core.messages import AIMessageChunk
    monkeypatch.setattr(agent_api, "build_agent", build_streaming_agent)
    with TestClient(agent_api.app) as client:
        response = client.post(
            "/api/v1/assistant/chat/stream",
            json={"session_id": "stream_session", "message": "Find places"},
        )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: tool_start" in response.text
    assert '"summary": "city: Pune"' in response.text
    assert '"call_id": "trace-a"' in response.text
    assert "must-not-be-shown" not in response.text
    assert '"status": "completed"' in response.text
    assert '"text": "Found three places."' in response.text
    assert "event: done" in response.text
    assert observed["config"]["configurable"]["thread_id"] == "test-agent-user:stream_session"


def test_agent_factory_defaults_mcp_to_commerce_port_8002(monkeypatch):
    from agent_api import service

    captured = {}
    monkeypatch.delenv("ORDEXA_API_BASE_URL", raising=False)
    monkeypatch.setattr(service, "ChatGoogleGenerativeAI", lambda **kwargs: CountingModel())

    class CaptureClient:
        def __init__(self, servers):
            captured.update(servers)

        async def get_tools(self):
            raise RuntimeError("Stop after capturing MCP configuration")

    monkeypatch.setattr(service, "MultiServerMCPClient", CaptureClient)

    monkeypatch.setenv("ORDEXA_JWT_SECRET", "k7Vq2mN9xL4pR8tW3yB6cF1hJ5sD0aZq")
    monkeypatch.setenv("ORDEXA_ACCESS_TOKEN", "fallback-token-is-not-forwarded")

    async def build_and_capture():
        async with AsyncSqliteSaver.from_conn_string(":memory:") as checkpointer:
            await checkpointer.setup()
            try:
                await service.build_agent(
                    checkpointer, access_token="active-request-token"
                )
            except service.MCPConnectionError:
                pass

    asyncio.run(build_and_capture())
    assert captured["ordexa"]["env"]["ORDEXA_API_BASE_URL"] == "http://127.0.0.1:8002"
    assert captured["ordexa"]["env"]["ORDEXA_ACCESS_TOKEN"] == "active-request-token"
    assert len(captured["ordexa"]["env"]["ORDEXA_JWT_SECRET"]) >= 32


def test_agent_factory_routes_evaluation_mcp_to_isolated_commerce(monkeypatch):
    from agent_api import service

    captured = {}
    monkeypatch.setenv("ORDEXA_EVALUATION_MODE", "true")
    monkeypatch.setenv("ORDEXA_API_BASE_URL", "http://127.0.0.1:8102")
    monkeypatch.setattr(service, "ChatGoogleGenerativeAI", lambda **kwargs: CountingModel())

    class CaptureClient:
        def __init__(self, servers):
            captured.update(servers)

        async def get_tools(self):
            raise RuntimeError("Stop after capturing MCP configuration")

    monkeypatch.setattr(service, "MultiServerMCPClient", CaptureClient)

    async def build_and_capture():
        async with AsyncSqliteSaver.from_conn_string(":memory:") as checkpointer:
            await checkpointer.setup()
            try:
                await service.build_agent(checkpointer)
            except service.MCPConnectionError:
                pass

    asyncio.run(build_and_capture())
    assert captured["ordexa"]["env"]["ORDEXA_API_BASE_URL"] == "http://127.0.0.1:8102"


def test_agent_factory_passes_public_production_commerce_url_to_mcp(monkeypatch):
    from agent_api import service

    captured = {}
    monkeypatch.delenv("ORDEXA_EVALUATION_MODE", raising=False)
    monkeypatch.setenv("ORDEXA_ENVIRONMENT", "production")
    monkeypatch.setenv("ORDEXA_API_BASE_URL", "ordexa-commerce.onrender.com")
    monkeypatch.setenv("ORDEXA_JWT_SECRET", "k7Vq2mN9xL4pR8tW3yB6cF1hJ5sD0aZq")
    monkeypatch.setattr(service, "ChatGoogleGenerativeAI", lambda **kwargs: CountingModel())

    class CaptureClient:
        def __init__(self, servers):
            captured.update(servers)

        async def get_tools(self):
            raise RuntimeError("Stop after capturing MCP configuration")

    monkeypatch.setattr(service, "MultiServerMCPClient", CaptureClient)

    async def build_and_capture():
        async with AsyncSqliteSaver.from_conn_string(":memory:") as checkpointer:
            await checkpointer.setup()
            try:
                await service.build_agent(checkpointer, access_token="test-access-token")
            except service.MCPConnectionError:
                pass

    asyncio.run(build_and_capture())
    mcp_env = captured["ordexa"]["env"]
    assert mcp_env["ORDEXA_API_BASE_URL"] == "https://ordexa-commerce.onrender.com"
    assert mcp_env["ORDEXA_ENVIRONMENT"] == "production"
    assert mcp_env["ORDEXA_ACCESS_TOKEN"] == "test-access-token"


def test_production_postgres_checkpoint_lifespan_probes_without_running_setup(
    monkeypatch,
):
    from langgraph.checkpoint.postgres import aio as postgres_aio
    import psycopg_pool

    monkeypatch.setenv("ORDEXA_ENVIRONMENT", "production")
    monkeypatch.delenv("ORDEXA_EVALUATION_MODE", raising=False)
    monkeypatch.setenv(
        "ORDEXA_CHECKPOINT_DATABASE_URL",
        "postgresql://checkpoint:synthetic-password@"
        "ep-test-pooler.us-east-2.aws.neon.tech/checkpoints?sslmode=verify-full",
    )
    captured = {}

    class FakePool:
        def __init__(self, **kwargs):
            captured["pool_kwargs"] = kwargs

        async def open(self, *, wait, timeout):
            captured["opened"] = (wait, timeout)

        async def close(self):
            captured["closed"] = True

    class FakeSaver:
        def __init__(self, pool, *, serde):
            captured["pool"] = pool
            captured["serde"] = serde

        async def setup(self):
            raise AssertionError("Application startup must not run checkpoint DDL.")

        async def alist(self, config, *, limit):
            captured["probe"] = (config, limit)
            if False:
                yield None

    monkeypatch.setattr(psycopg_pool, "AsyncConnectionPool", FakePool)
    monkeypatch.setattr(postgres_aio, "AsyncPostgresSaver", FakeSaver)

    async def build_test_agent(checkpointer, **kwargs):
        return object()

    monkeypatch.setattr(agent_api, "build_agent", build_test_agent)

    with TestClient(agent_api.app):
        assert agent_api.app.state.agent is not None
        assert agent_api.app.state.checkpointer is not None

    assert captured["opened"] == (True, 10)
    assert captured["pool_kwargs"]["conninfo"].startswith("postgresql://")
    assert captured["pool_kwargs"]["max_size"] == 5
    assert captured["probe"][0]["configurable"]["thread_id"] == "__ordexa_readiness_probe__"
    assert captured["closed"] is True


def test_agent_system_prompt_requires_unavailable_eta_clarification():
    from agent_api.service import SYSTEM_PROMPT

    assert "eta_available=false" in SYSTEM_PROMPT
    assert "never infer" in SYSTEM_PROMPT


def test_agent_failure_logs_redacted_traceback_and_returns_safe_detail(
    monkeypatch, tmp_path, caplog
):
    secret = "test-gemini-key-that-must-stay-private"
    monkeypatch.setenv("GEMINI_API_KEY", secret)
    monkeypatch.setattr(
        agent_api,
        "CHECKPOINT_DB_PATH",
        tmp_path / "agent-exception.sqlite3",
    )

    class BrokenAgent:
        async def ainvoke(self, *args, **kwargs):
            raise RuntimeError(f"upstream failed with {secret}")

    async def build_broken_agent(checkpointer, **kwargs):
        return BrokenAgent()

    monkeypatch.setattr(agent_api, "build_agent", build_broken_agent)
    caplog.set_level(logging.ERROR, logger="ordexa-agent-api")
    with TestClient(agent_api.app) as client:
        response = client.post(
            "/api/v1/assistant/chat",
            json={"session_id": "redacted_exception", "message": "Find restaurants"},
        )

    assert response.status_code == 502
    assert secret not in response.text
    assert secret not in caplog.text
    assert "Traceback (most recent call last)" in caplog.text
    assert "RuntimeError" in caplog.text


def test_startup_failure_reports_unavailable_without_secret_details(monkeypatch, tmp_path):
    monkeypatch.setattr(
        agent_api,
        "CHECKPOINT_DB_PATH",
        tmp_path / "startup-error.sqlite3",
    )

    async def fail_build(checkpointer):
        raise GeminiInitializationError("Gemini model initialization failed")

    monkeypatch.setattr(agent_api, "build_agent", fail_build)
    with TestClient(agent_api.app) as client:
        health = client.get("/api/v1/assistant/health")
        chat = client.post(
            "/api/v1/assistant/chat",
            json={"session_id": "startup_error", "message": "Hello"},
        )

    assert health.status_code == 503
    assert health.json()["failure_stage"] == "gemini_initialization"
    assert chat.status_code == 503
    assert chat.json()["detail"] == "Gemini initialization failed."


def test_sqlite_startup_failure_returns_unavailable_health(monkeypatch, tmp_path):
    not_a_directory = tmp_path / "not-a-directory"
    not_a_directory.write_text("occupied", encoding="utf-8")
    monkeypatch.setattr(
        agent_api,
        "CHECKPOINT_DB_PATH",
        not_a_directory / "ordexa_checkpoints.sqlite3",
    )

    with TestClient(agent_api.app) as client:
        health = client.get("/api/v1/assistant/health")
        response = client.post(
            "/api/v1/assistant/chat",
            json={"session_id": "sqlite_error", "message": "Hello"},
        )

    assert health.status_code == 503
    assert health.json()["failure_stage"] == "sqlite_checkpoint_initialization"
    assert response.status_code == 503
    assert response.json()["detail"] == "SQLite checkpoint initialization failed."


def test_sqlite_checkpoint_persists_across_saver_and_agent_restart(tmp_path):
    database = tmp_path / "restart.sqlite3"

    async def invoke(graph, thread_id, message):
        return await graph.ainvoke(
            {"messages": [{"role": "user", "content": message}]},
            config={"configurable": {"thread_id": thread_id}},
        )

    async def verify_restart():
        async with AsyncSqliteSaver.from_conn_string(str(database)) as checkpointer:
            await checkpointer.setup()
            graph = create_agent(
                model=CountingModel(),
                tools=[],
                checkpointer=checkpointer,
            )
            first = await invoke(graph, "session_alpha", "First turn")
            assert first["messages"][-1].content == "I can see 1 user message(s)."

        async with AsyncSqliteSaver.from_conn_string(str(database)) as checkpointer:
            await checkpointer.setup()
            restarted_graph = create_agent(
                model=CountingModel(),
                tools=[],
                checkpointer=checkpointer,
            )
            resumed = await invoke(restarted_graph, "session_alpha", "Second turn")
            isolated = await invoke(restarted_graph, "session_beta", "Independent turn")
            assert resumed["messages"][-1].content == "I can see 2 user message(s)."
            assert isolated["messages"][-1].content == "I can see 1 user message(s)."

    asyncio.run(verify_restart())
    with sqlite3.connect(database) as connection:
        integrity = connection.execute("PRAGMA quick_check").fetchone()[0]
    assert integrity == "ok"


def test_agent_requires_bearer_auth_and_isolates_same_session_id(
    monkeypatch, tmp_path, test_database
):
    monkeypatch.setenv("ORDEXA_JWT_SECRET", "k7Vq2mN9xL4pR8tW3yB6cF1hJ5sD0aZq")
    monkeypatch.setattr(
        agent_api, "CHECKPOINT_DB_PATH", tmp_path / "two-user-sessions.sqlite3"
    )
    agent_api.app.dependency_overrides.pop(get_current_user, None)
    agent_api.app.dependency_overrides.pop(bearer_scheme, None)
    session_factory = test_database["session_factory"]

    def override_agent_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    agent_api.app.dependency_overrides[get_db] = override_agent_db

    from app.main import app as commerce_app

    with TestClient(commerce_app) as commerce:
        users = []
        for email in ("thread-a@example.test", "thread-b@example.test"):
            response = commerce.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Session Test User",
                    "email": email,
                    "password": "StrongPass123",
                    "delivery_address": "123 Test Street",
                    "city": "Bengaluru",
                },
            )
            assert response.status_code == 201
            users.append(response.json())

    forwarded = []

    async def build_test_agent(checkpointer, access_token=None, **kwargs):
        if access_token:
            forwarded.append(access_token)
        return create_agent(
            model=CountingModel(), tools=[], checkpointer=checkpointer,
            system_prompt="Count the user messages in this thread.",
        )

    monkeypatch.setattr(agent_api, "build_agent", build_test_agent)
    with TestClient(agent_api.app) as client:
        missing = client.post(
            "/api/v1/assistant/chat", json={"session_id": "same", "message": "Hi"}
        )
        invalid = client.post(
            "/api/v1/assistant/chat",
            headers={"Authorization": "Bearer malformed"},
            json={"session_id": "same", "message": "Hi"},
        )
        replies = []
        for user in users:
            replies.append(client.post(
                "/api/v1/assistant/chat",
                headers={"Authorization": f"Bearer {user['access_token']}"},
                json={"session_id": "same", "message": "Hello"},
            ))
        first_again = client.post(
            "/api/v1/assistant/chat",
            headers={"Authorization": f"Bearer {users[0]['access_token']}"},
            json={"session_id": "same", "message": "Again"},
        )
    assert missing.status_code == invalid.status_code == 401
    assert [response.status_code for response in replies] == [200, 200]
    assert [response.json()["reply"] for response in replies] == [
        "I can see 1 user message(s).", "I can see 1 user message(s)."
    ]
    assert first_again.json()["reply"] == "I can see 2 user message(s)."
    assert forwarded == [
        user["access_token"] for user in users
    ] + [users[0]["access_token"]]
    agent_api.app.dependency_overrides.pop(get_db, None)
