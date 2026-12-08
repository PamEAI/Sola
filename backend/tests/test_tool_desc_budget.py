"""工具描述注入 system prompt 的预算控制回归测试（2026-08-18）。

借鉴 Claude Code SkillTool/prompt.ts 的 SKILL_BUDGET_CONTEXT_PERCENT 机制：
预算 = 窗口 token × chars_per_token × percent；单条硬上限 max_chars；
三级降级（全量 / 均分截断 / 只留工具名）。

覆盖：
- 预算充足 → 全部描述注入（完整）
- 单条超长 → 硬上限截断（…）
- 超预算 → 均分截断每条描述
- 预算极小 → 只留工具名（不丢可发现性）
- 非 Prompt 型工具不注入
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from src.agent_tools.loader import (
    _tool_desc_line,
    get_tool_desc_budget,
    inject_prompt_instructions,
)
from src.config import settings


def _mk_tool(tool_id: str, name: str, desc: str, instructions: str = "详细指令", when_to_use: str = ""):
    """构造最小 AgentTool（仅用 loader 关心的字段）。"""
    from src.db.models import AgentTool

    return AgentTool(
        tool_id=tool_id,
        name=name,
        description=desc,
        when_to_use=when_to_use,
        implementation_type="prompt",
        instructions=instructions,
        scope="general",
        status="active",
    )


def _mk_func_tool(tool_id: str, name: str, desc: str):
    from src.db.models import AgentTool

    return AgentTool(
        tool_id=tool_id,
        name=name,
        description=desc,
        implementation_type="function",
        instructions="",
        scope="general",
        status="active",
    )


# ---------- 预算计算 ----------

def test_budget_from_window(monkeypatch):
    # 128k 窗口 × 4 字符/token × 1% = 5120
    monkeypatch.setattr(settings, "context_window_default", 128_000)
    monkeypatch.setattr(settings, "context_tool_desc_budget_percent", 0.01)
    monkeypatch.setattr(settings, "context_tool_desc_chars_per_token", 4)
    assert get_tool_desc_budget(128_000) == 5120


def test_budget_floor(monkeypatch):
    # 窗口极小也不低于 floor
    monkeypatch.setattr(settings, "context_tool_desc_budget_floor", 1_000)
    assert get_tool_desc_budget(100) == 1000


def test_budget_default_window(monkeypatch):
    # 无窗口信息 → 用默认窗口
    monkeypatch.setattr(settings, "context_window_default", 128_000)
    monkeypatch.setattr(settings, "context_tool_desc_budget_percent", 0.01)
    monkeypatch.setattr(settings, "context_tool_desc_chars_per_token", 4)
    monkeypatch.setattr(settings, "context_tool_desc_budget_floor", 1_000)
    assert get_tool_desc_budget(None) == 5120


# ---------- 单条描述 ----------

def test_tool_desc_line_short(monkeypatch):
    monkeypatch.setattr(settings, "context_tool_desc_max_chars", 250)
    t = _mk_tool("t1", "合同审查", "审查合同风险")
    line = _tool_desc_line(t)
    assert line == "【工具：合同审查】审查合同风险"
    assert "详细指令" not in line  # instructions 不进入发现性描述


def test_tool_desc_line_with_when_to_use(monkeypatch):
    monkeypatch.setattr(settings, "context_tool_desc_max_chars", 250)
    t = _mk_tool("t1", "合同审查", "审查合同风险", when_to_use="用户提到合同时使用")
    assert "审查合同风险 - 用户提到合同时使用" in _tool_desc_line(t)


def test_tool_desc_line_hard_cap(monkeypatch):
    monkeypatch.setattr(settings, "context_tool_desc_max_chars", 30)
    t = _mk_tool("t1", "长描述工具", "这是" * 100)
    line = _tool_desc_line(t)
    # max_chars 约束的是描述部分（前缀 【工具：名】 不计入，对齐 Claude Code）
    prefix = "【工具：长描述工具】"
    assert line.startswith(prefix)
    assert len(line[len(prefix):]) <= 30
    assert line.endswith("…")


# ---------- 预算三级策略 ----------

def test_all_full_within_budget(monkeypatch):
    """预算充足 → 全部注入（每条带完整短描述）。"""
    monkeypatch.setattr(settings, "context_tool_desc_budget_percent", 0.01)
    monkeypatch.setattr(settings, "context_tool_desc_chars_per_token", 4)
    monkeypatch.setattr(settings, "context_tool_desc_budget_floor", 1_000)
    monkeypatch.setattr(settings, "context_tool_desc_max_chars", 250)
    tools = [_mk_tool(f"t{i}", f"工具{i}", f"描述{i}" * 10) for i in range(5)]
    out = inject_prompt_instructions(tools, context_window_tokens=128_000)
    for t in tools:
        assert t.name in out
    assert "详细指令" not in out  # instructions 全量不注入


def test_truncated_when_over_budget(monkeypatch):
    """超预算 → 均分截断，输出长度不超过预算。"""
    monkeypatch.setattr(settings, "context_tool_desc_budget_percent", 0.01)
    monkeypatch.setattr(settings, "context_tool_desc_chars_per_token", 4)
    monkeypatch.setattr(settings, "context_tool_desc_budget_floor", 1_000)
    monkeypatch.setattr(settings, "context_tool_desc_max_chars", 250)
    monkeypatch.setattr(settings, "context_tool_desc_min_length", 20)
    # 50 个超长描述工具 → 远超 5120 预算
    tools = [_mk_tool(f"t{i}", f"工具{i:02d}", "这是一段非常长的工具描述" * 20) for i in range(50)]
    out = inject_prompt_instructions(tools, context_window_tokens=128_000)
    # 输出 ≤ 预算 + 尾部省略容差
    assert len(out) <= 5120 + 5
    # 名字全部保留（可发现性不丢）
    for t in tools:
        assert t.name in out


def test_names_only_when_budget_tiny(monkeypatch):
    """预算极小 → 只留工具名。"""
    monkeypatch.setattr(settings, "context_tool_desc_budget_percent", 0.0001)
    monkeypatch.setattr(settings, "context_tool_desc_chars_per_token", 4)
    monkeypatch.setattr(settings, "context_tool_desc_budget_floor", 100)
    monkeypatch.setattr(settings, "context_tool_desc_min_length", 20)
    tools = [_mk_tool(f"t{i}", f"工具{i}", "长描述" * 100) for i in range(20)]
    out = inject_prompt_instructions(tools, context_window_tokens=128_000)
    # 每行只剩【工具：名】（描述被裁掉）
    assert out == "\n".join(f"【工具：工具{i}】" for i in range(20))


def test_function_tools_not_injected():
    """非 Prompt 型工具不注入。"""
    tools = [_mk_func_tool("f1", "本地函数", "函数描述")]
    assert inject_prompt_instructions(tools) == ""


def test_empty_input():
    assert inject_prompt_instructions([]) == ""


def test_default_budget_no_window(monkeypatch):
    """不传窗口 → 用默认窗口预算，仍能完整注入少量工具。"""
    monkeypatch.setattr(settings, "context_window_default", 128_000)
    monkeypatch.setattr(settings, "context_tool_desc_budget_percent", 0.01)
    monkeypatch.setattr(settings, "context_tool_desc_chars_per_token", 4)
    monkeypatch.setattr(settings, "context_tool_desc_max_chars", 250)
    tools = [_mk_tool("t1", "工具一", "短描述") for _ in range(3)]
    out = inject_prompt_instructions(tools)
    assert "工具一" in out
