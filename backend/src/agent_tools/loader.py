"""Agent 工具加载器：把数据库中的 AgentTool 动态转换为 LangChain Tool。"""

import asyncio
import json
from typing import List, Optional, Type
from pydantic import create_model, BaseModel, Field
from langchain_core.tools import StructuredTool
from sqlalchemy.ext.asyncio import AsyncSession

from src.agent_tools.matcher import match_tools
from src.agent_tools.executor import execute_tool
from src.config import settings
from src.db.models import AgentTool


def _build_args_schema(tool: AgentTool) -> Optional[Type[BaseModel]]:
    """根据工具的 parameters JSON Schema 动态生成 Pydantic 模型。"""
    params = tool.parameters or {}
    properties = params.get("properties", {})
    required = set(params.get("required", []))

    if not properties:
        return None

    fields = {}
    for name, schema in properties.items():
        field_type = _json_schema_type_to_python(schema.get("type", "string"))
        description = schema.get("description", "")
        schema_default = schema.get("default", None)
        if name in required:
            default = ...
        elif "default" in schema:
            default = schema_default
        else:
            default = None
        fields[name] = (Optional[field_type] if name not in required else field_type, Field(default, description=description))

    # 模型名避免特殊字符
    model_name = f"ToolArgs_{tool.tool_id.replace('-', '_')}"
    return create_model(model_name, **fields)


def _json_schema_type_to_python(type_str: str):
    """简单映射 JSON Schema 类型到 Python 类型。"""
    mapping = {
        "string": str,
        "integer": int,
        "number": float,
        "boolean": bool,
        "array": list,
        "object": dict,
    }
    return mapping.get(type_str, str)


def _build_tool(tool: AgentTool, session_id: Optional[str] = None) -> StructuredTool:
    """把单个 AgentTool 转换为 StructuredTool。

    session_id 用于工具调用超时卸载（tool_timeout.record_tool_timeout）：
    单次调用超过 settings.agent_tool_timeout 秒时，把该工具记入本会话
    超时黑名单，返回给模型「已超时、已卸载」的错误引导，下一轮不再加载。
    """
    args_schema = _build_args_schema(tool)

    async def _invoke(**kwargs) -> str:
        try:
            result = await asyncio.wait_for(
                execute_tool(tool, kwargs),
                timeout=settings.agent_tool_timeout,
            )
        except asyncio.TimeoutError:
            if settings.agent_tool_timeout_unload:
                from src.agent_tools.tool_timeout import record_tool_timeout
                record_tool_timeout(session_id or "", tool.tool_id)
            return json.dumps({
                "error": (
                    f"工具 {tool.name} 调用超时（>{settings.agent_tool_timeout}s），"
                    "已从本会话可用工具中卸载。请改用其他方式（如任务管理查询进度）"
                    "或换用其他工具继续。"
                ),
            }, ensure_ascii=False)
        # LangChain 工具返回字符串最稳定
        if isinstance(result, str):
            return result
        return json.dumps(result, ensure_ascii=False, default=str)

    # 同步包装：动态工具建议在异步环境中调用，同步调用给出提示
    def _sync_invoke(**kwargs) -> str:
        return "[动态工具建议在异步 Agent 中调用]"

    return StructuredTool.from_function(
        func=_sync_invoke,
        coroutine=_invoke,
        name=tool.tool_id,
        description=tool.description or tool.name,
        args_schema=args_schema,
        return_direct=False,
    )


async def load_matched_tools(
    db: AsyncSession,
    query: str,
    domain_hint: Optional[str] = None,
    file_types: Optional[List[str]] = None,
    top_k: int = 5,
    session_id: Optional[str] = None,
) -> List[StructuredTool]:
    """根据用户输入匹配并加载动态工具。"""
    tools = await match_tools(db, query, domain_hint, file_types, top_k)
    return [_build_tool(t, session_id=session_id) for t in tools]


async def load_all_active_tools(db: AsyncSession) -> List[StructuredTool]:
    """加载所有 active 工具（用于管理或 fallback）。"""
    from src.agent_tools.registry import list_active_tools
    tools = await list_active_tools(db)
    return [_build_tool(t) for t in tools]


