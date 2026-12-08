"""上下文管理模块单元测试（三阶段）。

覆盖：token 估算 / 窗口阈值 / 预算预警 / 大工具结果落盘 /
摘要格式 / 压缩后消息构造 / 熔断计数 / 自动压缩判定。
"""

import asyncio
import json
import os

import pytest

from src.context import tokens as tk
from src.context import large_result as lr
from src.context import compactor as cp
from src.config import settings


def run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# 1. token 估算
# ---------------------------------------------------------------------------


class TestEstimateTokens:
    def test_empty(self):
        assert tk.estimate_messages_tokens([]) == 0
        assert tk.estimate_text_tokens("") == 0

    def test_cjk_heavier_than_ascii(self):
        cjk = tk.estimate_text_tokens("中文" * 100)
        ascii_ = tk.estimate_text_tokens("ab" * 100)
        assert cjk > ascii_

    def test_monotonic(self):
        short = tk.estimate_text_tokens("hello world")
        long_ = tk.estimate_text_tokens("hello world " * 50)
        assert long_ > short

    def test_messages_dicts(self):
        msgs = [
            {"role": "user", "content": "帮我解析这个文档"},
            {"role": "assistant", "content": "好的，正在解析。" * 20},
        ]
        assert tk.estimate_messages_tokens(msgs) > 0

    def test_messages_with_tool_blocks(self):
        msgs = [
            {"role": "user", "content": [{"type": "text", "text": "abc" * 50}]},
        ]
        assert tk.estimate_messages_tokens(msgs) > 0


# ---------------------------------------------------------------------------
# 2. 窗口与阈值
# ---------------------------------------------------------------------------


class TestWindowThreshold:
    def test_unknown_model_uses_default(self):
        assert tk.get_context_window("totally-unknown-model") == settings.context_window_default

    def test_known_model_mapped(self):
        assert tk.get_context_window("deepseek-v4-flash") == 128_000
        assert tk.get_context_window("Qwen/Qwen3.6-35B-A3B") == 131_072

    def test_effective_window_reserves_output(self):
        eff = tk.get_effective_window("deepseek-v4-flash")
        assert eff == 128_000 - settings.context_compact_output_reserve

    def test_auto_compact_threshold_less_than_effective(self):
        th = tk.get_auto_compact_threshold("deepseek-v4-flash")
        assert th < tk.get_effective_window("deepseek-v4-flash")

    def test_auto_compact_percent_override(self, monkeypatch):
        """context_compact_percent=80 → 阈值 = effective×80%，且早于默认绝对值。"""
        eff = tk.get_effective_window("deepseek-v4-flash")
        default_th = tk.get_auto_compact_threshold("deepseek-v4-flash")
        monkeypatch.setattr(settings, "context_compact_percent", 80)
        pct_th = tk.get_auto_compact_threshold("deepseek-v4-flash")
        assert pct_th == int(eff * 0.8)
        assert pct_th < default_th  # 80% 比默认（~77%）更早触发

    def test_auto_compact_percent_clamped_by_default(self, monkeypatch):
        """percent 过高（如 99）时 clamp 不超过默认阈值（Claude Code 语义）。"""
        default_th = tk.get_auto_compact_threshold("deepseek-v4-flash")
        monkeypatch.setattr(settings, "context_compact_percent", 99)
        assert tk.get_auto_compact_threshold("deepseek-v4-flash") <= default_th

    def test_auto_compact_percent_none_defaults(self):
        """percent=None（默认）→ 保持默认绝对值阈值。"""
        assert settings.context_compact_percent is None
        default_th = tk.get_auto_compact_threshold("deepseek-v4-flash")
        eff = tk.get_effective_window("deepseek-v4-flash")
        assert default_th == max(2000, eff - settings.context_compact_buffer)

    def test_blocking_limit_less_than_effective(self):
        bl = tk.get_blocking_limit("deepseek-v4-flash")
        eff = tk.get_effective_window("deepseek-v4-flash")
        assert bl == max(2000, eff - settings.context_blocking_buffer)
        assert bl > tk.get_auto_compact_threshold("deepseek-v4-flash")  # 硬停晚于自动压缩


# ---------------------------------------------------------------------------
# 3. 预算预警
# ---------------------------------------------------------------------------


