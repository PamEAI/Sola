"""工具调用超时卸载回归测试（2026-08-18）。

覆盖：
- record_tool_timeout / timed_out_tools（记录、TTL 过期清理、重置、无 session 安全）
- _build_tool._invoke 超时 → 记录黑名单 + 返回「已卸载」错误引导
- build_agent_graph 加载工具时过滤超时工具（动态 + 内置 TOOLS）
- 批处理工具 scope 已改为 ontology（doc-pipeline 专属，自由对话 matcher 排除）
"""

import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from src.agent_tools import tool_timeout as tt
from src.config import settings


# ---------- timeout_guard 纯逻辑 ----------

def test_record_and_query():
    tt.clear_all_timeouts()
    tt.record_tool_timeout("sess-t1", "web_search")
    assert tt.timed_out_tools("sess-t1") == {"web_search"}
    assert tt.timed_out_tools("sess-other") == set()


def test_timeout_ttl_expiry(monkeypatch):
    tt.clear_all_timeouts()
    monkeypatch.setattr(tt, "_TIMEOUT_TTL", 1)
    real_time = tt.time
    tt.record_tool_timeout("sess-t2", "tool_a")
    # 模拟时间前进 2 秒 → 超时记录过期
    monkeypatch.setattr(tt, "time", lambda: real_time() + 2)
    assert tt.timed_out_tools("sess-t2") == set()  # 过期自动清理


def test_reset_session():
    tt.clear_all_timeouts()
    tt.record_tool_timeout("sess-t3", "tool_b")
    tt.reset_session_timeouts("sess-t3")
    assert tt.timed_out_tools("sess-t3") == set()


def test_empty_session_safe():
    tt.clear_all_timeouts()
    tt.record_tool_timeout("", "tool_c")
    assert tt.timed_out_tools("") == set()


# ---------- _build_tool 超时 ----------

def _mk_tool(tool_id: str, name: str):
    from src.db.models import AgentTool
    return AgentTool(
        tool_id=tool_id, name=name, description=f"{name} 描述",
        implementation_type="function",
        runtime_config={"module": "src.tools.text_diff", "function": "text_diff"},
        scope="general", status="active",
    )


def test_invoke_timeout_records_and_returns_guidance(monkeypatch):
    """工具执行超时 → 记录黑名单 + 返回「已卸载」错误 JSON。"""
    from src.agent_tools.loader import _build_tool

    tt.clear_all_timeouts()
    monkeypatch.setattr(settings, "agent_tool_timeout", 0.05)
    monkeypatch.setattr(settings, "agent_tool_timeout_unload", True)

    async def slow_execute(tool, params, context=None, model=None):
        await asyncio.sleep(1)  # 远超 50ms 超时
        return "too late"

    # 替换 loader 内的 execute_tool 引用
    import src.agent_tools.loader as loader_mod
    monkeypatch.setattr(loader_mod, "execute_tool", slow_execute)

    tool = _mk_tool("t-timeout", "慢工具")
    st = _build_tool(tool, session_id="sess-invoke")
    result = asyncio.new_event_loop().run_until_complete(st.ainvoke({}))
    parsed = json.loads(result)
    assert "error" in parsed and "已从本会话可用工具中卸载" in parsed["error"]
    assert tt.timed_out_tools("sess-invoke") == {"t-timeout"}


def test_invoke_timeout_no_unload_flag(monkeypatch):
    """agent_tool_timeout_unload=False 时不记录黑名单（仅返回超时错误）。"""
    from src.agent_tools.loader import _build_tool

    tt.clear_all_timeouts()
    monkeypatch.setattr(settings, "agent_tool_timeout", 0.05)
    monkeypatch.setattr(settings, "agent_tool_timeout_unload", False)

    async def slow_execute(tool, params, context=None, model=None):
        await asyncio.sleep(1)
        return "too late"

    import src.agent_tools.loader as loader_mod
    monkeypatch.setattr(loader_mod, "execute_tool", slow_execute)

    tool = _mk_tool("t-timeout2", "慢工具2")
    st = _build_tool(tool, session_id="sess-invoke2")
    result = asyncio.new_event_loop().run_until_complete(st.ainvoke({}))
    assert "error" in json.loads(result)
    assert tt.timed_out_tools("sess-invoke2") == set()


# ---------- build_agent_graph 过滤 ----------

def test_build_agent_graph_excludes_timed_out_tools(monkeypatch):
    """超时黑名单中的工具不再注入 create_react_agent 的 tools。"""
    import src.graphs.agent as ga
    from unittest.mock import MagicMock

    tt.clear_all_timeouts()
    tt.record_tool_timeout("sess-g1", "html_report_gen")

    # 假模型 + 假匹配 + 假历史
    fake_router = MagicMock()
    fake_router.resolve_model = _async_return(True)
    fake_model = MagicMock(name="fake-model")
    fake_router.get_chat_model_by_name = _async_return(fake_model)
    fake_router.get_chat_model = _async_return(fake_model)
    monkeypatch.setattr(ga, "ModelRouter", lambda db: fake_router)
    monkeypatch.setattr(ga, "match_tools", _async_return([]))
    monkeypatch.setattr(ga, "inject_prompt_instructions", lambda tools, context_window_tokens=None: "")
    monkeypatch.setattr(ga, "load_matched_tools", _async_return([]))
    monkeypatch.setattr(ga, "load_tools_by_ids", _async_return([]))
    monkeypatch.setattr(ga, "_collect_history_tool_names", _async_return([]))

    captured = {}

    def fake_create_react_agent(model, tools, prompt, checkpointer):
        captured["tools"] = [t.name for t in tools]
        return MagicMock(name="agent")

    monkeypatch.setattr(ga, "create_react_agent", fake_create_react_agent)

    async def run():
        return await ga.build_agent_graph(
            db=None, model_name="deepseek-v4-flash",
            checkpointer=MagicMock(), session_id="sess-g1",
        )

    asyncio.run(run())
    names = captured["tools"]
    assert "html_report_gen" not in names  # 超时工具被剔除
    assert "document_parse" in names  # 其他内置工具保留


# ---------- 批处理工具 scope ----------

def test_batch_tools_scope_ontology():
    """5 个核心批处理工具应为 doc-pipeline 本体专属（自由对话不加载）。"""
    from src.agent_tools.builtins import BUILTIN_TOOLS
    pipeline_ids = {
        "archive_unpack", "file_sort_rename", "batch_parse",
        "batch_extract", "pipeline_finalize",
    }
    for t in BUILTIN_TOOLS:
        if t["tool_id"] in pipeline_ids:
            assert t["scope"] == "ontology", f"{t['tool_id']} 应为本体专属"
            assert t.get("bound_ontology") == "doc-pipeline", f"{t['tool_id']} 应绑定 doc-pipeline"
    # task_manage 保持通用（任务进度查询）
    tm = next(t for t in BUILTIN_TOOLS if t["tool_id"] == "task_manage")
    assert tm["scope"] == "general"


def _async_return(value):
    async def _inner(*a, **kw):
        return value
    return _inner
