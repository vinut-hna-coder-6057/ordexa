import asyncio
import os
import secrets
import socket
import subprocess
import time
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from app.security import create_access_token


BACKEND_DIR = Path(__file__).resolve().parents[1]
MCP_PYTHON = BACKEND_DIR / ".venv-mcp" / "Scripts" / "python.exe"
MCP_SERVER = BACKEND_DIR / "mcp_server" / "server.py"


def _free_local_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def test_remote_streamable_http_contract_and_bearer_auth(monkeypatch):
    assert MCP_PYTHON.is_file(), "The MCP virtualenv is required for remote contract tests"
    secret = secrets.token_urlsafe(48)
    monkeypatch.setenv("ORDEXA_JWT_SECRET", secret)
    token = create_access_token("remote-contract-test-user")
    port = _free_local_port()
    child_env = os.environ.copy()
    child_env.update({
        "ORDEXA_JWT_SECRET": secret,
        "ORDEXA_MCP_TRANSPORT": "streamable-http",
        "ORDEXA_MCP_HOST": "127.0.0.1",
        "ORDEXA_MCP_PORT": str(port),
        "ORDEXA_MCP_ALLOWED_HOSTS": f"mcp.example.test,127.0.0.1:{port}",
    })
    process = subprocess.Popen(
        [str(MCP_PYTHON), str(MCP_SERVER)],
        cwd=BACKEND_DIR,
        env=child_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    endpoint = f"http://127.0.0.1:{port}/mcp"

    async def verify():
        async with httpx.AsyncClient(timeout=1, headers={"Host": "mcp.example.test"}) as raw:
            ready = False
            for _ in range(60):
                if process.poll() is not None:
                    raise AssertionError("Remote MCP server exited during startup")
                try:
                    unauthenticated = await raw.post(endpoint, json={})
                    if unauthenticated.status_code == 401:
                        ready = True
                        break
                except httpx.RequestError:
                    pass
                await asyncio.sleep(0.1)
            assert ready, "Remote MCP endpoint did not become ready with bearer enforcement"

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
                    "preview_order": {},
                    "place_order": {"confirmation_id": "string"},
                    "track_order": {"order_id": "string"},
                    "cancel_order": {"order_id": "string"},
                }
                assert set(required) <= set(by_name)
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
                assert "remove_from_cart" in by_name  # existing optional tool remains available

    try:
        asyncio.run(verify())
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
