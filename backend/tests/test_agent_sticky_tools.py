"""会话粘性工具加载回归测试：历史轮次调用过的动态工具在追问时保持可用。

场景：第一轮 "生成HTML报告" 命中并调用 html_report_gen；第二轮 "再改一下"
不命中任何关键词，但模型按对话上下文再次调用 html_report_gen。修复前本轮
tools 不含该工具，LangGraph 报 "html_report_gen is not a valid tool"。
"""

import sys
import types
from unittest.mock import MagicMock

import pytest

# 本地开发环境缺 libpq 时 psycopg 无法导入；graphs.agent 顶层的
# AsyncPostgresSaver 仅作类型注解使用，此处容错桩掉（有完整环境时用真模块）
try:
    import langgraph.checkpoint.postgres.aio  # noqa: F401
except Exception:  # pragma: no cover
    _fake_pg = types.ModuleType("langgraph.checkpoint.postgres.aio")
    _fake_pg.AsyncPostgresSaver = object
    sys.modules["langgraph.checkpoint.postgres.aio"] = _fake_pg

from langchain_core.messages import AIMessage, HumanMessage

import src.graphs.agent as ga


class _FakeCheckpointer:
    """模拟 AsyncPostgresSaver.aget 返回的 checkpoint 结构。"""

    def __init__(self, messages):
        self._messages = messages

    async def aget(self, config):
        return {"channel_values": {"messages": self._messages}}


class TestCollectHistoryToolNames:
    @pytest.mark.asyncio
    async def test_collects_in_order_deduped(self):
        msgs = [
            HumanMessage(content="生成报告"),
            AIMessage(content="", tool_calls=[{"name": "html_report_gen", "id": "1", "args": {}}]),
            AIMessage(content="", tool_calls=[
                {"name": "chart_generate", "id": "2", "args": {}},
                {"name": "html_report_gen", "id": "3", "args": {}},  # 重复调用去重
            ]),
        ]
        names = await ga._collect_history_tool_names(_FakeCheckpointer(msgs), "s1")
        assert names == ["html_report_gen", "chart_generate"]

    @pytest.mark.asyncio
    async def test_empty_without_checkpointer_or_thread(self):
        assert await ga._collect_history_tool_names(None, "s1") == []
        assert await ga._collect_history_tool_names(_FakeCheckpointer([]), None) == []

    @pytest.mark.asyncio
    async def test_tolerates_checkpoint_read_failure(self):
        class Broken:
            async def aget(self, config):
                raise RuntimeError("db down")

        assert await ga._collect_history_tool_names(Broken(), "s1") == []


def _patch_model_resolution(monkeypatch):
    """绕过 ModelRouter / 模型解析，直接返回假模型。"""
    fake_router = MagicMock()
    fake_router.get_chat_model = _async_return(MagicMock(name="fake-model"))
    monkeypatch.setattr(ga, "ModelRouter", lambda db: fake_router)


def _async_return(value):
    async def _inner(*a, **kw):
        return value
    return _inner


def _make_build_env(monkeypatch, matched_tools, sticky_tools, captured):
    """patch build_agent_graph 的外部依赖，捕获 create_react_agent 收到的 tools。"""
    _patch_model_resolution(monkeypatch)
    monkeypatch.setattr(ga, "match_tools", _async_return([]))
    monkeypatch.setattr(ga, "inject_prompt_instructions", lambda tools, context_window_tokens=None: "")
    monkeypatch.setattr(ga, "load_matched_tools", _async_return(matched_tools))

    sticky_calls = []

    async def fake_load_by_ids(db, ids, session_id=None):
        sticky_calls.append(list(ids))
        return sticky_tools

    monkeypatch.setattr(ga, "load_tools_by_ids", fake_load_by_ids)

    def fake_create_react_agent(model, tools, prompt, checkpointer):
        captured["tools"] = list(tools)
        return MagicMock(name="agent")

    monkeypatch.setattr(ga, "create_react_agent", fake_create_react_agent)
    return sticky_calls


class TestStickyToolLoading:
    @pytest.mark.asyncio
    async def test_history_tool_loaded_when_query_misses(self, monkeypatch):
        """追问 "再改一下" 不匹配关键词时，历史调用过的 html_report_gen 仍在 tools 中。"""
        captured = {}
        history = [
            AIMessage(content="", tool_calls=[{"name": "html_report_gen", "id": "1", "args": {}}]),
        ]
        sticky_tool = MagicMock()
        sticky_tool.name = "html_report_gen"
        sticky_calls = _make_build_env(monkeypatch, matched_tools=[], sticky_tools=[sticky_tool], captured=captured)

        await ga.build_agent_graph(
            db=MagicMock(),
            checkpointer=_FakeCheckpointer(history),
            query="再改一下",
            session_id="sess-1",
        )

        tool_names = {t.name for t in captured["tools"]}
        assert "html_report_gen" in tool_names
        assert sticky_calls == [["html_report_gen"]]

    @pytest.mark.asyncio
    async def test_sticky_skips_builtin_and_matched(self, monkeypatch):
        """内置工具与本轮已匹配的工具不重复加载。"""
        captured = {}
        history = [
            AIMessage(content="", tool_calls=[
                {"name": "document_parse", "id": "1", "args": {}},      # 内置，跳过
                {"name": "html_report_gen", "id": "2", "args": {}},     # 本轮已匹配，跳过
                {"name": "chart_generate", "id": "3", "args": {}},      # 需要粘性加载
            ]),
        ]
        matched = MagicMock()
        matched.name = "html_report_gen"
        sticky_tool = MagicMock()
        sticky_tool.name = "chart_generate"
        sticky_calls = _make_build_env(
            monkeypatch, matched_tools=[matched], sticky_tools=[sticky_tool], captured=captured,
        )

        await ga.build_agent_graph(
            db=MagicMock(),
            checkpointer=_FakeCheckpointer(history),
            query="生成HTML报告",
            session_id="sess-1",
        )

        assert sticky_calls == [["chart_generate"]]
        tool_names = [t.name for t in captured["tools"]]
        assert tool_names.count("html_report_gen") == 1
        assert "chart_generate" in tool_names

    @pytest.mark.asyncio
    async def test_no_session_id_no_sticky(self, monkeypatch):
        """未传 session_id 时不做粘性加载（保持原行为）。"""
        captured = {}
        sticky_calls = _make_build_env(monkeypatch, matched_tools=[], sticky_tools=[], captured=captured)

        await ga.build_agent_graph(db=MagicMock(), query="再改一下")

        assert sticky_calls == []
