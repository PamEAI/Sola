"""pipeline_finalize.py — 批处理收尾汇总报告工具（辅助）。

汇总 manifest 生成 Markdown 报告（文件统计、分类分布、解析/提取成功率、失败清单），
经 export_file() 收敛到 exports_dir，自动出现在「生成文件」下载卡片。
"""

from pathlib import Path
from typing import Any, Optional

from src.tools import _workspace as ws
from src.tools._export import export_file


async def pipeline_finalize(
    job_id: Optional[str] = None,
    task_id: Optional[str] = None,
) -> dict[str, Any]:
    """生成批处理汇总报告（工具入口）。"""
    if task_id and not job_id:
        from src.db.engine import async_session_maker
        from src.db.models import Task

        async with async_session_maker() as db:
            t = await db.get(Task, task_id)
            if t and isinstance(t.stages, dict):
                job_id = t.stages.get("job_id") or job_id

    if not job_id:
        return {"error": "必须提供 job_id（或关联的 task_id）"}

    manifest = ws.load_manifest(job_id)
    stats = manifest.get("stats", {})
    files = manifest.get("files", [])

    lines = [
        f"# 批处理汇总报告（job {job_id[:8]}）",
        "",
        f"- 生成时间：{manifest.get('created_at', '')}",
        f"- 来源：{manifest.get('source', {})}",
        "",
        "## 统计",
        "",
        f"- 文件总数：{stats.get('total', 0)}",
        f"- 已解析：{stats.get('parsed', 0)}",
        f"- 已提取：{stats.get('extracted', 0)}",
        f"- 失败：{stats.get('failed', 0)}",
        f"- 扩展名分布：{stats.get('by_ext', {})}",
    ]
    if stats.get("by_category"):
        lines.append(f"- 类别分布：{stats['by_category']}")
    lines += ["", "## 文件清单", "", "| 状态 | 路径 | 模型 | 错误 |", "|---|---|---|---|"]
    for f in files:
        lines.append(
            f"| {f.get('status', '')} | {f.get('rel_path', '')} | "
            f"{f.get('model_used') or ''} | {f.get('error') or ''} |"
        )
    failed = [f for f in files if f.get("status") == ws.STATUS_FAILED]
    if failed:
        lines += ["", "## 失败清单", ""]
        for f in failed:
            lines.append(f"- `{f.get('rel_path')}`：{f.get('error')}")
            lines.append(f"  （可用 task_manage retry 仅重试失败文件）")
    lines += ["", f"执行历史：{manifest.get('history', [])}"]

    md_text = "\n".join(lines)
    out = ws.workspace_root(job_id) / "results" / "汇总报告.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md_text, encoding="utf-8")

    result = export_file(str(out), name=f"批处理汇总_{job_id[:8]}.md")
    result["job_id"] = job_id
    return result
