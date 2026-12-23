import asyncio
import json
import socket
from pathlib import Path

import uvicorn
from httpx import AsyncClient
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver


BACKEND_DIR = Path(__file__).resolve().parents[1]
MCP_PYTHON = BACKEND_DIR / ".venv-mcp" / "Scripts" / "python.exe"
MCP_SERVER = BACKEND_DIR / "mcp_server" / "server.py"


def _payload(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        return json.loads(value)
    if isinstance(value, list):
        for block in value:
            text = block.get("text") if isinstance(block, dict) else None
            if text:
                try:
                    return json.loads(text)
                except json.JSONDecodeError:
                    continue
    if hasattr(value, "content"):
        for block in value.content:
            text = getattr(block, "text", None)
            if text:
                return json.loads(text)
    raise AssertionError(f"Unexpected MCP tool result: {value!r}")


class GuidedToolModel(BaseChatModel):
    """Deterministic model that routes a safe local order flow through tools."""

    @property
    def _llm_type(self):
        return "test-guided-tool-model"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        order = [
            "search_restaurants",
            "get_menu",
            "add_to_cart",
            "view_cart",
            "preview_order",
            "place_order",
            "track_order",
            "cancel_order",
        ]
        completed = {message.name for message in messages if isinstance(message, ToolMessage)}
        next_tool = next((name for name in order if name not in completed), None)

        if next_tool is None:
            response = AIMessage(content="Local integration completed.")
        else:
            args = {
                "search_restaurants": {"city": "Bengaluru", "min_rating": 4, "open_only": True},
                "get_menu": {"restaurant_id": "R001"},
                "add_to_cart": {"dish_id": "D0001", "quantity": 1},
                "view_cart": {},
                "preview_order": {"delivery_address": "123 Local Test Street, Bengaluru"},
            }.get(next_tool)

            if next_tool == "place_order":
                preview = next(message for message in messages if isinstance(message, ToolMessage) and message.name == "preview_order")
                args = {"confirmation_id": _payload(preview.content)["confirmation_id"]}
            elif next_tool in {"track_order", "cancel_order"}:
                placed = next(message for message in messages if isinstance(message, ToolMessage) and message.name == "place_order")
                args = {"order_id": _payload(placed.content)["order_id"]}

            response = AIMessage(
                content="",
                tool_calls=[{"name": next_tool, "args": args, "id": f"call-{len(completed)}"}],
            )

        return ChatResult(generations=[ChatGeneration(message=response)])


def test_all_mcp_tools_execute_against_local_commerce_api(monkeypatch):
    assert MCP_PYTHON.is_file(), "Create backend/.venv-mcp first"

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    api_url = f"http://127.0.0.1:{port}"
    monkeypatch.setenv("ORDEXA_API_BASE_URL", api_url)

    async def exercise_tools():
        server = uvicorn.Server(
            uvicorn.Config(
                "app.main:app",
                host="127.0.0.1",
                port=port,
                log_level="error",
            )
        )
        server_task = asyncio.create_task(server.serve())

        try:
            async with AsyncClient() as http:
                for _ in range(100):
                    if server.started:
                        break
                    await asyncio.sleep(0.05)
                assert server.started, "Local Commerce API did not start"
                assert (await http.get(f"{api_url}/api/v1/health")).status_code == 200

            client = MultiServerMCPClient(
                {
                    "ordexa": {
                        "transport": "stdio",
                        "command": str(MCP_PYTHON),
                        "args": ["-u", str(MCP_SERVER)],
                        "env": {"ORDEXA_API_BASE_URL": api_url},
                    }
                }
            )
            tools = {tool.name: tool for tool in await client.get_tools()}
            expected = {
                "search_restaurants",
                "get_menu",
                "add_to_cart",
                "view_cart",
                "remove_from_cart",
                "preview_order",
                "place_order",
                "track_order",
                "cancel_order",
            }
            assert set(tools) == expected

            late_page_search = _payload(
                await tools["search_restaurants"].ainvoke(
                    {"city": "Delhi", "cuisine": "Street Food", "limit": 10}
                )
            )
            assert any(row["id"] == "R021" for row in late_page_search["restaurants"])

            async with AsyncSqliteSaver.from_conn_string(":memory:") as checkpointer:
                await checkpointer.setup()
                agent = create_agent(
                    model=GuidedToolModel(),
                    tools=list(tools.values()),
                    system_prompt="Follow the test model's tool calls exactly.",
                    checkpointer=checkpointer,
                )
                result = await agent.ainvoke(
                    {"messages": [{"role": "user", "content": "Run the local test workflow."}]},
                    config={"configurable": {"thread_id": "local-mcp-test"}},
                )
                used_tools = [message.name for message in result["messages"] if isinstance(message, ToolMessage)]
                assert used_tools == [
                    "search_restaurants",
                    "get_menu",
                    "add_to_cart",
                    "view_cart",
                    "remove_from_cart",
                    "preview_order",
                    "place_order",
                    "track_order",
                    "cancel_order",
                ]
                assert result["messages"][-1].content == "Local integration completed."

        finally:
            server.should_exit = True
            await server_task

    asyncio.run(exercise_tools())
