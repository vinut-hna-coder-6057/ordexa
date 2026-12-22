import asyncio
import sqlite3
from pathlib import Path

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from fastapi.testclient import TestClient
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from agent_api import main as agent_api
from agent_api.service import GeminiInitializationError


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

    async def build_test_agent(checkpointer):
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

    async def build_test_agent(checkpointer):
        return create_agent(model=CountingModel(), tools=[], checkpointer=checkpointer)

    monkeypatch.setattr(agent_api, "build_agent", build_test_agent)

    with TestClient(agent_api.app) as client:
        response = client.post(
            "/api/v1/assistant/chat",
            json={"session_id": "session_a", "message": "   "},
        )

    assert response.status_code == 400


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


def test_tool_execution_error_is_not_reported_as_success(monkeypatch, tmp_path):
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
                        content="Tool failed",
                        tool_call_id="call-1",
                        name="search_restaurants",
                        status="error",
                    ),
                    AIMessage(content="I could not search restaurants."),
                ]
            }

    async def build_failed_tool_agent(checkpointer):
        return FailedToolAgent()

    monkeypatch.setattr(agent_api, "build_agent", build_failed_tool_agent)
    with TestClient(agent_api.app) as client:
        response = client.post(
            "/api/v1/assistant/chat",
            json={"session_id": "tool_error", "message": "Find restaurants"},
        )
    assert response.status_code == 502
    assert response.json()["detail"] == "Commerce API tool execution failed."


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
