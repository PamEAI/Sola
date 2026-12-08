"""batch_parse.py — 批量解析工具（独立通用能力）。

对工作区（job_id）或文件列表中的大量文件批量解析：
规则解析器优先（PDF/DOCX/Excel 免费稳定），图片/扫描件走 vision 模型降级链；
单文件失败不阻塞整批，记入 manifest（failed 清单），可用 only_failed 重试。
结果写入 workspace/{job_id}/results/{file_id}.md（中间区），
最终交付物经 pipeline_finalize 汇总后 export_file() 进 exports（交付区）。
"""

import asyncio
from pathlib import Path
from typing import Any, Optional
from uuid import uuid4

from src.config import settings
from src.tools import _workspace as ws


def filter_files(
    manifest: dict[str, Any],
    file_filter: Optional[dict] = None,
    only_failed: bool = False,
    processed_status: str = ws.STATUS_PARSED,
) -> list[dict[str, Any]]:
    """按 filter/only_failed 过滤 manifest 文件。

    file_filter 示例: {"ext": ".pdf"} / {"category": "图片"} / {"status": "unpacked"}
    """
    files = manifest.get("files", [])
    if only_failed:
        return [f for f in files if f.get("status") == ws.STATUS_FAILED]
    if file_filter:
        for k, v in file_filter.items():
            files = [f for f in files if f.get(k) == v]
        return files
    # 默认：未处理且未跳过
    return [
        f for f in files
        if f.get("status") != processed_status and f.get("status") != ws.STATUS_SKIPPED
    ]


async def _resolve_input_paths(
    files: Optional[list[str]] = None,
    file_id: Optional[str] = None,
    user_id: Optional[str] = None,
) -> list[tuple[str, str]]:
    """解析独立入口输入为 [(绝对路径, 文件名)]。"""
    if file_id:
        from src.tools.archive_unpack import resolve_input
        p, name = await resolve_input(file_id=file_id, user_id=user_id)
        return [(p, name)]
    if files:
        result = []
        for f in files:
            p = Path(f).expanduser().resolve()
            if not p.exists():
                raise ValueError(f"文件不存在: {p}")
            result.append((str(p), p.name))
        return result
    raise ValueError("必须提供 job_id / files / file_id 之一")


async def batch_parse(
    job_id: Optional[str] = None,
    files: Optional[list[str]] = None,
    file_id: Optional[str] = None,
    file_filter: Optional[dict] = None,
    only_failed: bool = False,
    task_type: str = "parse",
    wait: bool = True,
    user_id: Optional[str] = None,
) -> dict[str, Any]:
    """批量解析（工具入口）。wait=true 同步等待结果；false 秒回 job_id/task_id。"""
    from src.db.engine import async_session_maker
    from src.db.models import Task
    from src.workers.pipeline_tasks import batch_parse_task

    # 1. 解析输入 → workspace
    if job_id:
        ws.load_manifest(job_id)
        source = {"type": "job", "ref": job_id}
    else:
        paths = await _resolve_input_paths(files=files, file_id=file_id, user_id=user_id)
        manifest = ws.create_workspace(source={"type": "files", "ref": [p for p, _ in paths]})
        job_id = manifest["job_id"]
        entries = [ws.make_file_entry(p, Path(p).stat().st_size) for p, _ in paths]
        if entries:
            ws.add_files(job_id, entries)

    # 2. Task 记录 + Celery
    task_id = str(uuid4())
    async with async_session_maker() as db:
        db.add(Task(
            id=task_id, user_id=user_id, type="batch_parse",
            status="pending", progress=0,
            stages={"step": "排队中", "job_id": job_id},
        ))
        await db.commit()
    batch_parse_task.delay(task_id=task_id, job_id=job_id, file_filter=file_filter, only_failed=only_failed, task_type=task_type)

    if not wait:
        return {"job_id": job_id, "task_id": task_id, "status": "pending"}

    # 3. 同步等待
    from src.tools._batch_utils import wait_task

    task = await wait_task(task_id, timeout=settings.batch_tool_timeout)
    manifest = ws.load_manifest(job_id)
    stats = manifest.get("stats", {})
    failed = [f for f in manifest.get("files", []) if f.get("status") == ws.STATUS_FAILED]
    return {
        "job_id": job_id,
        "task_id": task_id,
        "total": stats.get("total", 0),
        "succeeded": stats.get("parsed", 0),
        "failed": [{"id": f["id"], "name": f["rel_path"], "error": f.get("error")} for f in failed][:50],
        "manifest_summary": ws.workspace_summary(job_id),
    }
