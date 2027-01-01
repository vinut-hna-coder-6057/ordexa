import asyncio
import json
import os
import socket
import subprocess
from pathlib import Path

import uvicorn
import httpx
from httpx import AsyncClient
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from agent_api.service import MCP_PYTHON, MCP_SERVER
from app.database import get_db


BACKEND_DIR = Path(__file__).resolve().parents[1]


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
            "remove_from_cart",
            "preview_order",
            "place_order",
            "track_order",
            "preview_cancellation",
            "confirm_cancellation",
        ]
        completed = {message.name for message in messages if isinstance(message, ToolMessage)}
        next_tool = next((name for name in order if name not in completed), None)

        if next_tool is None:
            response = AIMessage(content="Local integration completed.")
        else:
            args = {
                "search_restaurants": {"city": "Bengaluru", "min_rating": 4, "open_only": True},
                "get_menu": {"restaurant_id": "R001"},
                "add_to_cart": {"dish_id": "D0001", "quantity": 2},
                "view_cart": {},
                "remove_from_cart": {"dish_id": "D0001", "quantity": 1},
                "preview_order": {"delivery_address": "123 Local Test Street, Bengaluru"},
            }.get(next_tool)

            if next_tool == "place_order":
                preview = next(message for message in messages if isinstance(message, ToolMessage) and message.name == "preview_order")
                args = {"confirmation_id": _payload(preview.content)["confirmation_id"]}
            elif next_tool in {"track_order", "preview_cancellation"}:
                placed = next(message for message in messages if isinstance(message, ToolMessage) and message.name == "place_order")
                args = {"order_id": _payload(placed.content)["order_id"]}
            elif next_tool == "confirm_cancellation":
                preview = next(message for message in messages if isinstance(message, ToolMessage) and message.name == "preview_cancellation")
                placed = next(message for message in messages if isinstance(message, ToolMessage) and message.name == "place_order")
                args = {
                    "order_id": _payload(placed.content)["order_id"],
                    "confirmation_id": _payload(preview.content)["confirmation_id"],
                }

            response = AIMessage(
                content="",
                tool_calls=[{"name": next_tool, "args": args, "id": f"call-{len(completed)}"}],
            )

        return ChatResult(generations=[ChatGeneration(message=response)])