class TestWarningState:
    def test_ok_when_low_usage(self):
        st = tk.calculate_warning_state(100, "deepseek-v4-flash")
        assert st["level"] == "ok"
        assert st["percent_left"] == 100

    def test_warning_when_close(self):
        threshold = tk.get_auto_compact_threshold("deepseek-v4-flash")
        st = tk.calculate_warning_state(threshold - 10_000, "deepseek-v4-flash")
        assert st["level"] in ("warning", "critical")
        assert st["percent_left"] < 100

    def test_critical_when_over(self):
        threshold = tk.get_auto_compact_threshold("deepseek-v4-flash")
        st = tk.calculate_warning_state(threshold + 1_000, "deepseek-v4-flash")
        assert st["level"] == "critical"
        assert st["percent_left"] == 0

    def test_zero_usage_ok(self):
        st = tk.calculate_warning_state(0, "deepseek-v4-flash")
        assert st["level"] == "ok"


# ---------------------------------------------------------------------------
# 4. 大工具结果落盘
# ---------------------------------------------------------------------------


class TestLargeResult:
    @pytest.fixture(autouse=True)
    def _fake_settings(self, monkeypatch):
        # 沙箱限制：不允许在 mkdtemp 目录内再建子目录，但允许从 cwd 链式建目录
        import shutil
        import uuid
        from pathlib import Path

        tmp = Path(os.getcwd()) / f"ctx-test-{uuid.uuid4().hex[:8]}"
        (tmp / "exports" / "_context").mkdir(parents=True, exist_ok=True)

        class Fake:
            context_dir = str(tmp / "exports" / "_context")
            context_large_result_threshold = 100
            context_large_json_threshold = 500
            context_preview_length = 40
            context_external_retention_days = 7

        monkeypatch.setattr(lr, "settings", Fake)
        yield Fake
        shutil.rmtree(tmp, ignore_errors=True)

    def test_small_result_untouched(self):
        data = {"text": "short", "ok": True}
        new_data, ref = lr.maybe_externalize_result(data, "sess-1")
        assert new_data == data
        assert ref is None

    def test_large_field_externalized(self):
        big = "长文本" * 200  # 600 字符 > 100 阈值
        data = {"text": big, "meta": {"a": 1}}
        new_data, ref = lr.maybe_externalize_result(data, "sess-1")
        assert ref is not None
        assert ref["url"].startswith("/api/v2/exports/_context/sess-1/")
        assert new_data["text"]["__external_ref__"] == ref["url"]
        assert new_data["text"]["preview"] == big[:40]
        assert new_data["meta"] == {"a": 1}
        # 落盘文件存在
        import os
        rel = ref["url"].replace("/api/v2/exports/", "")
        assert os.path.exists(os.path.join(lr.settings.context_dir.split("_context")[0].rstrip("/"), rel))

    def test_large_overall_externalized(self):
        big = "x" * 600  # 整体 JSON > 500 阈值
        data = {"nested": {"values": [big, big]}}
        new_data, ref = lr.maybe_externalize_result(data, "sess-2")
        assert ref is not None
        assert new_data["__external_ref__"] == ref["url"]
        assert new_data.get("truncated") is True

    def test_non_dict_skipped(self):
        new_data, ref = lr.maybe_externalize_result("just a string", "sess-3")
        assert new_data == "just a string"
        assert ref is None

    def test_externalize_failure_degrades_gracefully(self, monkeypatch):
        """落盘 IO 失败必须静默降级：返回原数据 + None，绝不抛异常/替换内容，
        否则 SSE tool_result 链路会被异常中断（整轮对话报错）。"""
        def _boom(session_id, content):
            raise OSError("disk full")

        monkeypatch.setattr(lr, "_write_external", _boom)
        big = "长文本" * 200  # 超过阈值
        data = {"text": big, "meta": {"a": 1}}
        new_data, ref = lr.maybe_externalize_result(data, "sess-fail")
        assert ref is None
        assert new_data == data  # 原样返回，内容未被替换
        assert isinstance(new_data["text"], str)  # 仍是完整字符串

    def test_cleanup_expired(self):
        import os
        import time
        from pathlib import Path

        root = Path(lr.settings.context_dir)
        (root / "sess-x").mkdir(parents=True, exist_ok=True)
        old = root / "sess-x" / "old.txt"
        old.write_text("old", encoding="utf-8")
        old_time = time.time() - 8 * 86400  # 超过 7 天
        os.utime(old, (old_time, old_time))
        fresh = root / "sess-x" / "fresh.txt"
        fresh.write_text("fresh", encoding="utf-8")
        removed = lr.cleanup_expired_context_files()
        assert removed == 1
        assert not old.exists()
        assert fresh.exists()


# ---------------------------------------------------------------------------
# 5. 摘要格式与压缩后消息构造
# ---------------------------------------------------------------------------


