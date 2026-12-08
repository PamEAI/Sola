"""pipeline_tasks.py — 文档流水线批处理工具的 Celery 任务。

与 document_tasks.py 的区别：本模块服务「批处理通用工具」（archive_unpack /
batch_parse / batch_extract），结果写入 workspace + manifest（不写 parse_results /
extract_results 业务表），Task 记录用于进度推送与 task_manage 查询。

任务运行在 worker 容器；通过 Socket.IO 客户端推送进度到主后端再转发浏览器。
"""

import json
import logging
import os
from typing import Optional

from asgiref.sync import async_to_sync

from src.config import settings
from src.workers.celery_app import app
from src.db.engine import async_session_maker, engine
from src.db.models import Task
from src.workers.document_tasks import _update_task_status, _emit_task_event
from src.tools import _workspace as ws
from src.tools.archive_unpack import unpack_archive

logger = logging.getLogger(__name__)


# ---------- archive_unpack ----------

async def _run_unpack(
    task_id: str,
    job_id: str,
    source_file: Optional[str],
    password: Optional[str],
    recursive_depth: int,
) -> dict:
    await _update_task_status(task_id, "running", progress=10, stages={"step": "解压中"})

    manifest = ws.load_manifest(job_id)
    # 幂等重试：job_id 续用且已解压过（manifest 已有文件）→ 跳过，避免重复解压
    if manifest.get("files"):
        await _update_task_status(task_id, "completed", progress=100, stages={"step": "已解压（幂等跳过）", "job_id": job_id})
        _emit_task_event(task_id, "task:complete", {
            "progress": 100, "jobId": job_id, "total": len(manifest["files"]), "idempotent_skip": True,
        })
        return {"status": "completed", "job_id": job_id, "total": len(manifest["files"]), "idempotent_skip": True}

    # 组合入口（job_id 续用）时 source_file 为空，从 manifest.source.ref 恢复
    if not source_file:
        source_file = manifest.get("source", {}).get("ref")
    if not source_file:
        raise ValueError("缺少源文件路径（未提供 file_path/file_id，且 manifest 无 source.ref）")

    dest_dir = str(ws.workspace_root(job_id) / "inbox")
    result = unpack_archive(source_file, dest_dir, password=password, recursive_depth=recursive_depth)

    if result["need_password"]:
        await _update_task_status(
            task_id, "failed",
            error_msg="需要密码: 该压缩包已加密，请提供密码后重试",
            stages={"step": "等待密码"},
        )
        _emit_task_event(task_id, "task:failed", {"error": "need_password", "jobId": job_id})
        return {"status": "failed", "need_password": True, "job_id": job_id}

    # 登记 manifest（跳过危险扩展名的文件记 status=skipped）
    entries = [
        ws.make_file_entry(f"inbox/{p['path']}", p["size"])
        for p in result["extracted"]
    ]
    for s in result["skipped"]:
        entries.append(ws.make_file_entry(f"inbox/{s['path']}", 0))
    if entries:
        ws.add_files(job_id, entries)
    ws.append_history(
        job_id, ws.ACTION_UNPACK,
        f"解出 {len(result['extracted'])} 个文件，跳过 {len(result['skipped'])} 个",
    )

    await _update_task_status(task_id, "completed", progress=100, stages={"step": "解压完成"})
    _emit_task_event(task_id, "task:complete", {
        "progress": 100, "jobId": job_id,
        "total": len(entries), "skipped": len(result["skipped"]),
    })
    return {"status": "completed", "job_id": job_id, "total": len(entries)}


@app.task(bind=True, max_retries=1, time_limit=settings.batch_tool_timeout + 120)
def unpack_archive_task(
    self,
    task_id: str,
    job_id: str,
    source_file: Optional[str] = None,
    password: Optional[str] = None,
    recursive_depth: int = 1,
) -> dict:
    """解压压缩包到 workspace/inbox 并登记 manifest。"""
    try:
        return async_to_sync(_run_unpack)(task_id, job_id, source_file, password, recursive_depth)
    except Exception as exc:
        try:
            async_to_sync(_update_task_status)(
                task_id, "failed", error_msg=str(exc), stages={"step": "解压失败"}
            )
        except Exception:
            pass
        _emit_task_event(task_id, "task:failed", {"error": str(exc)})
        raise self.retry(exc=exc, countdown=10)
    finally:
        try:
            async_to_sync(engine.dispose)()
        except Exception as e:
            logger.debug(f"Failed to dispose engine: {e}")


