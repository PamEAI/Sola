"""Agent 工具执行器：根据 implementation_type 分发执行工具。"""

import json
import importlib
import os
from pathlib import Path
import httpx
from typing import Any, Optional
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.language_models.chat_models import BaseChatModel

from src.db.models import AgentTool
from src.tools._model_resolver import get_chat_model_for_task
from src.config import settings

# 允许 function 型工具调用的模块白名单前缀
ALLOWED_MODULE_PREFIXES = (
    "src.tools.",
)

DEFAULT_TIMEOUT = 30


async def execute_tool(
    tool: AgentTool,
    params: dict,
    context: Optional[dict] = None,
    model: Optional[BaseChatModel] = None,
) -> Any:
    """根据工具类型分发执行。

    执行前会经过轻量治理 pipeline：
    1. 输入参数校验（parameters JSON Schema）
    2. 按实现类型分发执行
    3. 结果标准化
    """
    impl = tool.implementation_type or "prompt"
    context = context or {}

    # Step 1: 输入校验
    validation_error = _validate_params(tool.parameters, params)
    if validation_error:
        return {"error": f"输入参数校验失败: {validation_error}"}

    # Step 2: 权限/安全检查
    permission_error = _check_tool_permissions(tool, params)
    if permission_error:
        return {"error": f"权限检查失败: {permission_error}"}

    # Step 3: 执行
    if impl == "prompt":
        result = await _execute_prompt_tool(tool, params, context, model)
    elif impl == "function":
        result = await _execute_function_tool(tool, params, context)
    elif impl == "api":
        result = await _execute_api_tool(tool, params, context)
    elif impl == "mcp":
        result = await _execute_mcp_tool(tool, params)
    elif impl == "workflow":
        result = await _execute_workflow_tool(tool, params, context)
    else:
        return {"error": f"不支持的 implementation_type: {impl}"}

    # Step 4: 结果标准化
    return _normalize_tool_result(tool, result)


def _validate_params(schema: Optional[dict], params: dict) -> Optional[str]:
    """根据 parameters JSON Schema 校验输入参数。"""
    if not schema:
        return None

    properties = schema.get("properties", {})
    required = set(schema.get("required", []))

    # 检查必填字段
    for key in required:
        if key not in params or params[key] is None or params[key] == "":
            return f"缺少必填参数: {key}"

    # 简单类型校验
    type_map = {
        "string": str,
        "integer": int,
        "number": (int, float),
        "boolean": bool,
        "array": list,
        "object": dict,
    }
    for key, value in params.items():
        prop = properties.get(key)
        if not prop:
            continue
        # None 视为未提供：非必填字段跳过类型校验（必填字段已在上方拦截）
        if value is None and key not in required:
            continue
        expected_type = type_map.get(prop.get("type"))
        if expected_type and not isinstance(value, expected_type):
            return f"参数 {key} 类型错误，期望 {prop.get('type')}，实际 {type(value).__name__}"

    return None


def _check_tool_permissions(tool: AgentTool, params: dict) -> Optional[str]:
    """工具级权限/安全检查（fail-closed 扩展点）。

    当前实现：
    - 禁止 function 型工具调用非 src.tools. 白名单模块
    - 禁止 API 型工具访问内网/本地地址（基础 SSRF 防护）
    """
    import re

    if tool.implementation_type == "api":
        runtime = tool.runtime_config or {}
        url = runtime.get("url", "")
        # 简单 SSRF 检查：禁止 localhost/127.0.0.1 和常见内网地址
        blocked = re.compile(r"^(https?://)?(localhost|127\.\d+\.\d+\.\d+|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+)", re.IGNORECASE)
        if blocked.match(url):
            return f"API 工具不允许访问本地/内网地址: {url}"

    return None


def _normalize_tool_result(tool: AgentTool, result: Any) -> Any:
    """标准化工具执行结果。"""
    if isinstance(result, dict) and "error" in result:
        return result

    # 如果定义了 response_schema 但返回不是 dict，尝试包装
    if tool.response_schema and not isinstance(result, dict):
        return {"result": result}

    return result


