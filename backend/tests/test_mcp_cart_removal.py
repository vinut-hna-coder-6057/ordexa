import asyncio
import json
import socket
import threading
import time

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from agent_api import main as agent_api
from app.services import cart_service


BACKEND_DIR = agent_api.BACKEND_DIR
MCP_PYTHON = BACKEND_DIR / ".venv-mcp" / "Scripts" / "python.exe"
MCP_SERVER = BACKEND_DIR / "mcp_server" / "server.py"


@pytest.fixture
def commerce_api():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    server = uvicorn.Server(
        uvicorn.Config(
            "app.main:app",
            host="127.0.0.1",
            port=port,
            log_level="error",
        )
    )
    thread = threading.Thread(target=lambda: asyncio.run(server.serve()), daemon=True)
    thread.start()
    for _ in range(200):
        if server.started:
            break
        time.sleep(0.025)
    assert server.started, "Isolated Commerce API did not start"

    cart_service.clear_cart()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        cart_service.clear_cart()
        server.should_exit = True
        thread.join(timeout=5)


def _mcp_client(api_url):
    return MultiServerMCPClient(
        {
            "ordexa": {
                "transport": "stdio",
                "command": str(MCP_PYTHON),
                "args": ["-u", str(MCP_SERVER)],
                "env": {"ORDEXA_API_BASE_URL": api_url},
            }
        }
    )


def _json_result(result):
    if isinstance(result, dict):
        return result
    for block in result:
        if isinstance(block, dict) and block.get("text"):
            return json.loads(block["text"])
    raise AssertionError(f"MCP returned no JSON content: {result!r}")


async def _add(client, dish_id, quantity):
    response = await client.post(
        "/api/v1/cart/items",
        json={"dish_id": dish_id, "quantity": quantity},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_mcp_remove_tool_discovery_quantity_all_missing_and_totals(commerce_api):
    async def exercise():
        async with httpx.AsyncClient(base_url=commerce_api) as http:
            initial = await _add(http, "D0001", 3)
            initial = await _add(http, "D0002", 2)
            tools = {
                tool.name: tool
                for tool in await _mcp_client(commerce_api).get_tools()
            }
            assert "remove_from_cart" in tools

            removed_one = _json_result(
                await tools["remove_from_cart"].ainvoke(
                    {"dish_id": "D0001", "quantity": 1}
                )
            )
            remaining_one = next(
                item for item in removed_one["items"] if item["dish_id"] == "D0001"
            )
            other_item = next(
                item for item in removed_one["items"] if item["dish_id"] == "D0002"
            )
            assert remaining_one["quantity"] == 2
            assert other_item["quantity"] == 2
            expected_total = (
                2 * remaining_one["unit_price"] + 2 * other_item["unit_price"]
            )
            assert removed_one["item_count"] == 4
            assert removed_one["total"] == pytest.approx(expected_total)
            assert removed_one["total"] < initial["total"]

            missing = _json_result(
                await tools["remove_from_cart"].ainvoke(
                    {"dish_id": "MISSING_DISH", "quantity": 1}
                )
            )
            assert missing == {"status": "error", "error": "Dish is not in the cart"}

            too_many = _json_result(
                await tools["remove_from_cart"].ainvoke(
                    {"dish_id": "D0001", "quantity": 3}
                )
            )
            assert "only 2 in the cart" in too_many["error"]

            removed_remaining = _json_result(
                await tools["remove_from_cart"].ainvoke(
                    {"dish_id": "D0001", "quantity": 2}
                )
            )
            assert [item["dish_id"] for item in removed_remaining["items"]] == ["D0002"]
            assert removed_remaining["item_count"] == 2

            await _add(http, "D0001", 2)

            removed_all = _json_result(
                await tools["remove_from_cart"].ainvoke(
                    {"dish_id": "D0001", "remove_all": True}
                )
            )
            assert [item["dish_id"] for item in removed_all["items"]] == ["D0002"]
            assert removed_all["item_count"] == 2
            assert removed_all["total"] == pytest.approx(
                2 * other_item["unit_price"]
            )

    asyncio.run(exercise())


class RemoveOneModel(BaseChatModel):
    @property
    def _llm_type(self):
        return "test-remove-one-model"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        tool_result = next(
            (message for message in messages if isinstance(message, ToolMessage)),
            None,
        )
        if tool_result is None:
            answer = AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "remove_from_cart",
                        "args": {"dish_id": "D0001", "quantity": 1},
                        "id": "remove-one-call",
                    }
                ],
            )
        else:
            answer = AIMessage(content=json.dumps(_json_result(tool_result.content)))
        return ChatResult(generations=[ChatGeneration(message=answer)])


def test_agent_api_runs_cart_removal_through_langgraph_and_mcp(
    commerce_api, monkeypatch, tmp_path
):
    monkeypatch.setattr(
        agent_api,
        "CHECKPOINT_DB_PATH",
        tmp_path / "cart-removal-checkpoint.sqlite3",
    )

    async def build_test_agent(checkpointer):
        tools = await _mcp_client(commerce_api).get_tools()
        assert any(tool.name == "remove_from_cart" for tool in tools)
        return create_agent(
            model=RemoveOneModel(),
            tools=tools,
            system_prompt="Use the requested cart tool and report its returned cart.",
            checkpointer=checkpointer,
        )

    monkeypatch.setattr(agent_api, "build_agent", build_test_agent)
    with httpx.Client(base_url=commerce_api) as commerce:
        seeded = commerce.post(
            "/api/v1/cart/items",
            json={"dish_id": "D0001", "quantity": 2},
        )
        assert seeded.status_code == 200

    with TestClient(agent_api.app) as agent:
        response = agent.post(
            "/api/v1/assistant/chat",
            json={
                "session_id": "cart-removal-test",
                "message": "Remove one Mysore Masala Dosa from my cart.",
            },
        )

    assert response.status_code == 200, response.text
    assert json.loads(response.json()["reply"])["item_count"] == 1
    with httpx.Client(base_url=commerce_api) as commerce:
        updated = commerce.get("/api/v1/cart").json()
    assert updated["item_count"] == 1
    assert updated["items"][0]["dish_id"] == "D0001"
    assert updated["items"][0]["quantity"] == 1
