from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Query, Body
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, func

from src.deps import get_db
from src.auth.dependencies import get_current_active_user
from src.db.models import Task, Document, User

router = APIRouter()


@router.get("")
async def list_tasks(
    status: Optional[str] = Query(None),
    type: Optional[str] = Query(None),
    document_id: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    stmt = select(Task).where(Task.user_id == current_user.id).order_by(desc(Task.created_at))
    if status:
        stmt = stmt.where(Task.status == status)
    if type:
        stmt = stmt.where(Task.type == type)
    if document_id:
        stmt = stmt.where(Task.document_id == document_id)

    total_result = await db.execute(select(func.count()).select_from(stmt.subquery()))
    total = total_result.scalar()

    stmt = stmt.offset((page - 1) * limit).limit(limit)
    result = await db.execute(stmt)
    tasks = result.scalars().all()

    document_ids = [t.document_id for t in tasks if t.document_id]
    docs = {}
    if document_ids:
        docs_result = await db.execute(select(Document).where(Document.id.in_(document_ids)))
        docs = {d.id: d for d in docs_result.scalars().all()}

    return {
        "success": True,
        "data": {
            "items": [
                {
                    "id": t.id,
                    "type": t.type,
                    "status": t.status,
                    "progress": t.progress,
                    "documentId": t.document_id,
                    "document": {
                        "id": docs[t.document_id].id,
                        "filename": docs[t.document_id].filename,
                    } if t.document_id and t.document_id in docs else None,
                    "resultId": t.result_id,
                    "stages": t.stages,
                    "errorMsg": t.error_msg,
                    "createdAt": t.created_at.isoformat(),
                }
                for t in tasks
            ],
            "total": total,
            "page": page,
            "limit": limit,
        },
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/{task_id}")
async def get_task(task_id: str, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    result = await db.execute(select(Task).where(Task.id == task_id, Task.user_id == current_user.id))
    task = result.scalar_one_or_none()
    if not task:
        return {"success": False, "error": {"message": "Task not found"}, "timestamp": datetime.utcnow().isoformat()}

    doc = None
    if task.document_id:
        doc_result = await db.execute(select(Document).where(Document.id == task.document_id))
        doc = doc_result.scalar_one_or_none()

    return {
        "success": True,
        "data": {
            "id": task.id,
            "type": task.type,
            "status": task.status,
            "progress": task.progress,
            "stages": task.stages,
            "errorMsg": task.error_msg,
            "resultId": task.result_id,
            "documentId": task.document_id,
            "document": {
                "id": doc.id,
                "filename": doc.filename,
            } if doc else None,
            "createdAt": task.created_at.isoformat(),
        },
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.post("")
async def create_task(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Create a processing task and enqueue it to Celery."""
    task_type = data.get("type")
    document_id = data.get("documentId")
    template_id = data.get("templateId")
    stages = data.get("stages", {})

    if task_type not in {"parse", "extract"}:
        return {"success": False, "error": {"message": "Unsupported task type"}, "timestamp": datetime.utcnow().isoformat()}

    if document_id:
        doc = await db.get(Document, document_id)
        if not doc or doc.user_id != current_user.id:
            return {"success": False, "error": {"message": "Document not found"}, "timestamp": datetime.utcnow().isoformat()}

    task = Task(
        user_id=current_user.id,
        type=task_type,
        status="pending",
        progress=0,
        document_id=document_id,
        template_id=template_id,
        stages=stages,
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)

    # Delay the appropriate Celery task
    try:
        if task_type == "parse":
            from src.workers.document_tasks import parse_document_task
            parse_document_task.delay(task.id, current_user.id)
        elif task_type == "extract":
            from src.workers.document_tasks import extract_document_task
            extract_document_task.delay(task.id, current_user.id)
    except Exception as e:
        task.status = "failed"
        task.error_msg = f"Failed to enqueue: {e}"
        await db.commit()
        return {"success": False, "error": {"message": task.error_msg}, "timestamp": datetime.utcnow().isoformat()}

    return {
        "success": True,
        "data": {"id": task.id, "type": task.type, "status": task.status},
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.delete("/{task_id}")
async def cancel_task(task_id: str, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    """取消/删除任务。"""
    result = await db.execute(select(Task).where(Task.id == task_id, Task.user_id == current_user.id))
    task = result.scalar_one_or_none()
    if not task:
        return {"success": False, "error": {"message": "Task not found"}, "timestamp": datetime.utcnow().isoformat()}

    task.status = "cancelled"
    await db.commit()
    return {"success": True, "data": {"cancelled": task_id}, "timestamp": datetime.utcnow().isoformat()}


@router.post("/{task_id}/retry")
async def retry_task(task_id: str, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    """重试失败或已完成的任务。"""
    result = await db.execute(select(Task).where(Task.id == task_id, Task.user_id == current_user.id))
    task = result.scalar_one_or_none()
    if not task:
        return {"success": False, "error": {"message": "Task not found"}, "timestamp": datetime.utcnow().isoformat()}

    task.status = "pending"
    task.progress = 0
    task.error_msg = None
    task.finished_at = None
    await db.commit()

    try:
        if task.type == "parse":
            from src.workers.document_tasks import parse_document_task
            parse_document_task.delay(task.id, current_user.id)
        elif task.type == "extract":
            from src.workers.document_tasks import extract_document_task
            extract_document_task.delay(task.id, current_user.id)
    except Exception as e:
        task.status = "failed"
        task.error_msg = f"Failed to enqueue: {e}"
        await db.commit()
        return {"success": False, "error": {"message": task.error_msg}, "timestamp": datetime.utcnow().isoformat()}

    return {"success": True, "data": {"retried": task_id}, "timestamp": datetime.utcnow().isoformat()}