async def _execute_prompt_tool(
    tool: AgentTool,
    params: dict,
    context: dict,
    model: Optional[BaseChatModel],
) -> Any:
    """执行 Prompt 型工具：将 instructions 注入 System Prompt，调用 LLM。

    支持变量插值 {{var}}、示例注入和使用统计更新。
    """
    instructions = tool.instructions or tool.description or ""
    if not instructions:
        return {"error": "Prompt 型工具缺少 instructions"}

    # 模型选择优先级：传入模型 > model_override > tool.task_type > runtime_config.task_type > chat
    if model is None:
        if tool.model_override:
            from src.models.router import ModelRouter
            from src.db.engine import async_session_maker
            async with async_session_maker() as db:
                router = ModelRouter(db)
                try:
                    model = await router.get_chat_model_by_name(tool.model_override, streaming=False)
                except Exception:
                    pass
        if model is None:
            task_type = tool.task_type or (tool.runtime_config or {}).get("task_type", "chat")
            model = await get_chat_model_for_task(task_type)
        if model is None and task_type != "chat":
            # 工具任务路由未配置时回退到默认 chat 路由（与注释声明的优先级一致）
            model = await get_chat_model_for_task("chat")
        if model is None:
            return {"error": f"无法为工具 {tool.tool_id} 解析可用模型"}

    # 变量插值：将 {{var}} 替换为 params 中的值
    rendered_instructions = _render_template(instructions, params)

    # 构造用户内容：把 params 和 context 序列化；params 中指向平台可访问
    # 文件（exports / agent-uploads / workspace / ALLOWED_LOCAL_DIRS）的路径
    # 会被自动读取内容注入（只读），供 LLM 直接分析，无需模型再调解析工具。
    user_content = json.dumps(
        {"params": params, "context": context, "file_contents": _load_prompt_file_refs(params)},
        ensure_ascii=False, default=str,
    )

    messages = [
        SystemMessage(content=rendered_instructions),
        HumanMessage(content=user_content),
    ]

    try:
        response = await model.ainvoke(messages)
        content = response.content

        # 异步更新使用统计（不阻塞响应）
        await _bump_tool_usage(tool)

        # 如果定义了 response_schema，尝试校验/解析 JSON
        if tool.response_schema:
            try:
                return json.loads(content) if isinstance(content, str) else content
            except json.JSONDecodeError:
                return {"raw": content, "error": "模型输出不是有效 JSON"}
        return content
    except Exception as e:
        return {"error": f"Prompt 工具执行失败: {str(e)}"}


_PROMPT_FILE_MAX_CHARS = 12000  # 单个注入文件的最大字符数，防止上下文膨胀
_PROMPT_FILE_HINTS = ("file_path", "data_ref", "file", "path", "excel_path", "csv_path", "data_file")


def _load_prompt_file_refs(params: dict) -> dict:
    """扫描 Prompt 型工具参数中的文件路径引用，只读白名单目录内文件内容。

    Prompt 型工具（如 data_analysis / nl2sql 的 schema 输入）自身不执行文件读取，
    模型拿到的是路径字符串。这里在调用 LLM 前把平台可访问目录
    （exports / agent-uploads / workspace / ALLOWED_LOCAL_DIRS，与 stats_analysis
    的 resolve_input 白名单口径一致）内的 csv/xlsx/txt/md/json 文件内容读取并注入
    user_content，让 LLM 直接基于数据作答，不再要求用户手动粘贴。

    - 只读：仅 open('r')，绝不写文件。
    - 越界/不存在/不可读类型：跳过并在返回值中记录原因，不抛异常。
    """
    allowed_dirs: list[str] = []
    for d in (settings.agent_uploads_dir, settings.exports_dir, settings.workspace_dir):
        if d:
            allowed_dirs.append(str(Path(d).resolve()))
    extra = [
        d.strip()
        for d in (settings.allowed_local_dirs.split(",") if settings.allowed_local_dirs else [])
        if d.strip()
    ]
    allowed_dirs += [str(Path(d).resolve()) for d in extra]

    candidates: list[str] = []
    for key, value in params.items():
        if isinstance(value, str) and value.strip():
            candidates.append((key, value.strip()))
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, str) and item.strip():
                    candidates.append((key, item.strip()))

    loaded: dict = {}
    seen: set[str] = set()
    for key, raw in candidates:
        if not raw or raw in seen:
            continue
        # 快速预判：形如路径（含 / 或 \）才进入解析
        if "/" not in raw and "\\" not in raw:
            continue
        try:
            p = Path(raw).resolve()
        except Exception:  # noqa: BLE001
            continue
        if not any(str(p).startswith(d + os.sep) or str(p) == d for d in allowed_dirs):
            continue
        if not p.is_file():
            continue
        seen.add(raw)
        try:
            content = _read_prompt_file(p)
            loaded[raw] = content
        except Exception as e:  # noqa: BLE001
            loaded[raw] = f"[文件读取失败: {e}]"

    return loaded


def _read_prompt_file(p: Path) -> str:
    """按扩展名读取文件为文本（csv/xlsx 转表格文本，其余读原文），并截断。"""
    import io
    suffix = p.suffix.lower()
    if suffix in (".csv", ".xlsx", ".xls"):
        try:
            import pandas as pd
            if suffix == ".csv":
                df = pd.read_csv(p)
            else:
                df = pd.read_excel(p, sheet_name=None)
                parts = []
                if isinstance(df, dict):
                    for name, sub in df.items():
                        parts.append(f"### Sheet: {name}\n{sub.to_csv(index=False)}")
                    return _truncate("\n\n".join(parts))
                return _truncate(df.to_csv(index=False))
            return _truncate(df.to_csv(index=False))
        except Exception as e:  # noqa: BLE001
            return f"[表格文件解析失败: {e}，可改用 document_parse 解析]"
    if suffix in (".txt", ".md", ".json", ".log", ".csv", ".html"):
        return _truncate(p.read_text(encoding="utf-8", errors="replace"))
    return f"[不支持自动读取的类型 .{suffix}，请调用 document_parse 等解析工具]"


