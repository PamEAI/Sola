"""Scheduled cleanup tasks for SoLa.

This module contains background tasks that run on a schedule, such as
removing old user data (chat attachments, documents, parse results,
extraction results, chat sessions, tasks and audit logs) after the
configured retention period.
"""

import asyncio
import logging
import os
from datetime import datetime, timedelta

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.db.engine import async_session_maker
from src.db.models import Document, AgentSession, Task, OperationLog

logger = logging.getLogger(__name__)


async def _delete_file_silently(path: str | None) -> None:
    """Delete a file on disk, logging any failure but never raising."""
    if not path:
        return
    try:
        if os.path.exists(path):
            os.remove(path)
            logger.info(f"Deleted file: {path}")
    except Exception as e:
        logger.warning(f"Failed to delete file {path}: {e}")


async def cleanup_old_agent_files(db: AsyncSession, cutoff: datetime) -> int:
    """Delete agent chat attachments older than the configured retention period.

    Returns the number of records deleted.
    """
    result = await db.execute(
        select(Document).where(
            Document.source == "agent_chat",
            Document.created_at < cutoff,
        )
    )
    docs = result.scalars().all()
    deleted_count = 0

    for doc in docs:
        await _delete_file_silently(doc.file_path)
        await db.delete(doc)
        deleted_count += 1

    return deleted_count


async def cleanup_old_documents(db: AsyncSession, cutoff: datetime) -> int:
    """Delete document-center files older than cutoff（文档中心 UI 已移除，保留数据兜底清理）。"""
    result = await db.execute(
        select(Document).where(
            Document.source == "document_center",
            Document.created_at < cutoff,
        )
    )
    docs = result.scalars().all()
    deleted_count = 0

    for doc in docs:
        await _delete_file_silently(doc.file_path)
        await db.delete(doc)
        deleted_count += 1

    return deleted_count


async def cleanup_old_workspaces() -> int:
    """Delete batch-pipeline workspaces older than workspace_retention_days（无 DB 记录，直接删目录）。"""
    import json

    root = os.path.join(settings.workspace_dir)
    if not os.path.isdir(root):
        return 0
    cutoff = datetime.utcnow() - timedelta(days=settings.workspace_retention_days)
    deleted = 0
    for name in os.listdir(root):
        job_dir = os.path.join(root, name)
        if not os.path.isdir(job_dir):
            continue
        try:
            with open(os.path.join(job_dir, "manifest.json"), encoding="utf-8") as f:
                created = json.load(f).get("created_at", "")
            if created and created < cutoff.isoformat():
                import shutil
                shutil.rmtree(job_dir, ignore_errors=True)
                deleted += 1
                logger.info(f"Deleted workspace: {name}")
        except Exception:
            continue
    return deleted


async def cleanup_old_agent_sessions(db: AsyncSession, cutoff: datetime) -> int:
    """Delete chat sessions and their messages older than cutoff."""
    result = await db.execute(
        delete(AgentSession).where(AgentSession.created_at < cutoff)
    )
    return result.rowcount or 0


async def cleanup_old_tasks(db: AsyncSession, cutoff: datetime) -> int:
    """Delete finished/failed task records older than cutoff."""
    result = await db.execute(
        delete(Task).where(
            Task.created_at < cutoff,
            Task.status.in_(["completed", "failed", "cancelled"]),
        )
    )
    return result.rowcount or 0


async def cleanup_old_audit_logs(db: AsyncSession, cutoff: datetime) -> int:
    """Delete operation audit logs older than cutoff."""
    result = await db.execute(
        delete(OperationLog).where(OperationLog.created_at < cutoff)
    )
    return result.rowcount or 0


async def run_all_cleanup_tasks() -> dict[str, int]:
    """Run all cleanup tasks once and return deletion counts."""
    retention_days = settings.data_retention_days
    cutoff = datetime.utcnow() - timedelta(days=retention_days)

    counts: dict[str, int] = {}
    async with async_session_maker() as db:
        try:
            counts["agent_files"] = await cleanup_old_agent_files(db, cutoff)
            counts["documents"] = await cleanup_old_documents(db, cutoff)
            counts["agent_sessions"] = await cleanup_old_agent_sessions(db, cutoff)
            counts["tasks"] = await cleanup_old_tasks(db, cutoff)
            counts["audit_logs"] = await cleanup_old_audit_logs(db, cutoff)
            await db.commit()
        except Exception:
            await db.rollback()
            raise

    counts["workspaces"] = await cleanup_old_workspaces()

    # 上下文管理：大工具结果落盘文件（exports/_context）按保留天数清理
    try:
        from src.context.large_result import cleanup_expired_context_files
        counts["context_files"] = cleanup_expired_context_files()
    except Exception as e:
        logger.warning(f"清理上下文落盘文件失败: {e}")
        counts["context_files"] = 0

    total = sum(counts.values())
    if total:
        logger.info(f"Cleanup completed: {counts}")
    return counts


async def run_cleanup_scheduler() -> None:
    """Run cleanup tasks every 24 hours.

    Executes immediately on startup, then sleeps for 24 hours between runs.
    """
    while True:
        try:
            await run_all_cleanup_tasks()
        except Exception as e:
            logger.exception(f"Scheduled cleanup failed: {e}")
        await asyncio.sleep(24 * 60 * 60)
