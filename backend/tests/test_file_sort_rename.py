"""file_sort_rename 回归测试。

覆盖：扩展名规则命中、magic bytes 嗅探、文本关键词归类、重名冲突 (1) 后缀、
非法字符清洗、dry_run 不落盘、LLM 建议注入。
"""

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from src.config import settings
from src.tools.file_sort_rename import (
    _dedupe,
    build_rename_plan,
    category_by_ext,
    category_by_text,
    classify_one,
    clean_filename,
    sniff_magic_type,
    title_from_text,
)


# ---------- 纯函数 ----------

def test_category_by_ext():
    assert category_by_ext(".pdf") == "文档"
    assert category_by_ext(".jpg") == "图片"
    assert category_by_ext(".xlsx") == "表格"
    assert category_by_ext(".zip") == "压缩包"
    assert category_by_ext(".unknown") is None


def test_sniff_magic_type(tmp_path):
    f = tmp_path / "fake.txt"
    f.write_bytes(b"%PDF-1.4 fake")
    assert sniff_magic_type(str(f)) == "pdf"
    g = tmp_path / "img.png"
    g.write_bytes(b"\x89PNG\r\n\x1a\n")
    assert sniff_magic_type(str(g)) == "png"


def test_category_by_text_contract(tmp_path):
    f = tmp_path / "doc.txt"
    f.write_text("采购合同\n甲方：XX公司\n乙方：YY公司", encoding="utf-8")
    assert category_by_text(str(f)) == "合同"


def test_classify_one_magic_overrides_ext(tmp_path):
    # 扩展名为 .txt 但内容是 PDF → magic 嗅探修正为 文档
    f = tmp_path / "disguised.txt"
    f.write_bytes(b"%PDF-1.4 really a pdf")
    assert classify_one(str(f), ".txt") == "文档"


def test_clean_filename():
    assert clean_filename('a/b\\c:d*e?f"g<h>i|') == "a_b_c_d_e_f_g_h_i_"
    assert clean_filename("   ") == "未命名"
    assert len(clean_filename("x" * 100)) <= 60


def test_dedupe_conflict():
    used = set()
    n1 = _dedupe("报告", ".pdf", used)
    n2 = _dedupe("报告", ".pdf", used)
    n3 = _dedupe("报告", ".pdf", used)
    assert n1 == "报告.pdf"
    assert n2 == "报告(1).pdf"
    assert n3 == "报告(2).pdf"


def test_build_rename_plan_content_title(tmp_path):
    f = tmp_path / "计划.txt"
    f.write_text("2026年度工作计划\n正文……", encoding="utf-8")
    files = [{"id": "f1", "rel_path": str(f), "ext": ".txt", "category": "文档"}]
    plan = build_rename_plan(files, rename_rule="content_title")
    assert plan[0]["rename_reason"] == "title"
    assert "2026年度工作计划" in plan[0]["new"]
    assert plan[0]["new"].endswith(".txt")


def test_build_rename_plan_keep_when_no_title(tmp_path):
    f = tmp_path / "report_2026.pdf"
    f.write_bytes(b"%PDF binary")
    files = [{"id": "f1", "rel_path": str(f), "ext": ".pdf", "category": "文档"}]
    plan = build_rename_plan(files, rename_rule="content_title")
    assert plan[0]["rename_reason"] == "keep"
    assert plan[0]["new"].endswith("report_2026.pdf")


def test_build_rename_plan_llm_suggestion():
    files = [{"id": "f1", "rel_path": "inbox/IMG_001.jpg", "ext": ".jpg", "category": "未分类"}]
    sugg = {"inbox/IMG_001.jpg": {"category": "图片", "suggested_name": "项目现场照片"}}
    plan = build_rename_plan(files, rename_rule="content_title", llm_suggestions=sugg)
    assert plan[0]["rename_reason"] == "llm"
    assert "项目现场照片" in plan[0]["new"]
    assert plan[0]["category"] == "未分类"  # category 由调用方先行写入


def test_title_from_text_docx_skip(tmp_path):
    # 二进制内容不解析标题（返回 None 不抛错）
    f = tmp_path / "bin.dat"
    f.write_bytes(b"\x00\x01\x02")
    assert title_from_text(str(f)) is None


# ---------- 工具入口（dry_run / 落盘） ----------

def test_file_sort_rename_dry_run_no_move(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path / "data"))
    from src.tools import _workspace as ws
    from src.tools.file_sort_rename import file_sort_rename

    # 构造 workspace：inbox/计划.txt + inbox/report_2026.pdf
    manifest = ws.create_workspace(source={"type": "path", "ref": "test"})
    job = manifest["job_id"]
    root = ws.workspace_root(job)
    (root / "inbox").mkdir(parents=True, exist_ok=True)
    txt = root / "inbox/计划.txt"
    txt.write_text("2026年度工作计划\n正文", encoding="utf-8")
    pdf = root / "inbox/report_2026.pdf"
    pdf.write_bytes(b"%PDF-1.4 fake")
    files = [
        ws.make_file_entry("inbox/计划.txt", txt.stat().st_size),
        ws.make_file_entry("inbox/report_2026.pdf", pdf.stat().st_size),
    ]
    ws.add_files(job, files)

    result = asyncio.run(file_sort_rename(job_id=job, dry_run=True, rename_rule="content_title"))
    assert result["executed"] is False
    assert len(result["preview"]) == 2
    # 未落盘：sorted/ 目录下无任何文件，inbox 原文件仍在，manifest 状态未变
    assert not any((root / "sorted").iterdir())
    assert (root / "inbox/计划.txt").exists()
    manifest_pre = ws.load_manifest(job)
    assert all(f.get("status") == ws.STATUS_UNPACKED for f in manifest_pre["files"])

    # 执行模式：文件移动到 sorted/{category}/
    result2 = asyncio.run(file_sort_rename(job_id=job, dry_run=False, rename_rule="content_title"))
    assert result2["executed"] is True
    assert result2["stats"]["moved"] >= 1
    assert (root / "sorted/文档/2026年度工作计划.txt").exists()
    manifest2 = ws.load_manifest(job)
    assert any(f.get("status") == ws.STATUS_SORTED for f in manifest2["files"])
    # 回归（2026-08-17 修复）：移动后 rel_path 必须同步为 sorted 路径，
    # 否则后续 batch_parse 按旧 inbox/ 路径找不到文件（「文件不存在」全失败）
    sorted_entries = [f for f in manifest2["files"] if f.get("status") == ws.STATUS_SORTED]
    assert sorted_entries, "应存在已分拣条目"
    for f in sorted_entries:
        assert f["rel_path"] == f["sorted_path"], (
            f"rel_path 未同步: rel_path={f['rel_path']!r} sorted_path={f['sorted_path']!r}"
        )
        assert (root / f["rel_path"]).exists(), f"rel_path 指向的文件不存在: {f['rel_path']}"
