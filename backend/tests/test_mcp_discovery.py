"""测试 MCP 发现与调用流程。

运行：python tests/test_mcp_discovery.py
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.mcp_client.client import discover_mcp_tools, call_mcp_tool, extract_tool_result_text
from src.mcp_client.converter import convert_mcp_tool_to_agent_tool


async def main():
    from src.db.mcp_models import MCPServerConfig

    server = MCPServerConfig(
        id="test-server-1",
        name="test-server",
        transport="stdio",
        command="python",
        args=[str(Path(__file__).parent / "test_mcp_server.py")],
        env={},
    )

    print("Discovering tools...")
    tools = await discover_mcp_tools(server)
    print(f"Found {len(tools)} tools:")
    for tool in tools:
        print(f"  - {tool['name']}: {tool.get('description')}")
        print(f"    schema: {tool.get('inputSchema')}")

    print("\nConverting to AgentTool...")
    for tool in tools:
        agent_tool = convert_mcp_tool_to_agent_tool(server.id, tool)
        print(f"  {agent_tool['tool_id']} -> {agent_tool['parameters']}")

    print("\nCalling greet...")
    result = await call_mcp_tool(server, "greet", {"name": "SoLa"})
    print(f"  Raw: {result}")
    print(f"  Extracted: {extract_tool_result_text(result)}")

    print("\nCalling add...")
    result = await call_mcp_tool(server, "add", {"a": 1, "b": 2})
    print(f"  Raw: {result}")
    print(f"  Extracted: {extract_tool_result_text(result)}")


if __name__ == "__main__":
    asyncio.run(main())
