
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

    tools = await client.get_tools()

    search_tool = next(
        tool for tool in tools
        if tool.name == "search_restaurants"
    )

    print("Executing search_restaurants...")

    result = await search_tool.ainvoke({
        "city": "Bengaluru",
        "cuisine": "",
        "min_rating": 0,
        "open_only": False,
        "max_price_band": 4,
        "limit": 5,
    })

    print("\nMCP TOOL RESULT:")
    print(result)


if __name__ == "__main__":
    asyncio.run(main())
