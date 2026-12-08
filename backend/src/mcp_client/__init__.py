"""MCP (Model Context Protocol) 客户端封装。

提供 MCP Server 连接、工具发现与工具调用的统一接口，
支持 stdio 与 sse 两种 transport。
"""

from src.mcp_client.client import discover_mcp_tools, call_mcp_tool
from src.mcp_client.converter import convert_mcp_tool_to_agent_tool

__all__ = ["discover_mcp_tools", "call_mcp_tool", "convert_mcp_tool_to_agent_tool"]
