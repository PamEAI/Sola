"""MCP Server 连接与调用客户端。

使用官方 `mcp` Python SDK：
- stdio transport: `mcp.client.stdio.stdio_client`
- sse transport: `mcp.client.sse.sse_client`
"""

import asyncio
from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.sse import sse_client
from mcp.types import CallToolResult, ListToolsResult

from src.db.mcp_models import MCPServerConfig


@asynccontextmanager
async def _mcp_session(
    server: MCPServerConfig,
) -> AsyncGenerator[ClientSession, None]:
    """根据 server 配置创建并初始化 MCP ClientSession。"""
    if server.transport == "stdio":
        if not server.command:
            raise ValueError("stdio transport 必须提供 command")
        params = StdioServerParameters(
            command=server.command,
            args=server.args or [],
            env=server.env or {},
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield session

    elif server.transport == "sse":
        if not server.url:
            raise ValueError("sse transport 必须提供 url")
        headers = server.headers or {}
        async with sse_client(server.url, headers=headers) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield session

    else:
        raise ValueError(f"不支持的 MCP transport: {server.transport}")


async def discover_mcp_tools(server: MCPServerConfig) -> list[dict]:
    """连接 MCP Server 并列出其提供的工具。

    返回每个工具的 dict，包含 name、description、inputSchema 等字段。
    """
    async with _mcp_session(server) as session:
        result: ListToolsResult = await session.list_tools()
        return [tool.model_dump(mode="json") for tool in result.tools]


DEFAULT_MCP_TIMEOUT = 60


async def call_mcp_tool(
    server: MCPServerConfig,
    tool_name: str,
    params: dict,
    timeout: int = DEFAULT_MCP_TIMEOUT,
) -> CallToolResult:
    """调用 MCP Server 上的指定工具，支持超时控制。"""
    async with _mcp_session(server) as session:
        return await asyncio.wait_for(
            session.call_tool(tool_name, params),
            timeout=timeout,
        )


def extract_tool_result_text(result: CallToolResult) -> Any:
    """将 CallToolResult 中的 content 提取为可序列化的 Python 对象。

    优先提取 text 类型内容；对于图片或嵌入资源，保留其类型信息。
    """
    contents = []
    for item in result.content:
        # MCP SDK 的 content 可能是 TextContent、ImageContent、EmbeddedResource
        data = item.model_dump(mode="json")
        if data.get("type") == "text":
            contents.append(data.get("text", ""))
        else:
            contents.append(data)

    if not contents:
        return ""
    if len(contents) == 1 and isinstance(contents[0], str):
        return contents[0]
    return contents
