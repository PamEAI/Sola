"""将 MCP 工具定义转换为 SoLa AgentTool 数据。
"""

import re
from typing import Any


def _sanitize_tool_id(name: str) -> str:
    """将 MCP 工具名转换为合法的 tool_id。

    tool_id 只能包含字母、数字、下划线、中划线。
    """
    # 替换非法字符为下划线
    sanitized = re.sub(r"[^a-zA-Z0-9_\-]", "_", name)
    # 去除连续下划线
    sanitized = re.sub(r"_+", "_", sanitized)
    # 去除首尾下划线/中划线
    sanitized = sanitized.strip("_-")
    if not sanitized:
        sanitized = "mcp_tool"
    return sanitized


def _mcp_schema_to_sola_parameters(input_schema: dict) -> dict:
    """将 MCP inputSchema 转换为 SoLa parameters JSON Schema。

    目前保留原 schema 的顶层结构，并将 additionalProperties 设为 false
    以约束 LLM 传参。
    """
    if not input_schema or not isinstance(input_schema, dict):
        return {
            "type": "object",
            "properties": {},
            "required": [],
        }

    schema = dict(input_schema)
    # 确保 type 为 object
    schema.setdefault("type", "object")
    # properties 必须存在
    schema.setdefault("properties", {})
    # required 必须存在
    schema.setdefault("required", [])
    # 禁止额外字段，提升参数准确性
    schema.setdefault("additionalProperties", False)
    return schema


def convert_mcp_tool_to_agent_tool(server_id: str, mcp_tool: dict) -> dict:
    """把单个 MCP 工具定义转换为可写入 agent_tools 表的字典。

    Args:
        server_id: MCP Server 配置 ID
        mcp_tool: MCP list_tools 返回的工具定义

    Returns:
        AgentTool 数据字典
    """
    name = mcp_tool.get("name", "")
    if not name:
        raise ValueError("MCP 工具缺少 name 字段")

    sanitized = _sanitize_tool_id(name)
    tool_id = f"mcp_{server_id}_{sanitized}"
    # 防止 tool_id 过长
    if len(tool_id) > 80:
        tool_id = f"mcp_{server_id[:8]}_{sanitized[:40]}"

    description = mcp_tool.get("description") or name
    input_schema = mcp_tool.get("inputSchema") or {}
    parameters = _mcp_schema_to_sola_parameters(input_schema)

    # 从 schema 中抽取变量定义，供前端展示
    variables = []
    for prop_name, prop_schema in parameters.get("properties", {}).items():
        variables.append(
            {
                "name": prop_name,
                "type": prop_schema.get("type", "string"),
                "description": prop_schema.get("description", ""),
                "required": prop_name in parameters.get("required", []),
            }
        )

    return {
        "tool_id": tool_id,
        "name": name,
        "domain": "MCP",
        "sub_domain": "External",
        "tags": ["mcp", "external"],
        "trigger_keywords": name,
        "trigger_patterns": [],
        "description": description,
        "when_to_use": f"当需要调用外部 MCP 工具 {name} 时使用。",
        "examples": [],
        "variables": variables,
        "instructions": "",
        "implementation_type": "mcp",
        "task_type": "chat",
        "parameters": parameters,
        "response_schema": None,
        "runtime_config": {
            "mcp_server_id": server_id,
            "mcp_tool_name": name,
        },
        "is_builtin": False,
        "is_clonable": False,
        "status": "active",
        "priority": 50,
        "version": "1.0.0",
        "owner_role": "admin",
        "icon": "Connection",
        "color": "#409EFF",
    }
