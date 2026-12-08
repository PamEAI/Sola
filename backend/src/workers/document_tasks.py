"""Celery tasks for document processing (parse / extract).

These tasks run in the dedicated worker container. They use a synchronous
socket.io client to push progress/completion/failure events back to the
main backend process, which then forwards them to subscribed browsers.
"""

import json
import logging
import os
import time
from datetime import datetime
from typing import Optional, Tuple

import socketio
from asgiref.sync import async_to_sync

logger = logging.getLogger(__name__)

from src.workers.celery_app import app
from src.db.engine import async_session_maker, engine
from src.db.models import Document, Task

SOCKETIO_SERVER_URL = os.environ.get("SOCKETIO_SERVER_URL", "http://backend:9553")
PARSE_RESULTS_DIR = os.environ.get("PARSE_RESULTS_DIR", "/data/parse-results")
EXPORTS_DIR = os.environ.get("EXPORTS_DIR", "/data/exports")

os.makedirs(PARSE_RESULTS_DIR, exist_ok=True)
os.makedirs(EXPORTS_DIR, exist_ok=True)


def _get_sio():
    """Create a synchronous socket.io client connected to the main backend."""
    sio = socketio.Client(reconnection=False)
    try:
        sio.connect(SOCKETIO_SERVER_URL, wait_timeout=3)
    except Exception:
        # If backend is not reachable, events will be lost; tasks still complete.
        return None
    return sio


def _emit_task_event(task_id: str, event: str, payload: dict):
    sio = _get_sio()
    if not sio:
        return
    try:
        sio.emit(event, {"taskId": task_id, **payload}, room=task_id)
    except Exception as e:
        logger.debug(f"Failed to emit task event {event} for {task_id}: {e}")
    finally:
        try:
            sio.disconnect()
        except Exception as e:
            logger.debug(f"Failed to disconnect socket.io client for {task_id}: {e}")


async def _update_task_status(
    task_id: str,
    status: str,
    progress: int = 0,
    result_id: Optional[str] = None,
    error_msg: Optional[str] = None,
    stages: Optional[dict] = None,
):
    async with async_session_maker() as db:
        task = await db.get(Task, task_id)
        if not task:
            return
        task.status = status
        task.progress = progress
        if result_id:
            task.result_id = result_id
        if error_msg:
            task.error_msg = error_msg
        if stages:
            task.stages = stages
        now = datetime.utcnow()
        if status == "running" and not task.started_at:
            task.started_at = now
        if status in ("completed", "failed", "cancelled"):
            task.finished_at = now
        await db.commit()


async def _ensure_task_and_doc(task_id: str, user_id: str) -> Tuple[Optional[Task], Optional[Document]]:
    async with async_session_maker() as db:
        task = await db.get(Task, task_id)
        if not task:
            return None, None
        doc = await db.get(Document, task.document_id) if task.document_id else None
        return task, doc
