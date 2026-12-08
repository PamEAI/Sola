"""batch_parse / batch_extract 回归测试。

覆盖：filter_files 过滤逻辑、规则解析器（txt）、模型降级链（mock）、
聚合 xlsx 生成。DB/Celery 相关（任务提交与轮询）需部署环境验证。
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from src.tools import _workspace as ws
from src.tools._parsers import parse_file_rule_based, parse_file_with_fallback
from src.tools.batch_parse import filter_files
from src.tools.batch_extract import build_summary_xlsx


# ---------- resolve_file_path（旧 manifest 回退） ----------

def test_resolve_file_path_rel_path_priority(tmp_path, monkeypatch):
    """rel_path 存在时优先使用 rel_path（正常路径）。"""
    monkeypatch.setattr(__import__("src.config", fromlist=["settings"]).settings, "data_dir", str(tmp_path / "data"))
    m = ws.create_workspace(source={"type": "test", "ref": "x"})
    job = m["job_id"]
    root = ws.workspace_root(job)
    (root / "inbox").mkdir(parents=True, exist_ok=True)
    f = root / "inbox/a.md"
    f.write_text("hello", encoding="utf-8")
    entry = {"rel_path": "inbox/a.md", "sorted_path": "sorted/文档/a.md"}
    assert ws.resolve_file_path(root, entry) == f


def test_resolve_file_path_fallback_sorted_path(tmp_path, monkeypatch):
    """2026-08-17 回归：旧版 file_sort_rename 只写 sorted_path 未同步 rel_path
    （rel_path 指向的 inbox 文件已被移走）时，必须回退到 sorted_path，
    否则 batch_parse 全部报「文件不存在」。
    """
    monkeypatch.setattr(__import__("src.config", fromlist=["settings"]).settings, "data_dir", str(tmp_path / "data"))
    m = ws.create_workspace(source={"type": "test", "ref": "x"})
    job = m["job_id"]
    root = ws.workspace_root(job)
    (root / "sorted/文档").mkdir(parents=True, exist_ok=True)
    f = root / "sorted/文档/SoLa Agent 工具配置说明.md"
    f.write_text("# 工具配置", encoding="utf-8")
    # 旧 manifest 形态：rel_path 指向已不存在的 inbox，sorted_path 指向真实文件
    entry = {"rel_path": "inbox/founction/Agent工具配置说明.md", "sorted_path": "sorted/文档/SoLa Agent 工具配置说明.md"}
    assert ws.resolve_file_path(root, entry) == f


def test_resolve_file_path_neither_exists(tmp_path, monkeypatch):
    monkeypatch.setattr(__import__("src.config", fromlist=["settings"]).settings, "data_dir", str(tmp_path / "data"))
    m = ws.create_workspace(source={"type": "test", "ref": "x"})
    job = m["job_id"]
    root = ws.workspace_root(job)
    entry = {"rel_path": "inbox/missing.md"}
    p = ws.resolve_file_path(root, entry)
    assert not p.exists()  # 由调用方统一报「文件不存在」


# ---------- filter_files ----------

def _mk_manifest(files):
    m = ws.create_workspace(source={"type": "test", "ref": "x"})
    ws.add_files(m["job_id"], files)
    return ws.load_manifest(m["job_id"])


def test_filter_default_skips_processed_and_skipped():
    files = [
        ws.make_file_entry("a.pdf", 10),
        ws.make_file_entry("b.pdf", 10),
        ws.make_file_entry("c.exe", 10),
    ]
    m = _mk_manifest(files)
    ws.update_file_status(m["job_id"], files[1]["id"], status=ws.STATUS_PARSED)
    ws.update_file_status(m["job_id"], files[2]["id"], status=ws.STATUS_SKIPPED)
    out = filter_files(ws.load_manifest(m["job_id"]), processed_status=ws.STATUS_PARSED)
    assert [f["rel_path"] for f in out] == ["a.pdf"]


def test_filter_by_ext():
    files = [ws.make_file_entry("a.pdf", 10), ws.make_file_entry("b.png", 10)]
    m = _mk_manifest(files)
    out = filter_files(ws.load_manifest(m["job_id"]), file_filter={"ext": ".pdf"})
    assert len(out) == 1 and out[0]["rel_path"] == "a.pdf"


def test_filter_only_failed():
    files = [ws.make_file_entry("a.pdf", 10), ws.make_file_entry("b.pdf", 10)]
    m = _mk_manifest(files)
    ws.update_file_status(m["job_id"], files[0]["id"], status=ws.STATUS_FAILED, error="boom")
    out = filter_files(ws.load_manifest(m["job_id"]), only_failed=True)
    assert len(out) == 1 and out[0]["error"] == "boom"


# ---------- 规则解析器 ----------

def test_parse_rule_based_txt(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("hello 世界", encoding="utf-8")
    r = parse_file_rule_based(str(f))
    assert r["text"] == "hello 世界"
    assert r["method"] == "text"


def test_parse_rule_based_unsupported(tmp_path):
    f = tmp_path / "a.weird"
    f.write_bytes(b"x")
    r = parse_file_rule_based(str(f))
    assert "error" in r and r["method"] == "unknown"


def test_parse_with_fallback_txt_no_model(tmp_path):
    f = tmp_path / "b.txt"
    f.write_text("纯文本", encoding="utf-8")
    r = pytest_anyio_run(parse_file_with_fallback(str(f), model_chain=[]))
    assert r["text"] == "纯文本"


def test_parse_with_fallback_image_uses_chain(tmp_path):
    # 图片走视觉链：主模型失败 → 备用模型成功
    f = tmp_path / "img.png"
    f.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 100)

    class _FailModel:
        model_name = "fail-model"
        async def ainvoke(self, msgs):
            raise RuntimeError("model down")

    class _GoodModel:
        model_name = "good-model"
        async def ainvoke(self, msgs):
            return type("R", (), {"content": "图片里的文字：合同金额 100 万"})()

    r = pytest_anyio_run(parse_file_with_fallback(str(f), model_chain=[_FailModel(), _GoodModel()]))
    assert "合同金额" in r["text"]
    assert r["model_used"] == "good-model"


# ---------- 聚合 xlsx ----------

def test_build_summary_xlsx(tmp_path, monkeypatch):
    monkeypatch.setattr(__import__("src.config", fromlist=["settings"]).settings, "data_dir", str(tmp_path / "data"))
    files = [ws.make_file_entry("a.pdf", 10), ws.make_file_entry("b.pdf", 10)]
    m = ws.create_workspace(source={"type": "test", "ref": "x"})
    job = m["job_id"]
    ws.add_files(job, files)
    root = ws.workspace_root(job)
    # 模拟两个提取结果
    for f, data in zip(files, [{"合同编号": "A001", "金额": "100"}, {"合同编号": "B002"}]):
        out = root / "results" / f"{f['id']}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        ws.update_file_status(job, f["id"], status=ws.STATUS_EXTRACTED, result_path=f"results/{f['id']}.json")

    xlsx = build_summary_xlsx(job)
    assert xlsx and Path(xlsx).exists()
    import openpyxl
    wb = openpyxl.load_workbook(xlsx)
    sheet = wb.active
    rows = list(sheet.values)
    assert rows[0][0] == "文件"  # 表头
    assert len(rows) == 3  # 表头 + 2 行
    # 列包含 合同编号
    headers = [str(h) for h in rows[0]]
    assert "合同编号" in headers


# 简单 anyio 运行器（避免依赖 pytest-asyncio）
import asyncio


def pytest_anyio_run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)