# ---------- batch_parse / batch_extract ----------


async def _run_batch_parse(
    task_id: str,
    job_id: str,
    file_filter: Optional[dict],
    only_failed: bool,
    task_type: str,
) -> dict:
    import asyncio as _asyncio

    from src.tools.batch_parse import filter_files
    from src.tools._parsers import parse_file_with_fallback
    from src.tools._fallback import resolve_chain

    await _update_task_status(task_id, "running", progress=5, stages={"step": "批量解析中", "job_id": job_id})
    files = filter_files(ws.load_manifest(job_id), file_filter, only_failed, processed_status=ws.STATUS_PARSED)
    total = len(files)
    if total == 0:
        await _update_task_status(task_id, "completed", progress=100, stages={"step": "无待处理文件", "job_id": job_id})
        _emit_task_event(task_id, "task:complete", {"progress": 100, "jobId": job_id, "total": 0})
        return {"status": "completed", "total": 0}

    model_chain = await resolve_chain(task_type or "parse")
    succeeded = 0
    failed_list: list[dict] = []
    root = ws.workspace_root(job_id)

    for i, f in enumerate(files):
        path = ws.resolve_file_path(root, f)
        attempts = int(f.get("attempts", 0)) + 1
        if not path.exists():
            ws.update_file_status(job_id, f["id"], status=ws.STATUS_FAILED, error="文件不存在", attempts=attempts)
            failed_list.append({"id": f["id"], "name": f["rel_path"], "error": "文件不存在"})
        else:
            try:
                result = await _asyncio.wait_for(
                    parse_file_with_fallback(str(path), model_chain),
                    timeout=settings.batch_file_timeout,
                )
                if result.get("error") and not result.get("text"):
                    raise ValueError(result["error"])
                out = root / "results" / f"{f['id']}.md"
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(result.get("text", ""), encoding="utf-8")
                ws.update_file_status(
                    job_id, f["id"], status=ws.STATUS_PARSED,
                    model_used=result.get("model_used") or result.get("method"),
                    result_path=f"results/{f['id']}.md", attempts=attempts, error=None,
                )
                succeeded += 1
            except Exception as e:
                ws.update_file_status(job_id, f["id"], status=ws.STATUS_FAILED, error=str(e)[:500], attempts=attempts)
                failed_list.append({"id": f["id"], "name": f["rel_path"], "error": str(e)[:200]})
        progress = int(5 + 90 * (i + 1) / total)
        await _update_task_status(task_id, "running", progress=progress, stages={"step": f"解析中 {i+1}/{total}", "job_id": job_id})
        _emit_task_event(task_id, "task:progress", {"progress": progress, "message": f"{i+1}/{total}"})

    ws.append_history(job_id, ws.ACTION_PARSE, f"解析完成: {succeeded} 成功, {len(failed_list)} 失败")
    await _update_task_status(task_id, "completed", progress=100, stages={"step": "解析完成", "job_id": job_id})
    _emit_task_event(task_id, "task:complete", {
        "progress": 100, "jobId": job_id, "total": total,
        "succeeded": succeeded, "failed": len(failed_list),
    })
    return {"status": "completed", "total": total, "succeeded": succeeded, "failed": failed_list}


def _build_summary_xlsx(job_id: str) -> Optional[str]:
    """聚合提取结果为 xlsx（兼容别名，实现见 batch_extract.build_summary_xlsx）。"""
    from src.tools.batch_extract import build_summary_xlsx as _impl
    return _impl(job_id)


