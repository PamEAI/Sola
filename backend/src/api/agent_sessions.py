from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from src.deps import get_db
from src.auth.dependencies import get_current_active_user
from src.db.models import AgentSession, User

router = APIRouter()


def _session_response(session: AgentSession) -> dict:
    return {
        "id": session.id,
        "title": session.title,
        "messages": session.messages,
        "createdAt": session.created_at.isoformat() if session.created_at else None,
        "updatedAt": session.updated_at.isoformat() if session.updated_at else None,
    }


@router.get("")
async def list_sessions(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    result = await db.execute(
        select(AgentSession)
        .where(AgentSession.user_id == current_user.id)
        .order_by(desc(AgentSession.updated_at))
    )
    sessions = result.scalars().all()
    return {
        "success": True,
        "data": [_session_response(s) for s in sessions],
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.post("")
async def create_session(
    data: dict = Body(default={}),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    session = AgentSession(
        user_id=current_user.id,
        title=data.get("title", "新对话"),
        messages=data.get("messages", []),
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return {
        "success": True,
        "data": _session_response(session),
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/{session_id}")
async def get_session(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    session = await _get_user_session(db, session_id, current_user.id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return {
        "success": True,
        "data": _session_response(session),
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/{session_id}/artifacts")
async def session_artifacts(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """聚合会话全部「生成文件」产物（SOLA's Computer Tab5 数据源）。

    从 agent_sessions.messages 中所有 tool_result 事件的 generated_files 字段
    聚合去重，返回 [{name, url, size, type}] 下载列表（url 指向 /api/v2/exports/...）。
    """
    session = await _get_user_session(db, session_id, current_user.id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    artifacts: list[dict] = []
    seen: set[str] = set()
    for msg in session.messages or []:
        if not isinstance(msg, dict):
            continue
        for gf in msg.get("generated_files") or []:
            if not isinstance(gf, dict):
                continue
            key = gf.get("url") or gf.get("name") or ""
            if key and key not in seen:
                seen.add(key)
                artifacts.append(gf)
    return {
        "success": True,
        "data": artifacts,
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.put("/{session_id}")
async def update_session(
    session_id: str,
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    session = await _get_user_session(db, session_id, current_user.id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if "title" in data:
        session.title = data["title"]
    if "messages" in data:
        session.messages = data["messages"]

    await db.commit()
    await db.refresh(session)
    return {
        "success": True,
        "data": _session_response(session),
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.delete("/{session_id}")
async def delete_session(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    session = await _get_user_session(db, session_id, current_user.id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    await db.delete(session)
    await db.commit()
    return {
        "success": True,
        "data": {"deleted": session_id},
        "timestamp": datetime.utcnow().isoformat(),
    }


async def _get_user_session(db: AsyncSession, session_id: str, user_id: str) -> AgentSession | None:
    result = await db.execute(
        select(AgentSession).where(AgentSession.id == session_id, AgentSession.user_id == user_id)
    )
    return result.scalar_one_or_none()
