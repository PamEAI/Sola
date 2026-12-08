"""Agent 动态工具加载模块。

提供工具注册、匹配、加载、执行的全流程能力。
"""

from src.agent_tools.registry import (
    get_tool,
    list_active_tools,
    list_builtin_tools,
    create_or_update_tool,
)
from src.agent_tools.matcher import match_tools
from src.agent_tools.loader import load_matched_tools, load_all_active_tools, inject_prompt_instructions
from src.agent_tools.executor import execute_tool

__all__ = [
    "get_tool",
    "list_active_tools",
    "list_builtin_tools",
    "create_or_update_tool",
    "match_tools",
    "load_matched_tools",
    "load_all_active_tools",
    "inject_prompt_instructions",
    "execute_tool",
]