class TestCompactorFormat:
    def test_format_strips_analysis_and_wraps_summary(self):
        raw = "<analysis>思考过程</analysis>\n<summary>1. 主要请求：解析合同\n2. 结论：无重大风险</summary>"
        out = cp.format_compact_summary(raw)
        assert "<analysis>" not in out
        assert "思考过程" not in out
        assert "1. 主要请求：解析合同" in out
        assert "<summary>" not in out

    def test_format_no_tags(self):
        out = cp.format_compact_summary("纯文本摘要")
        assert out == "纯文本摘要"

    def test_build_compressed_messages_keeps_recent_rounds(self):
        msgs = [
            {"role": "user", "content": "u1"},
            {"role": "assistant", "content": "a1"},
            {"role": "user", "content": "u2"},
            {"role": "assistant", "content": "a2"},
            {"role": "user", "content": "u3"},
            {"role": "assistant", "content": "a3"},
        ]
        out = cp.build_compressed_messages(msgs, "摘要内容", keep_rounds=1)
        assert out[0]["is_compact_summary"] is True
        assert "摘要内容" in out[0]["content"]
        # 保留最后 1 轮（u3/a3）
        assert out[1:] == msgs[4:]
        assert len(out) == 3

    def test_build_compressed_no_messages(self):
        out = cp.build_compressed_messages([], "摘要", keep_rounds=2)
        assert len(out) == 1
        assert out[0]["is_compact_summary"] is True


# ---------------------------------------------------------------------------
# 6. 熔断与自动压缩判定
# ---------------------------------------------------------------------------


