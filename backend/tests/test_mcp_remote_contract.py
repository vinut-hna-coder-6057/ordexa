import asyncio
from contextlib import AsyncExitStack
from datetime import datetime, timedelta, timezone
import json
import os
import secrets
import socket
import subprocess
import time
from pathlib import Path

import httpx
import jwt
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
import uvicorn

from app.security import AUDIENCE, ISSUER, create_access_token
from agent_api.service import MCP_PYTHON, MCP_SERVER
from app.database import get_db


BACKEND_DIR = Path(__file__).resolve().parents[1]
REQUIRED_TOOLS = {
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


def _free_local_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def _signed_test_token(secret, *, issuer=ISSUER, audience=AUDIENCE, expires_in=60):
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": "remote-contract-test-user",
            "iat": now - timedelta(seconds=2),
            "exp": now + timedelta(minutes=expires_in),
            "jti": secrets.token_hex(16),
            "iss": issuer,
            "aud": audience,
        },
        secret,
        algorithm="HS256",
    )


def _start_remote_mcp(secret, api_url="http://127.0.0.1:1"):
    port = _free_local_port()
    child_env = os.environ.copy()
    child_env.update({
        "ORDEXA_API_BASE_URL": api_url,
        "ORDEXA_ENVIRONMENT": "test",
        "ORDEXA_JWT_SECRET": secret,
        "ORDEXA_MCP_TRANSPORT": "streamable-http",
        "ORDEXA_MCP_HOST": "127.0.0.1",
        "ORDEXA_MCP_PORT": str(port),
        "ORDEXA_MCP_ALLOWED_HOSTS": f"mcp.example.test,127.0.0.1:{port}",
    })
    process = subprocess.Popen(
        [MCP_PYTHON, MCP_SERVER],
        cwd=BACKEND_DIR,
        env=child_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return process, port, f"http://127.0.0.1:{port}/mcp"


async def _wait_for_mcp(process, endpoint):
    async with httpx.AsyncClient(timeout=1, headers={"Host": "mcp.example.test"}) as raw:
        for _ in range(60):
            if process.poll() is not None:
                raise AssertionError("Remote MCP server exited during startup")
            try:
                response = await raw.post(endpoint, json={})
                if response.status_code == 401:
                    return
            except httpx.RequestError:
                pass
            await asyncio.sleep(0.1)
    raise AssertionError("Remote MCP endpoint did not become ready with bearer enforcement")


async def _assert_rejected(endpoint, token=None):
    headers = {"Host": "mcp.example.test"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    async with httpx.AsyncClient(timeout=3, headers=headers) as client:
        response = await client.post(endpoint, json={})
    assert response.status_code == 401


def _stop_process(process):
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def test_remote_streamable_http_contract_and_bearer_auth(monkeypatch):
    assert Path(MCP_PYTHON).is_file(), "The MCP virtualenv is required for remote contract tests"
    secret = secrets.token_urlsafe(48)
    monkeypatch.setenv("ORDEXA_JWT_SECRET", secret)
    token = create_access_token("remote-contract-test-user")
    process, _, endpoint = _start_remote_mcp(secret)

    async def verify():
        await _wait_for_mcp(process, endpoint)
        await _assert_rejected(endpoint)
        for invalid_token in (
            "not-a-jwt",
            _signed_test_token(secret, expires_in=-1),
            _signed_test_token(secret, issuer="another-issuer"),
            _signed_test_token(secret, audience="another-audience"),
            _signed_test_token(secrets.token_urlsafe(48)),
        ):
            await _assert_rejected(endpoint, invalid_token)

        async with streamablehttp_client(
            endpoint,
            headers={
                "Authorization": f"Bearer {token}",
                "Host": "mcp.example.test",
            },
            timeout=5,
            sse_read_timeout=10,
        ) as (read_stream, write_stream, _get_session_id):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                tools = (await session.list_tools()).tools
                by_name = {tool.name: tool for tool in tools}
                required = {
                    "search_restaurants": {},
                    "get_menu": {"restaurant_id": "string"},
                    "add_to_cart": {"dish_id": "string"},
                    "view_cart": {},
                    "remove_from_cart": {"dish_id": "string"},
                    "preview_order": {},
                    "place_order": {"confirmation_id": "string"},
                    "track_order": {"order_id": "string"},
                    "preview_cancellation": {"order_id": "string"},
                    "confirm_cancellation": {"order_id": "string", "confirmation_id": "string"},
                }
                assert set(by_name) == REQUIRED_TOOLS
                assert set(required) == REQUIRED_TOOLS
                for name, required_properties in required.items():
                    schema = by_name[name].inputSchema
                    properties = schema["properties"]
                    for property_name, property_type in required_properties.items():
                        assert properties[property_name]["type"] == property_type
                        assert property_name in schema.get("required", [])
                preview_schema = by_name["preview_order"].inputSchema
                assert preview_schema["properties"]["delivery_address"]["type"] == "string"
                assert preview_schema["properties"]["delivery_address"]["default"] == ""
                assert "delivery_address" not in preview_schema.get("required", [])
                assert "remove_from_cart" in by_name

    try:
        asyncio.run(verify())
    finally:
        _stop_process(process)


def test_remote_streamable_http_keeps_carts_and_orders_user_scoped(
    test_database, monkeypatch
):
    assert Path(MCP_PYTHON).is_file(), "The MCP virtualenv is required for remote contract tests"
    secret = secrets.token_urlsafe(48)
    monkeypatch.setenv("ORDEXA_JWT_SECRET", secret)
    port = _free_local_port()
    api_url = f"http://127.0.0.1:{port}"
    factory = test_database["session_factory"]

    def override_test_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    from app.main import app as commerce_app

    commerce_app.dependency_overrides[get_db] = override_test_db
    commerce_server = uvicorn.Server(uvicorn.Config(
        commerce_app, host="127.0.0.1", port=port, log_level="error"
    ))
    mcp_process = None

    async def verify():
        nonlocal mcp_process
        commerce_task = asyncio.create_task(commerce_server.serve())
        try:
            for _ in range(100):
                if commerce_server.started:
                    break
                if commerce_task.done():
                    raise AssertionError("Local Commerce API exited during startup")
                await asyncio.sleep(0.05)
            assert commerce_server.started, "Local Commerce API did not start"

            async with httpx.AsyncClient(base_url=api_url, timeout=5) as commerce:
                users = []
                for suffix in ("one", "two"):
                    response = await commerce.post("/api/v1/auth/register", json={
                        "full_name": f"Remote MCP {suffix}",
                        "email": f"remote-mcp-{suffix}@example.test",
                        "password": "StrongPass123",
                        "delivery_address": "123 Test Street, Bengaluru",
                        "city": "Bengaluru",
                    })
                    assert response.status_code == 201, response.text
                    users.append(response.json()["access_token"])

            mcp_process, _, endpoint = _start_remote_mcp(secret, api_url)
            await _wait_for_mcp(mcp_process, endpoint)
            async with AsyncExitStack() as stack:
                sessions = []
                for user_token in users:
                    read_stream, write_stream, _ = await stack.enter_async_context(
                        streamablehttp_client(
                            endpoint,
                            headers={
                                "Authorization": f"Bearer {user_token}",
                                "Host": "mcp.example.test",
                            },
                            timeout=5,
                            sse_read_timeout=10,
                        )
                    )
                    session = await stack.enter_async_context(
                        ClientSession(read_stream, write_stream)
                    )
                    await session.initialize()
                    sessions.append(session)

                async def call(session, name, arguments=None):
                    result = await session.call_tool(name, arguments or {})
                    assert not result.isError, result
                    if getattr(result, "structuredContent", None) is not None:
                        return result.structuredContent
                    return json.loads(result.content[0].text)

                add_results = await asyncio.gather(
                    call(sessions[0], "add_to_cart", {"dish_id": "D0001", "quantity": 1}),
                    call(sessions[1], "add_to_cart", {"dish_id": "D0001", "quantity": 2}),
                )
                assert [result["item_count"] for result in add_results] == [1, 2]
                carts = await asyncio.gather(
                    call(sessions[0], "view_cart"),
                    call(sessions[1], "view_cart"),
                )
                assert [cart["item_count"] for cart in carts] == [1, 2]
                assert all(cart["items"][0]["dish_id"] == "D0001" for cart in carts)
                assert [cart["items"][0]["quantity"] for cart in carts] == [1, 2]

                async with httpx.AsyncClient(base_url=api_url, timeout=5) as commerce:
                    auth_a = {"Authorization": f"Bearer {users[0]}"}
                    preview = await commerce.post(
                        "/api/v1/orders/preview",
                        headers=auth_a,
                        json={"delivery_address": "123 Test Street, Bengaluru"},
                    )
                    assert preview.status_code == 200, preview.text
                    confirmation_id = preview.json()["confirmation_id"]
                    approval = await commerce.post(
                        "/api/v1/orders/approval",
                        headers=auth_a,
                        json={"confirmation_id": confirmation_id},
                    )
                    assert approval.status_code == 200, approval.text
                    placed = await commerce.post(
                        "/api/v1/orders",
                        headers=auth_a,
                        json={"confirmation_id": confirmation_id},
                    )
                    assert placed.status_code == 201, placed.text
                    order_id = placed.json()["order_id"]

                own_order = await call(sessions[0], "track_order", {"order_id": order_id})
                assert own_order["order_id"] == order_id
                other_user_result = await sessions[1].call_tool(
                    "track_order", {"order_id": order_id}
                )
                assert other_user_result.isError
        finally:
            if mcp_process is not None:
                _stop_process(mcp_process)
            commerce_server.should_exit = True
            await commerce_task
            commerce_app.dependency_overrides.pop(get_db, None)

    asyncio.run(verify())
