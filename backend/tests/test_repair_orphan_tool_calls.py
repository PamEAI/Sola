"""中断恢复孤儿 tool_call 清理回归测试（2026-08-19）。

场景：用户主动停止生成时，checkpoint 可能残留「AIMessage 带 tool_calls 但无
对应 ToolMessage」的孤儿消息；重新发送时 LangGraph 校验报
「Found AIMessages with tool_calls that do not have a corresponding ToolMessage」，
SSE 直接 error+final 无回复。修复：astream 前 _repair_orphan_tool_calls 检测并
删除整个 checkpoint 线程（前端每轮全量发送历史，重建无损）。
"""

import asyncio
import os
import sys
from unittest.mock import AsyncMock, MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from src.api.agent import _repair_orphan_tool_calls


def _mk_checkpoint(messages):
    return {"channel_values": {"messages": messages}}


def test_orphan_tool_call_triggers_delete():
    """带 tool_calls 的 AIMessage 无配对 ToolMessage → 删除线程。"""
    messages = [
        HumanMessage(content="看图"),
        AIMessage(content="", tool_calls=[{"id": "c1", "name": "tool_x", "args": {}}]),
    ]
    cp = MagicMock()
    cp.aget = AsyncMock(return_value=_mk_checkpoint(messages))
    cp.adelete_thread = AsyncMock()
    asyncio.run(_repair_orphan_tool_calls(cp, "sess-orphan"))
    cp.adelete_thread.assert_awaited_once_with("sess-orphan")


def test_paired_tool_call_keeps_thread():
    """tool_call 有配对 ToolMessage → 不删除线程。"""
    messages = [
        HumanMessage(content="看图"),
        AIMessage(content="", tool_calls=[{"id": "c1", "name": "tool_x", "args": {}}]),
        ToolMessage(content="ok", tool_call_id="c1"),
    ]
    cp = MagicMock()
    cp.aget = AsyncMock(return_value=_mk_checkpoint(messages))
    cp.adelete_thread = AsyncMock()
    asyncio.run(_repair_orphan_tool_calls(cp, "sess-paired"))
    cp.adelete_thread.assert_not_awaited()


def test_no_tool_calls_keeps_thread():
    cp = MagicMock()
    cp.aget = AsyncMock(return_value=_mk_checkpoint([HumanMessage(content="hi")]))
    cp.adelete_thread = AsyncMock()
    asyncio.run(_repair_orphan_tool_calls(cp, "sess-nocall"))
    cp.adelete_thread.assert_not_awaited()


def test_no_checkpoint_keeps_thread():
    cp = MagicMock()
    cp.aget = AsyncMock(return_value=None)
    cp.adelete_thread = AsyncMock()
    asyncio.run(_repair_orphan_tool_calls(cp, "sess-nocheck"))
    cp.adelete_thread.assert_not_awaited()


def test_none_checkpointer_safe():
    asyncio.run(_repair_orphan_tool_calls(None, "sess-none"))


def test_aget_failure_ignored():
    cp = MagicMock()
    cp.aget = AsyncMock(side_effect=RuntimeError("db down"))
    cp.adelete_thread = AsyncMock()
    asyncio.run(_repair_orphan_tool_calls(cp, "sess-fail"))
    cp.adelete_thread.assert_not_awaited()