class TestCircuitBreaker:
    def test_failure_counts_and_blocks(self, monkeypatch):
        monkeypatch.setattr(cp.settings, "context_compact_max_failures", 3)
        cp.reset_compact_failures("sess-f")
        assert cp.record_compact_failure("sess-f") == 1
        assert not cp.auto_compact_blocked("sess-f")
        cp.record_compact_failure("sess-f")
        assert not cp.auto_compact_blocked("sess-f")
        cp.record_compact_failure("sess-f")
        assert cp.auto_compact_blocked("sess-f")

    def test_success_resets(self, monkeypatch):
        monkeypatch.setattr(cp.settings, "context_compact_max_failures", 3)
        cp.reset_compact_failures("sess-r")
        cp.record_compact_failure("sess-r")
        cp.record_compact_failure("sess-r")
        cp.record_compact_success("sess-r")
        assert not cp.auto_compact_blocked("sess-r")

    def test_should_auto_compact_threshold(self, monkeypatch):
        monkeypatch.setattr(cp.settings, "context_auto_compact_enabled", True)
        monkeypatch.setattr(cp.settings, "context_compact_max_failures", 3)
        cp.reset_compact_failures("sess-t")
        threshold = tk.get_auto_compact_threshold("deepseek-v4-flash")
        # 远低于阈值不触发
        small = [{"role": "user", "content": "hi"}]
        assert not cp.should_auto_compact(small, "deepseek-v4-flash", "sess-t")
        # 超阈值触发（用长内容撑过阈值）
        big = [{"role": "user", "content": "字" * (threshold * 2)}]
        assert cp.should_auto_compact(big, "deepseek-v4-flash", "sess-t")

    def test_should_auto_compact_with_percent(self, monkeypatch):
        """context_compact_percent=80 时，超过 effective×80% 即触发（早于默认阈值）。"""
        monkeypatch.setattr(cp.settings, "context_auto_compact_enabled", True)
        monkeypatch.setattr(cp.settings, "context_compact_percent", 80)
        eff = tk.get_effective_window("deepseek-v4-flash")
        pct_threshold = int(eff * 0.8)
        # 刚好达到 80% 阈值 → 触发
        at = [{"role": "user", "content": "字" * pct_threshold}]
        assert cp.should_auto_compact(at, "deepseek-v4-flash", "sess-pct")
        # 低于 80% 阈值 → 不触发
        below = [{"role": "user", "content": "字" * (pct_threshold // 2)}]
        assert not cp.should_auto_compact(below, "deepseek-v4-flash", "sess-pct")
        monkeypatch.setattr(cp.settings, "context_compact_percent", None)

    def test_auto_compact_disabled(self, monkeypatch):
        monkeypatch.setattr(cp.settings, "context_auto_compact_enabled", False)
        big = [{"role": "user", "content": "字" * 1_000_000}]
        assert not cp.should_auto_compact(big, "deepseek-v4-flash", "sess-d")

    def test_auto_compact_blocked_skips(self, monkeypatch):
        monkeypatch.setattr(cp.settings, "context_auto_compact_enabled", True)
        monkeypatch.setattr(cp.settings, "context_compact_max_failures", 2)
        cp.reset_compact_failures("sess-b")
        cp.record_compact_failure("sess-b")
        cp.record_compact_failure("sess-b")
        big = [{"role": "user", "content": "字" * 1_000_000}]
        assert not cp.should_auto_compact(big, "deepseek-v4-flash", "sess-b")


# ---------------------------------------------------------------------------
# 7. 自动压缩失败熔断（async，mock 摘要模型）
# ---------------------------------------------------------------------------


class TestAutoCompactFlow:
    async def _fake_summary(self, messages, db, instructions=None, model_name=None):
        return "测试摘要：\n1. 用户请求解析文档"

    def test_auto_compact_success_flow(self, monkeypatch):
        monkeypatch.setattr(cp, "generate_compact_summary", self._fake_summary)
        monkeypatch.setattr(cp.settings, "context_auto_compact_enabled", True)
        monkeypatch.setattr(cp.settings, "context_compact_max_failures", 3)
        cp.reset_compact_failures("sess-c1")
        threshold = tk.get_auto_compact_threshold("deepseek-v4-flash")
        # 多轮对话（每轮 2000 字 × 200 轮），远超阈值；压缩后仅保留最近 3 轮
        msgs = []
        for i in range(200):
            msgs.append({"role": "user", "content": f"第{i}轮问题" + "字" * 2000})
            msgs.append({"role": "assistant", "content": f"第{i}轮回答" + "字" * 1500})
        assert cp.should_auto_compact(msgs, "deepseek-v4-flash", "sess-c1")
        result = run(cp.auto_compact_messages(msgs, None, "sess-c1", "deepseek-v4-flash"))
        assert result is not None
        assert "测试摘要" in result["summary"]
        assert result["compacted_messages"][0]["is_compact_summary"] is True
        assert result["token_after"] < result["token_before"]
        # 成功清零熔断
        assert not cp.auto_compact_blocked("sess-c1")

    def test_auto_compact_failure_counts(self, monkeypatch):
        async def boom(messages, db, instructions=None, model_name=None):
            raise RuntimeError("model down")

        monkeypatch.setattr(cp, "generate_compact_summary", boom)
        monkeypatch.setattr(cp.settings, "context_auto_compact_enabled", True)
        monkeypatch.setattr(cp.settings, "context_compact_max_failures", 3)
        cp.reset_compact_failures("sess-c2")
        threshold = tk.get_auto_compact_threshold("deepseek-v4-flash")
        msgs = [{"role": "user", "content": "字" * (threshold * 2)}]
        result = run(cp.auto_compact_messages(msgs, None, "sess-c2", "deepseek-v4-flash"))
        assert result is None  # 失败不阻塞，返回 None
        assert cp.record_compact_failure("sess-c2") == 2  # 第一次失败已计 1


# ---------------------------------------------------------------------------
# 6. 压缩前消息归档（方案 B：折叠展示 + 后台可回看）
# ---------------------------------------------------------------------------


class TestPreCompactArchive:
    def test_archive_and_load_roundtrip(self):
        """压缩前消息落盘归档，可原样读回。"""
        msgs = [
            {"role": "user", "content": "处理这个压缩包"},
            {"role": "assistant", "content": "好的，正在解压"},
        ]
        rel = cp.archive_pre_compact_messages("sess-arch-1", msgs, compacted_count=2)
        assert rel is not None
        assert rel.endswith("pre_compact_messages.json")
        # 落盘在 exports/_context/{session_id}/ 下
        from src.config import settings as _s
        from pathlib import Path
        path = Path(_s.context_dir) / "sess-arch-1" / "pre_compact_messages.json"
        assert path.exists()

        loaded = cp.load_archived_messages("sess-arch-1")
        assert loaded is not None
        assert loaded["compacted_count"] == 2
        assert [m["content"] for m in loaded["messages"]] == ["处理这个压缩包", "好的，正在解压"]

    def test_load_missing_returns_none(self):
        assert cp.load_archived_messages("sess-arch-nonexistent") is None

    def test_archive_overwrites_previous(self):
        """多次压缩覆盖写：保留最近一次压缩前的完整历史。"""
        cp.archive_pre_compact_messages("sess-arch-2", [{"role": "user", "content": "第一段"}], 1)
        cp.archive_pre_compact_messages("sess-arch-2", [{"role": "user", "content": "第二段"}], 1)
        loaded = cp.load_archived_messages("sess-arch-2")
        assert loaded["messages"] == [{"role": "user", "content": "第二段"}]

    def test_archive_io_failure_degrades(self, monkeypatch):
        """IO 失败静默返回 None，不中断压缩主流程。"""
        # data_dir 指向已存在文件 → 在其下创建 exports/_context 必然失败（NotADirectoryError）
        monkeypatch.setattr(cp.settings, "data_dir", os.path.abspath(__file__))
        rel = cp.archive_pre_compact_messages("sess-arch-3", [{"role": "user", "content": "x"}], 1)
        assert rel is None
