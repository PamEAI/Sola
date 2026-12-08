"""task_manage.py — 任务管理工具（独立通用能力，同步轻量）。

action 分发：
- list   按状态/类型筛选任务列表
- status 单任务详情（含 manifest 摘要，若关联 job）
- retry  仅批处理作业：复用原 Task 记录重派（only_failed=true）
- cancel 仅 pending 任务可取消
"""

from typing import Any, Optional
from uuid import uuid4

from sqlalchemy import select

from src.tools import _workspace as ws

_BATCH_TYPES = {"batch_parse", "batch_extract", "archive_unpack"}


async def _get_task(db, task_id: str):
    from src.db.models import Task
    return await db.get(Task, task_id)


async def task_manage(
    action: str = "list",
    task_id: Optional[str] = None,
    status_filter: Optional[str] = None,
    type_filter: Optional[str] = None,
    user_id: Optional[str] = None,
) -> dict[str, Any]:
    """任务查询/重试/取消（工具入口）。"""
    from src.db.engine import async_session_maker
    from src.db.models import Task

    if action == "list":
        async with async_session_maker() as db:
            stmt = select(Task).order_by(Task.created_at.desc()).limit(20)
            if status_filter:
                stmt = stmt.where(Task.status == status_filter)
            if type_filter:
                stmt = stmt.where(Task.type == type_filter)
            tasks = (await db.execute(stmt)).scalars().all()
        return {
            "tasks": [
                {
                    "task_id": t.id, "type": t.type, "status": t.status,
                    "progress": t.progress,
                    "created_at": str(t.created_at) if t.created_at else None,
                    "finished_at": str(t.finished_at) if t.finished_at else None,
                    "error": t.error_msg,
                }
                for t in tasks
            ],
            "total": len(tasks),
        }

    if action == "status":
        if not task_id:
            return {"error": "status 需要 task_id"}
        async with async_session_maker() as db:
            t = await _get_task(db, task_id)
            if not t:
                return {"error": f"任务不存在: {task_id}"}
            detail: dict[str, Any] = {
                "task_id": t.id, "type": t.type, "status": t.status,
                "progress": t.progress, "error": t.error_msg,
                "stages": t.stages,
                "created_at": str(t.created_at) if t.created_at else None,
                "finished_at": str(t.finished_at) if t.finished_at else None,
            }
            job_id = (t.stages or {}).get("job_id") if isinstance(t.stages, dict) else None
        if job_id:
            try:
                detail["manifest_summary"] = ws.workspace_summary(job_id)
            except Exception:
                detail["manifest_note"] = "工作区已清理或不存在"
        return detail

    if action == "retry":
        if not task_id:
            return {"error": "retry 需要 task_id"}
        async with async_session_maker() as db:
            t = await _get_task(db, task_id)
            if not t:
                return {"error": f"任务不存在: {task_id}"}
            if t.type not in _BATCH_TYPES:
                return {"error": f"仅批处理作业支持 retry（{sorted(_BATCH_TYPES)}），当前类型 {t.type}"}
            if t.status not in ("failed", "completed"):
                return {"error": f"仅 failed/completed 任务可重试，当前状态 {t.status}"}
            job_id = (t.stages or {}).get("job_id") if isinstance(t.stages, dict) else None
            task_type = t.type
        if not job_id:
            return {"error": "任务缺少 job_id，无法重试"}
        # 复用原 Task 记录重派（only_failed=true）
        async with async_session_maker() as db:
            t = await _get_task(db, task_id)
            t.status = "pending"
            t.progress = 0
            t.error_msg = None
            t.finished_at = None
            t.started_at = None
            await db.commit()
        if task_type == "batch_parse":
            from src.workers.pipeline_tasks import batch_parse_task
            batch_parse_task.delay(task_id=task_id, job_id=job_id, only_failed=True, task_type="parse")
        elif task_type == "batch_extract":
            from src.workers.pipeline_tasks import batch_extract_task
            batch_extract_task.delay(task_id=task_id, job_id=job_id, fields=[], only_failed=True, task_type="extract")
        elif task_type == "archive_unpack":
            from src.workers.pipeline_tasks import unpack_archive_task
            unpack_archive_task.delay(task_id=task_id, job_id=job_id)
        return {"retried": True, "task_id": task_id, "job_id": job_id, "only_failed": True}

    if action == "cancel":
        if not task_id:
            return {"error": "cancel 需要 task_id"}
        async with async_session_maker() as db:
            t = await _get_task(db, task_id)
            if not t:
                return {"error": f"任务不存在: {task_id}"}
            if t.status != "pending":
                return {"error": f"仅 pending 任务可取消，当前状态 {t.status}"}
            t.status = "cancelled"
            await db.commit()
        return {"cancelled": True, "task_id": task_id}

    return {"error": f"未知 action: {action}（可选 list/status/retry/cancel）"}