async def load_tools_by_ids(
    db: AsyncSession,
    tool_ids: List[str],
    session_id: Optional[str] = None,
) -> List[StructuredTool]:
    """按 tool_id 列表直接加载 active 的通用工具。

    用于「会话粘性加载」：本轮 query 未命中关键词、但历史轮次已调用过的工具，
    保持加载以避免模型按对话上下文再次调用时报 not a valid tool。
    """
    if not tool_ids:
        return []
    from sqlalchemy import select
    result = await db.execute(
        select(AgentTool).where(
            AgentTool.tool_id.in_(list(tool_ids)),
            AgentTool.status == "active",
            AgentTool.scope == "general",
        )
    )
    return [_build_tool(t, session_id=session_id) for t in result.scalars().all()]


def get_tool_desc_budget(context_window_tokens: Optional[int] = None) -> int:
    """工具描述注入 system prompt 的字符预算。

    借鉴 Claude Code SkillTool/prompt.ts 的 SKILL_BUDGET_CONTEXT_PERCENT：
    budget = 窗口 token × CHARS_PER_TOKEN × percent；无窗口信息时用默认窗口。
    预算下限 floor 防止窗口过小时工具列表消失。
    """
    tokens = context_window_tokens or settings.context_window_default
    budget = int(
        tokens
        * settings.context_tool_desc_chars_per_token
        * settings.context_tool_desc_budget_percent
    )
    return max(settings.context_tool_desc_budget_floor, budget)


def _tool_desc_line(tool: AgentTool) -> str:
    """单条工具描述行：name + 短描述（硬上限截断）。

    仅放「发现性描述」（description + when_to_use）；完整 instructions 由
    executor 在工具调用时注入，system prompt 不放全文（防上下文膨胀）。
    description 为空时回退到 instructions 开头（同样截断）。
    """
    desc = tool.description or tool.name
    if tool.when_to_use:
        desc = f"{desc} - {tool.when_to_use}"
    if not tool.description and tool.instructions:
        desc = f"{desc} - {tool.instructions[:80].strip()}"
    if len(desc) > settings.context_tool_desc_max_chars:
        desc = desc[: settings.context_tool_desc_max_chars - 1] + "…"
    return f"【工具：{tool.name}】{desc}"


def inject_prompt_instructions(
    tools: List[AgentTool],
    context_window_tokens: Optional[int] = None,
) -> str:
    """把 Prompt 型工具的描述按预算组装成追加 System Prompt 的文本。

    三级策略（对齐 Claude Code SkillTool formatCommandsWithinBudget）：
      1. 全量描述 ≤ 预算 → 全部注入；
      2. 超预算 → 按剩余预算均分截断每条描述（不低于 min_length）；
      3. 均分后低于 min_length → 只留工具名（保证可发现，不占预算）。
    完整 instructions 由 executor 在调用时注入，此处不承载（无损降级）。
    """
    prompt_tools = [
        t for t in tools
        if t.implementation_type == "prompt"
        and (t.instructions or t.description)
    ]
    if not prompt_tools:
        return ""

    budget = get_tool_desc_budget(context_window_tokens)
    full_entries = [_tool_desc_line(t) for t in prompt_tools]
    # 每条 + 1 换行符开销
    full_total = sum(len(e) + 1 for e in full_entries)

    if full_total <= budget:
        return "\n".join(full_entries)

    # 超预算：先算「工具名 + 前缀」的固定开销，剩余预算均分给描述
    name_overhead = sum(len(f"【工具：{t.name}】") + 2 for t in prompt_tools)
    available_for_desc = budget - name_overhead
    if available_for_desc <= 0:
        # 极端：名字都放不下全部 → 只留工具名
        return "\n".join(f"【工具：{t.name}】" for t in prompt_tools)

    max_desc_len = available_for_desc // len(prompt_tools)
    if max_desc_len < settings.context_tool_desc_min_length:
        # 描述空间不足最小可读长度 → 只留工具名
        return "\n".join(f"【工具：{t.name}】" for t in prompt_tools)

    lines = []
    for t in prompt_tools:
        full = _tool_desc_line(t)
        # 去掉前缀后的描述部分
        prefix = f"【工具：{t.name}】"
        body = full[len(prefix):]
        if len(body) <= max_desc_len:
            lines.append(full)
        else:
            lines.append(f"{prefix}{body[: max_desc_len - 1]}…")
    return "\n".join(lines)
