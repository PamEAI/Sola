"""简单 MCP Server，用于测试发现与调用。

运行：python tests/test_mcp_server.py
"""

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool


server = Server("test-server")


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="greet",
            description="根据名字生成问候语",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "用户名字"},
                },
                "required": ["name"],
            },
        ),
        Tool(
            name="add",
            description="两数相加",
            inputSchema={
                "type": "object",
                "properties": {
                    "a": {"type": "number", "description": "第一个数"},
                    "b": {"type": "number", "description": "第二个数"},
                },
                "required": ["a", "b"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name == "greet":
        return [TextContent(type="text", text=f"Hello, {arguments.get('name', 'world')}!")]
    if name == "add":
        return [TextContent(type="text", text=str(arguments.get("a", 0) + arguments.get("b", 0)))]
    return [TextContent(type="text", text=f"Unknown tool: {name}")]


async def main():
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