def _truncate(text: str) -> str:
    if len(text) > _PROMPT_FILE_MAX_CHARS:
        return text[:_PROMPT_FILE_MAX_CHARS] + f"\n... [已截断，全文 {len(text)} 字符]"
    return text


def _render_template(template: str, params: dict) -> str:
    """简单的 {{var|default}} 变量插值。"""
    import re
    def _replace(match):
        expr = match.group(1).strip()
        if "|" in expr:
            key, default = expr.split("|", 1)
            default = default.strip().strip("'\"")
        else:
            key, default = expr, ""
        return str(params.get(key, default))

    return re.sub(r"\{\{\s*([^}]+)\s*\}\}", _replace, template)


async def _bump_tool_usage(tool: AgentTool) -> None:
    """更新工具使用次数和最近使用时间。"""
    from src.db.engine import async_session_maker
    from datetime import datetime

    try:
        async with async_session_maker() as db:
            tool.usage_count = (tool.usage_count or 0) + 1
            tool.last_used_at = datetime.utcnow()
            await db.commit()
    except Exception:
        # 使用统计失败不应影响主流程
        pass


async def _execute_function_tool(tool: AgentTool, params: dict, context: dict) -> Any:
    """执行 Function 型工具：动态调用本地函数。"""
    runtime = tool.runtime_config or {}
    module_name = runtime.get("module")
    function_name = runtime.get("function")

    if not module_name or not function_name:
        return {"error": "Function 型工具缺少 module 或 function 配置"}

    # 安全校验：只允许白名单前缀模块
    if not any(module_name.startswith(p) for p in ALLOWED_MODULE_PREFIXES):
        return {"error": f"模块 {module_name} 不在允许的白名单内"}

    try:
        module = importlib.import_module(module_name)
        func = getattr(module, function_name)
        # 把 params 传给函数，支持同步/异步函数
        import inspect
        if inspect.iscoroutinefunction(func):
            return await func(**params)
        else:
            return func(**params)
    except Exception as e:
        return {"error": f"Function 工具执行失败: {str(e)}"}


async def _execute_api_tool(tool: AgentTool, params: dict, context: dict) -> Any:
    """执行 API 型工具：调用外部 HTTP 接口。"""
    runtime = tool.runtime_config or {}
    url = runtime.get("url")
    method = runtime.get("method", "POST").upper()
    headers = runtime.get("headers", {})
    timeout = runtime.get("timeout", DEFAULT_TIMEOUT)

    if not url:
        return {"error": "API 型工具缺少 url 配置"}

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            if method == "GET":
                response = await client.get(url, params=params, headers=headers)
            else:
                response = await client.request(method, url, json=params, headers=headers)
            response.raise_for_status()
            return response.json() if response.headers.get("content-type", "").startswith("application/json") else response.text
    except Exception as e:
        return {"error": f"API 工具执行失败: {str(e)}"}


async def _execute_mcp_tool(tool: AgentTool, params: dict) -> Any:
    """执行 MCP 型工具：连接 MCP Server 并调用指定工具。"""
    from sqlalchemy import select
    from src.db.engine import async_session_maker
    from src.db.mcp_models import MCPServerConfig
    from src.mcp_client.client import call_mcp_tool, extract_tool_result_text

    runtime = tool.runtime_config or {}
    server_id = runtime.get("mcp_server_id")
    tool_name = runtime.get("mcp_tool_name")

    if not server_id or not tool_name:
        return {"error": "MCP 型工具缺少 mcp_server_id 或 mcp_tool_name 配置"}

    async with async_session_maker() as db:
        result = await db.execute(select(MCPServerConfig).where(MCPServerConfig.id == server_id))
        server = result.scalar_one_or_none()
        if not server:
            return {"error": f"MCP Server {server_id} 不存在"}
        if not server.is_active:
            return {"error": f"MCP Server {server.name} 已停用"}

        try:
            call_result = await call_mcp_tool(server, tool_name, params)
            return extract_tool_result_text(call_result)
        except Exception as e:
            return {"error": f"MCP 工具调用失败: {str(e)}"}


async def _execute_workflow_tool(tool: AgentTool, params: dict, context: dict) -> Any:
    """执行 Workflow 型工具：预留扩展点。"""
    return {"error": "Workflow 型工具尚未实现"}
