"""_batch_utils.py — 批处理工具的公共辅助。

wait_task()：轮询 Task 表直到任务完成/失败/超时，供批处理工具 wait=true 模式使用。
"""

import asyncio
import time
from typing import Any, Optional


async def wait_task(
    task_id: str,
    timeout: int = 1800,
    poll_interval: float = 1.0,
) -> dict[str, Any]:
    """轮询 Task 表直到任务结束。返回任务最终状态 dict。

    结束状态：completed / failed / cancelled；超时抛 TimeoutError。
    """
    from src.db.engine import async_session_maker
    from src.db.models import Task

    deadline = time.monotonic() + timeout
    last_status: Optional[str] = None
    while True:
        async with async_session_maker() as db:
            task = await db.get(Task, task_id)
        if not task:
            raise RuntimeError(f"任务不存在: {task_id}")
        if task.status == "completed":
            return {"status": "completed", "result_id": task.result_id, "model_used": task.model_used}
        if task.status == "failed":
            return {"status": "failed", "error_msg": task.error_msg, "stages": task.stages}
        if task.status == "cancelled":
            return {"status": "cancelled"}
        if time.monotonic() > deadline:
            raise TimeoutError(f"任务超时（>{timeout}s）: {task_id}")
        if task.status != last_status:
            last_status = task.status
        await asyncio.sleep(poll_interval)