async def _run_batch_extract(
    task_id: str,
    job_id: str,
    fields: list,
    file_filter: Optional[dict],
    only_failed: bool,
    task_type: str,
) -> dict:
    import asyncio as _asyncio

    from src.tools.batch_extract import _extract_with_model_chain, build_summary_xlsx
    from src.tools.batch_parse import filter_files
    from src.tools._fallback import resolve_chain
    from src.tools._export import export_file

    await _update_task_status(task_id, "running", progress=5, stages={"step": "批量提取中", "job_id": job_id})
    files = filter_files(ws.load_manifest(job_id), file_filter, only_failed, processed_status=ws.STATUS_EXTRACTED)
    total = len(files)
    if total == 0:
        await _update_task_status(task_id, "completed", progress=100, stages={"step": "无待处理文件", "job_id": job_id})
        _emit_task_event(task_id, "task:complete", {"progress": 100, "jobId": job_id, "total": 0})
        return {"status": "completed", "total": 0}

    model_chain = await resolve_chain(task_type or "extract")
    succeeded = 0
    failed_list: list[dict] = []
    root = ws.workspace_root(job_id)

    for i, f in enumerate(files):
        path = ws.resolve_file_path(root, f)
        attempts = int(f.get("attempts", 0)) + 1
        if not path.exists():
            ws.update_file_status(job_id, f["id"], status=ws.STATUS_FAILED, error="文件不存在", attempts=attempts)
            failed_list.append({"id": f["id"], "name": f["rel_path"], "error": "文件不存在"})
        else:
            try:
                result = await _asyncio.wait_for(
                    _extract_with_model_chain(str(path), fields or [], model_chain),
                    timeout=settings.batch_file_timeout,
                )
                if "error" in result:
                    raise ValueError(result["error"])
                out = root / "results" / f"{f['id']}.json"
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(json.dumps(result.get("fields", {}), ensure_ascii=False, indent=2), encoding="utf-8")
                ws.update_file_status(
                    job_id, f["id"], status=ws.STATUS_EXTRACTED,
                    model_used=result.get("model_used"),
                    result_path=f"results/{f['id']}.json", attempts=attempts, error=None,
                )
                succeeded += 1
            except Exception as e:
                ws.update_file_status(job_id, f["id"], status=ws.STATUS_FAILED, error=str(e)[:500], attempts=attempts)
                failed_list.append({"id": f["id"], "name": f["rel_path"], "error": str(e)[:200]})
        progress = int(5 + 90 * (i + 1) / total)
        await _update_task_status(task_id, "running", progress=progress, stages={"step": f"提取中 {i+1}/{total}", "job_id": job_id})
        _emit_task_event(task_id, "task:progress", {"progress": progress, "message": f"{i+1}/{total}"})

    # 聚合 xlsx → export_file 交付
    aggregate = None
    summary_xlsx = _build_summary_xlsx(job_id)
    if summary_xlsx:
        aggregate = export_file(summary_xlsx, name=f"提取结果汇总_{job_id[:8]}.xlsx")

    ws.append_history(job_id, ws.ACTION_EXTRACT, f"提取完成: {succeeded} 成功, {len(failed_list)} 失败")
    stages: dict = {"step": "提取完成", "job_id": job_id}
    if aggregate and "file_path" in aggregate:
        stages["aggregate_file"] = aggregate["file_path"]
    await _update_task_status(task_id, "completed", progress=100, stages=stages)
    _emit_task_event(task_id, "task:complete", {
        "progress": 100, "jobId": job_id, "total": total,
        "succeeded": succeeded, "failed": len(failed_list),
        "summary_file": aggregate.get("file_path") if aggregate else None,
    })
    return {"status": "completed", "total": total, "succeeded": succeeded, "failed": failed_list, "summary_file": aggregate}


@app.task(bind=True, max_retries=1, time_limit=settings.batch_tool_timeout + 120)
def batch_parse_task(self, task_id: str, job_id: str, file_filter: Optional[dict] = None, only_failed: bool = False, task_type: str = "parse") -> dict:
    """批量解析任务。"""
    try:
        return async_to_sync(_run_batch_parse)(task_id, job_id, file_filter, only_failed, task_type)
    except Exception as exc:
        try:
            async_to_sync(_update_task_status)(task_id, "failed", error_msg=str(exc), stages={"step": "批量解析失败"})
        except Exception:
            pass
        _emit_task_event(task_id, "task:failed", {"error": str(exc)})
        raise self.retry(exc=exc, countdown=10)
    finally:
        try:
            async_to_sync(engine.dispose)()
        except Exception as e:
            logger.debug(f"Failed to dispose engine: {e}")


@app.task(bind=True, max_retries=1, time_limit=settings.batch_tool_timeout + 120)
def batch_extract_task(self, task_id: str, job_id: str, fields: Optional[list] = None, file_filter: Optional[dict] = None, only_failed: bool = False, task_type: str = "extract") -> dict:
    """批量提取任务。"""
    try:
        return async_to_sync(_run_batch_extract)(task_id, job_id, fields or [], file_filter, only_failed, task_type)
    except Exception as exc:
        try:
            async_to_sync(_update_task_status)(task_id, "failed", error_msg=str(exc), stages={"step": "批量提取失败"})
        except Exception:
            pass
        _emit_task_event(task_id, "task:failed", {"error": str(exc)})
        raise self.retry(exc=exc, countdown=10)
    finally:
        try:
            async_to_sync(engine.dispose)()
        except Exception as e:
            logger.debug(f"Failed to dispose engine: {e}")