def test_all_mcp_tools_execute_against_local_commerce_api(test_database, monkeypatch):
    assert Path(MCP_PYTHON).is_file(), "Create the MCP virtualenv first"

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    api_url = f"http://127.0.0.1:{port}"
    monkeypatch.setenv("ORDEXA_API_BASE_URL", api_url)
    monkeypatch.setenv("ORDEXA_JWT_SECRET", "k7Vq2mN9xL4pR8tW3yB6cF1hJ5sD0aZq")

    factory = test_database["session_factory"]

    def override_test_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    from app.main import app as commerce_app
    from app.routers import restaurants as restaurants_router

    original_search = restaurants_router.search_restaurants
    search_calls = []

    def record_search(db, **kwargs):
        search_calls.append(kwargs)
        return original_search(db, **kwargs)

    monkeypatch.setattr(restaurants_router, "search_restaurants", record_search)
    commerce_app.dependency_overrides[get_db] = override_test_db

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
                token_response = await http.post(
                    f"{api_url}/api/eval/token",
                    json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
                )
                assert token_response.status_code == 200, token_response.text
                access_token = token_response.json()["token"]

            client = MultiServerMCPClient(
                {
                    "ordexa": {
                        "transport": "stdio",
                        "command": str(MCP_PYTHON),
                        "args": ["-u", str(MCP_SERVER)],
                        "env": {
                            "ORDEXA_API_BASE_URL": api_url,
                            "ORDEXA_ACCESS_TOKEN": access_token,
                            "ORDEXA_JWT_SECRET": "k7Vq2mN9xL4pR8tW3yB6cF1hJ5sD0aZq",
                        },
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
                "preview_cancellation",
                "confirm_cancellation",
            }
            assert set(tools) == expected

            search_calls.clear()
            filtered_page = _payload(await tools["search_restaurants"].ainvoke({
                "city": "Bengaluru",
                "cuisine": "Desserts",
                "min_rating": 3,
                "open_only": True,
                "max_price_band": 3,
                "limit": 2,
                "offset": 1,
            }))
            assert len(search_calls) == 1
            assert search_calls[0] == {
                "city": "Bengaluru",
                "cuisine": "Desserts",
                "is_open": True,
                "min_rating": 3.0,
                "max_price_band": 3,
                "limit": 2,
                "offset": 1,
            }
            assert filtered_page["limit"] == 2
            assert filtered_page["offset"] == 1
            assert filtered_page["count"] == len(filtered_page["restaurants"])

            late_page_search = _payload(
                await tools["search_restaurants"].ainvoke(
                    {"city": "Delhi", "cuisine": "Street Food", "limit": 10}
                )
            )
            assert any(row["id"] == "R021" for row in late_page_search["restaurants"])

            found = _payload(await tools["search_restaurants"].ainvoke(
                {"city": "Bengaluru", "min_rating": 4, "open_only": True}
            ))
            assert found["count"] > 0
            menu = _payload(await tools["get_menu"].ainvoke({"restaurant_id": "R001"}))
            assert menu["total"] == 25
            blocked = _payload(await tools["add_to_cart"].ainvoke({"dish_id": "D0010", "quantity": 1}))
            assert blocked["status"] == "error"
            assert blocked["code"] == "allergen_restriction"
            assert "conflicts with an allergy" in blocked["error"]
            added = _payload(await tools["add_to_cart"].ainvoke({"dish_id": "D0001", "quantity": 2}))
            assert added["item_count"] == 2
            assert added["items"] == [
                item for item in added["items"]
                if item["dish_id"] == "D0001" and item["quantity"] == 2
            ]
            assert added["total"] == added["items"][0]["subtotal"]
            cart = _payload(await tools["view_cart"].ainvoke({}))
            assert cart["item_count"] == 2
            assert cart["items"] == added["items"]
            assert cart["total"] == added["total"]
            removed = _payload(await tools["remove_from_cart"].ainvoke({"dish_id": "D0001", "quantity": 1}))
            assert removed["item_count"] == 1

            saved_address_preview = _payload(await tools["preview_order"].ainvoke({}))
            short_address = _payload(await tools["preview_order"].ainvoke(
                {"delivery_address": "12"}
            ))
            city_only = _payload(await tools["preview_order"].ainvoke(
                {"delivery_address": "Hyderabad"}
            ))
            repeated_city_only = _payload(await tools["preview_order"].ainvoke(
                {"delivery_address": "Hyderabad"}
            ))
            assert saved_address_preview["confirmation_id"]
            assert saved_address_preview["total"] > 0
            assert short_address["status"] == "needs_clarification"
            assert city_only["status"] == "needs_clarification"
            assert city_only["code"] == "delivery_address_incomplete"
            assert repeated_city_only == city_only
            after_clarification = _payload(await tools["view_cart"].ainvoke({}))
            assert after_clarification == removed

            preview_payload = _payload(await tools["preview_order"].ainvoke(
                {"delivery_address": "123 Local Test Street, Bengaluru"}
            ))
            assert preview_payload["eta_available"] is False
            assert preview_payload["eta_minutes"] is None
            assert preview_payload["requires_budget_ack"] is False
            invalid_coordinates = _payload(await tools["preview_order"].ainvoke(
                {
                    "delivery_address": "123 Local Test Street, Bengaluru",
                    "delivery_latitude": 91,
                    "delivery_longitude": 77,
                }
            ))
            assert invalid_coordinates["eta_available"] is False
            assert invalid_coordinates["eta_minutes"] is None
            assert "coordinates were invalid or incomplete" in invalid_coordinates["eta_unavailable_reason"]
            assert _payload(await tools["view_cart"].ainvoke({})) == removed

            unapproved = _payload(await tools["place_order"].ainvoke(
                {"confirmation_id": preview_payload["confirmation_id"]}
            ))
            assert unapproved["status"] == "error"
            assert "not been explicitly approved" in unapproved["error"]

            # Approval is an authenticated checkout action outside the agent's
            # tool set. MCP can place only after that independently recorded act.
            async with AsyncClient() as http:
                explicit = await http.post(
                    f"{api_url}/api/v1/orders/approval",
                    headers={"Authorization": f"Bearer {access_token}"},
                    json={"confirmation_id": preview_payload["confirmation_id"]},
                )
            assert explicit.status_code == 200, explicit.text
            placed = _payload(await tools["place_order"].ainvoke(
                {"confirmation_id": preview_payload["confirmation_id"]}
            ))
            tracked = _payload(await tools["track_order"].ainvoke({"order_id": placed["order_id"]}))
            assert tracked["status"] == "placed"
            cancellation_preview = _payload(await tools["preview_cancellation"].ainvoke(
                {"order_id": placed["order_id"]}
            ))
            cancelled = _payload(await tools["confirm_cancellation"].ainvoke({
                "order_id": placed["order_id"],
                "confirmation_id": cancellation_preview["confirmation_id"],
            }))
            assert cancelled["status"] == "cancelled"

        finally:
            server.should_exit = True
            await server_task
            commerce_app.dependency_overrides.pop(get_db, None)

    asyncio.run(exercise_tools())


def test_mcp_request_token_overrides_fallback_and_invalid_token_is_rejected():
    code = (
        "from app.security import create_access_token; "
        "from mcp_server import server; import os,jwt; "
        "active=create_access_token('active-user'); "
        "fallback=create_access_token('fallback-user'); "
        "os.environ['ORDEXA_ACCESS_TOKEN']=fallback; "
        "marker=server._request_access_token.set(active); "
        "assert server._commerce_headers()['Authorization']=='Bearer '+active; "
        "server._request_access_token.reset(marker); "
        "assert server._commerce_headers()['Authorization']=='Bearer '+fallback; "
        "os.environ['ORDEXA_ACCESS_TOKEN']='malformed'; "
        "marker=server._request_access_token.set(None); failed=False; "
        "exec('try:\\n server._commerce_headers()\\nexcept jwt.InvalidTokenError:\\n failed=True'); "
        "server._request_access_token.reset(marker); assert failed"
    )
    result = subprocess.run(
        [str(MCP_PYTHON), "-B", "-c", code],
        cwd=str(BACKEND_DIR),
        env={
            **os.environ,
            "PYTHONDONTWRITEBYTECODE": "1",
            "ORDEXA_JWT_SECRET": "k7Vq2mN9xL4pR8tW3yB6cF1hJ5sD0aZq",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
