"""
text_diff.py — 文本/文档对比工具
支持纯文本逐行对比与 HTML 并排视图输出。
零外部依赖，仅使用标准库 difflib。
"""

import difflib
import json
import os
import uuid
from pathlib import Path

from src.config import settings


def text_diff(
    text_a: str,
    text_b: str,
    label_a: str = "原文",
    label_b: str = "修改后",
    output_format: str = "html",
    context_lines: int = 3,
    **kwargs,
) -> str:
    """
    对比两段文本并生成差异报告。

    Args:
        text_a: 原始文本
        text_b: 对比文本
        label_a: 原始文本标签
        label_b: 对比文本标签
        output_format: 输出格式 — "html"（并排视图）或 "text"（unified diff）
        context_lines: 上下文行数（text 模式）

    Returns:
        差异报告（HTML 或纯文本）及统计信息
    """
    if not text_a and not text_b:
        return json.dumps({"error": "两段文本均为空"}, ensure_ascii=False)

    lines_a = text_a.splitlines(keepends=True)
    lines_b = text_b.splitlines(keepends=True)

    # 统计信息
    diff_ops = list(difflib.SequenceMatcher(None, lines_a, lines_b).get_opcodes())
    added = sum(1 for op, *_ in diff_ops if op == "insert")
    deleted = sum(1 for op, *_ in diff_ops if op == "delete")
    replaced = sum(1 for op, *_ in diff_ops if op == "replace")
    unchanged = sum(1 for op, *_ in diff_ops if op == "equal")

    stats = {
        "added_lines": added,
        "deleted_lines": deleted,
        "replaced_blocks": replaced,
        "unchanged_blocks": unchanged,
        "total_changes": added + deleted + replaced,
    }

    if output_format == "text":
        diff_text = difflib.unified_diff(
            lines_a,
            lines_b,
            fromfile=label_a,
            tofile=label_b,
            n=context_lines,
            lineterm="",
        )
        content = "\n".join(diff_text)
        return json.dumps(
            {"format": "text", "stats": stats, "content": content},
            ensure_ascii=False,
        )

    # HTML 并排视图
    differ = difflib.HtmlDiff(tabsize=4, wrapcolumn=80)
    html_table = differ.make_table(
        lines_a, lines_b, fromdesc=label_a, todesc=label_b, context=True, numlines=5
    )

    html = f"""<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="UTF-8">
<title>文档对比</title>
<style>
  body {{ font-family: "PingFang SC", "Microsoft YaHei", sans-serif; margin: 20px; background: #f8fafc; }}
  h2 {{ color: #111827; }}
  .stats {{ background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; padding: 12px 16px;
            margin-bottom: 16px; display: flex; gap: 24px; font-size: 14px; }}
  .stats span {{ font-weight: 600; color: #00B6A1; }}
  table.diff {{ border-collapse: collapse; width: 100%; font-size: 13px; }}
  table.diff th {{ background: #f1f5f9; padding: 6px 8px; text-align: left; border: 1px solid #e5e7eb; }}
  table.diff td {{ padding: 4px 8px; border: 1px solid #e5e7eb; vertical-align: top; white-space: pre-wrap; word-break: break-all; }}
  .diff_add {{ background: #ecfdf5; }}
  .diff_sub {{ background: #fef2f2; }}
  .diff_chg {{ background: #fffbeb; }}
  .diff_header {{ background: #e0f2fe; font-weight: 600; }}
  td.diff_next {{ display: none; }}
</style>
</head>
<body>
<h2>文档对比结果</h2>
<div class="stats">
  <div>新增 <span>{stats['added_lines']}</span> 行</div>
  <div>删除 <span>{stats['deleted_lines']}</span> 行</div>
  <div>修改 <span>{stats['replaced_blocks']}</span> 处</div>
  <div>未变 <span>{stats['unchanged_blocks']}</span> 处</div>
</div>
{html_table}
</body>
</html>"""

    exports_dir = settings.exports_dir
    os.makedirs(exports_dir, exist_ok=True)
    filename = f"diff_{uuid.uuid4().hex[:8]}.html"
    file_path = os.path.join(exports_dir, filename)
    Path(file_path).write_text(html, encoding="utf-8")

    return json.dumps(
        {
            "format": "html",
            "stats": stats,
            "file_path": file_path,
            "summary": f"共 {stats['total_changes']} 处变更：新增 {stats['added_lines']} 行，"
            f"删除 {stats['deleted_lines']} 行，修改 {stats['replaced_blocks']} 处",
        },
        ensure_ascii=False,
    )
