from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, func

from src.deps import get_db
from src.auth.dependencies import require_admin
from src.db.models import User, Document, Task, AgentSession

router = APIRouter()


def _iso(value) -> Optional[str]:
    return value.isoformat() if value else None


@router.get("/overview")
async def admin_overview(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    """管理台概览统计：用户、文档、任务、Agent 会话总数。"""
    user_count = await db.scalar(select(func.count()).select_from(User))
    doc_count = await db.scalar(select(func.count()).select_from(Document))
    task_count = await db.scalar(select(func.count()).select_from(Task))
    session_count = await db.scalar(select(func.count()).select_from(AgentSession))
    active_user_count = await db.scalar(
        select(func.count()).select_from(User).where(User.is_active == True)
    )

    return {
        "success": True,
        "data": {
            "users": user_count or 0,
            "activeUsers": active_user_count or 0,
            "documents": doc_count or 0,
            "tasks": task_count or 0,
            "agentSessions": session_count or 0,
        },
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/filter-options")
async def admin_filter_options(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    """管理台：返回各维度筛选选项（仅 admin）。"""
    source_result = await db.execute(select(Document.source).distinct())
    sources = sorted([s for s in source_result.scalars().all() if s])

    file_type_result = await db.execute(select(Document.file_type).distinct())
    file_types = sorted([ft for ft in file_type_result.scalars().all() if ft])

    task_status_result = await db.execute(select(Task.status).distinct())
    task_statuses = sorted([st for st in task_status_result.scalars().all() if st])

    task_type_result = await db.execute(select(Task.type).distinct())
    task_types = sorted([t for t in task_type_result.scalars().all() if t])

    users_result = await db.execute(
        select(User.id, User.username).order_by(User.username)
    )
    users = [
        {"id": str(u.id), "username": u.username}
        for u in users_result.all()
    ]

    return {
        "success": True,
        "data": {
            "users": users,
            "sources": sources,
            "fileTypes": file_types,
            "taskStatuses": task_statuses,
            "taskTypes": task_types,
        },
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/documents")
async def admin_list_documents(
    search: Optional[str] = Query(None),
    file_type: Optional[str] = Query(None),
    source: Optional[str] = Query(None),
    is_parsed: Optional[bool] = Query(None),
    username: Optional[str] = Query(None),
    created_after: Optional[datetime] = Query(None),
    created_before: Optional[datetime] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    """管理台：查看所有用户文档（仅 admin）。"""
    stmt = select(Document).order_by(desc(Document.created_at))
    if file_type:
        stmt = stmt.where(Document.file_type == file_type)
    if source:
        stmt = stmt.where(Document.source == source)
    if is_parsed is not None:
        stmt = stmt.where(Document.is_parsed == is_parsed)
    if username:
        stmt = stmt.where(
            Document.user_id.in_(
                select(User.id).where(User.username.ilike(f"%{username}%"))
            )
        )
    if created_after:
        stmt = stmt.where(Document.created_at >= created_after)
    if created_before:
        stmt = stmt.where(Document.created_at <= created_before)
    if search:
        stmt = stmt.where(
            (Document.filename.ilike(f"%{search}%"))
            | (Document.user_id.in_(
                select(User.id).where(User.username.ilike(f"%{search}%"))
            ))
        )

    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    stmt = stmt.offset((page - 1) * limit).limit(limit)
    result = await db.execute(stmt)
    docs = result.scalars().all()

    user_ids = {d.user_id for d in docs if d.user_id}
    users = {}
    if user_ids:
        user_result = await db.execute(select(User).where(User.id.in_(user_ids)))
        users = {u.id: u for u in user_result.scalars().all()}

    return {
        "success": True,
        "data": {
            "items": [
                {
                    "id": d.id,
                    "filename": d.filename,
                    "fileType": d.file_type,
                    "fileSize": d.file_size,
                    "isParsed": d.is_parsed,
                    "isExtracted": d.is_extracted,
                    "source": d.source,
                    "userId": d.user_id,
                    "username": users[d.user_id].username if d.user_id in users else None,
                    "createdAt": _iso(d.created_at),
                    "updatedAt": _iso(d.updated_at),
                }
                for d in docs
            ],
            "total": total or 0,
            "page": page,
            "limit": limit,
        },
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/tasks")
async def admin_list_tasks(
    search: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    type: Optional[str] = Query(None),
    username: Optional[str] = Query(None),
    created_after: Optional[datetime] = Query(None),
    created_before: Optional[datetime] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    """管理台：查看所有用户任务（仅 admin）。"""
    stmt = select(Task).order_by(desc(Task.created_at))
    if status:
        stmt = stmt.where(Task.status == status)
    if type:
        stmt = stmt.where(Task.type == type)
    if username:
        stmt = stmt.where(
            Task.user_id.in_(
                select(User.id).where(User.username.ilike(f"%{username}%"))
            )
        )
    if created_after:
        stmt = stmt.where(Task.created_at >= created_after)
    if created_before:
        stmt = stmt.where(Task.created_at <= created_before)
    if search:
        stmt = stmt.where(
            (Task.user_id.in_(
                select(User.id).where(User.username.ilike(f"%{search}%"))
            ))
            | (Task.document_id.in_(
                select(Document.id).where(Document.filename.ilike(f"%{search}%"))
            ))
        )

    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    stmt = stmt.offset((page - 1) * limit).limit(limit)
    result = await db.execute(stmt)
    tasks = result.scalars().all()

    user_ids = {t.user_id for t in tasks if t.user_id}
    doc_ids = {t.document_id for t in tasks if t.document_id}
    users = {}
    docs = {}
    if user_ids:
        user_result = await db.execute(select(User).where(User.id.in_(user_ids)))
        users = {u.id: u for u in user_result.scalars().all()}
    if doc_ids:
        doc_result = await db.execute(select(Document).where(Document.id.in_(doc_ids)))
        docs = {d.id: d for d in doc_result.scalars().all()}

    return {
        "success": True,
        "data": {
            "items": [
                {
                    "id": t.id,
                    "type": t.type,
                    "status": t.status,
                    "progress": t.progress,
                    "userId": t.user_id,
                    "username": users[t.user_id].username if t.user_id in users else None,
                    "documentId": t.document_id,
                    "documentName": docs[t.document_id].filename if t.document_id in docs else None,
                    "modelUsed": t.model_used,
                    "errorMsg": t.error_msg,
                    "createdAt": _iso(t.created_at),
                }
                for t in tasks
            ],
            "total": total or 0,
            "page": page,
            "limit": limit,
        },
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/agent/sessions")
async def admin_list_agent_sessions(
    search: Optional[str] = Query(None),
    username: Optional[str] = Query(None),
    created_after: Optional[datetime] = Query(None),
    created_before: Optional[datetime] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    """管理台：查看所有用户 Agent 会话（仅 admin）。"""
    stmt = select(AgentSession).order_by(desc(AgentSession.updated_at))
    if username:
        stmt = stmt.where(
            AgentSession.user_id.in_(
                select(User.id).where(User.username.ilike(f"%{username}%"))
            )
        )
    if created_after:
        stmt = stmt.where(AgentSession.created_at >= created_after)
    if created_before:
        stmt = stmt.where(AgentSession.created_at <= created_before)
    if search:
        stmt = stmt.where(
            (AgentSession.title.ilike(f"%{search}%"))
            | (AgentSession.user_id.in_(
                select(User.id).where(User.username.ilike(f"%{search}%"))
            ))
        )

    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    stmt = stmt.offset((page - 1) * limit).limit(limit)
    result = await db.execute(stmt)
    sessions = result.scalars().all()

    user_ids = {s.user_id for s in sessions if s.user_id}
    users = {}
    if user_ids:
        user_result = await db.execute(select(User).where(User.id.in_(user_ids)))
        users = {u.id: u for u in user_result.scalars().all()}

    return {
        "success": True,
        "data": {
            "items": [
                {
                    "id": s.id,
                    "title": s.title,
                    "messageCount": len(s.messages) if isinstance(s.messages, list) else 0,
                    "userId": s.user_id,
                    "username": users[s.user_id].username if s.user_id in users else None,
                    "createdAt": _iso(s.created_at),
                    "updatedAt": _iso(s.updated_at),
                }
                for s in sessions
            ],
            "total": total or 0,
            "page": page,
            "limit": limit,
        },
        "timestamp": datetime.utcnow().isoformat(),
    }
