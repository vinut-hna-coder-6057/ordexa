
import asyncio

from langchain_mcp_adapters.client import MultiServerMCPClient


MCP_PYTHON = (
    r"C:\Users\vinut\ordexa\backend"
    r"\.venv-mcp\Scripts\python.exe"
)

MCP_SERVER = (
    r"C:\Users\vinut\ordexa\backend"
    r"\mcp_server\server.py"
)


async def main():
    client = MultiServerMCPClient(
        {
            "ordexa": {
                "transport": "stdio",
                "command": MCP_PYTHON,
                "args": ["-u", MCP_SERVER],
            }
        }
    )

    print("Connecting to Ordexa MCP server...")

    tools = await client.get_tools()

    print(f"\nSuccessfully discovered {len(tools)} tools:\n")

    for tool in tools:
        print(f"- {tool.name}")
        print(f"  Description: {tool.description[:150]}\n")

    expected_tools = {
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

    discovered_tools = {tool.name for tool in tools}

    if discovered_tools == expected_tools:
        print("SUCCESS: All 8 Ordexa MCP tools are connected.")
    else:
        print("ERROR: Tool list does not match.")
        print("Missing:", expected_tools - discovered_tools)
        print("Unexpected:", discovered_tools - expected_tools)


if __name__ == "__main__":
    asyncio.run(main())
