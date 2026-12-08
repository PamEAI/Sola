from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from src.deps import get_db
from src.auth.dependencies import require_admin, get_current_active_user
from src.auth.security import get_password_hash, verify_password
from src.db.models import User

router = APIRouter()


_ROLES = {"admin", "user"}


def _user_response(u: User) -> dict:
    return {
        "id": u.id,
        "username": u.username,
        "email": u.email,
        "role": u.role,
        "isActive": u.is_active,
        "createdAt": u.created_at.isoformat() if u.created_at else None,
    }


@router.get("")
async def list_users(
    page: int = 1,
    limit: int = 20,
    search: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    stmt = select(User)
    if search:
        stmt = stmt.where(
            (User.username.ilike(f"%{search}%")) | (User.email.ilike(f"%{search}%"))
        )
    stmt = stmt.order_by(User.created_at.desc())
    total_result = await db.execute(select(func.count()).select_from(stmt.subquery()))
    total = total_result.scalar() or 0

    stmt = stmt.offset((page - 1) * limit).limit(limit)
    result = await db.execute(stmt)
    users = result.scalars().all()

    return {
        "success": True,
        "data": {
            "items": [_user_response(u) for u in users],
            "total": total,
            "page": page,
            "limit": limit,
        },
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/{user_id}")
async def get_user(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    if current_user.id != user_id and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")

    user = await _get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    return {"success": True, "data": _user_response(user), "timestamp": datetime.utcnow().isoformat()}


@router.post("")
async def create_user(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    email = (data.get("email") or "").strip() or None
    role = data.get("role", "user")

    if not username:
        raise HTTPException(status_code=400, detail="用户名不能为空")
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="密码长度不能少于 6 位")
    if role not in _ROLES:
        raise HTTPException(status_code=400, detail=f"不支持的角色: {role}")

    existing = await _get_user_by_username(db, username)
    if existing:
        raise HTTPException(status_code=409, detail="用户名已存在")

    user = User(
        username=username,
        email=email,
        hashed_password=get_password_hash(password),
        role=role,
        is_active=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    return {"success": True, "data": _user_response(user), "timestamp": datetime.utcnow().isoformat()}


@router.put("/{user_id}")
async def update_user(
    user_id: str,
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    # Users can update themselves; admins can update anyone
    if current_user.id != user_id and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")

    user = await _get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Only admin can change role
    if "role" in data and current_user.role == "admin":
        new_role = data["role"]
        if new_role not in _ROLES:
            raise HTTPException(status_code=400, detail=f"不支持的角色: {new_role}")
        # Prevent removing the last admin
        if user.role == "admin" and new_role != "admin":
            await _ensure_not_last_admin(db, user)
        user.role = new_role

    if "email" in data:
        user.email = data["email"] or None

    if "isActive" in data and current_user.role == "admin":
        new_active = bool(data["isActive"])
        # Prevent disabling the last admin
        if user.is_active and not new_active and user.role == "admin":
            await _ensure_not_last_admin(db, user)
        user.is_active = new_active

    if "password" in data:
        password = data["password"]
        if len(password) < 6:
            raise HTTPException(status_code=400, detail="密码长度不能少于 6 位")
        # Non-admin users must provide their old password to change it
        if current_user.id == user_id and current_user.role != "admin":
            old_password = data.get("oldPassword")
            if not old_password or not verify_password(old_password, user.hashed_password):
                raise HTTPException(status_code=400, detail="原密码不正确")
        user.hashed_password = get_password_hash(password)

    await db.commit()
    return {"success": True, "data": _user_response(user), "timestamp": datetime.utcnow().isoformat()}


@router.post("/{user_id}/reset-password")
async def reset_password(
    user_id: str,
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    user = await _get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    password = data.get("password") or ""
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="密码长度不能少于 6 位")

    user.hashed_password = get_password_hash(password)
    await db.commit()
    return {"success": True, "data": {"id": user.id}, "timestamp": datetime.utcnow().isoformat()}


@router.post("/{user_id}/activate")
async def activate_user(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    user = await _get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.is_active = True
    await db.commit()
    return {"success": True, "data": _user_response(user), "timestamp": datetime.utcnow().isoformat()}


@router.post("/{user_id}/deactivate")
async def deactivate_user(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    user = await _get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.role == "admin":
        await _ensure_not_last_admin(db, user)

    user.is_active = False
    await db.commit()
    return {"success": True, "data": _user_response(user), "timestamp": datetime.utcnow().isoformat()}


@router.delete("/{user_id}")
async def delete_user(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    user = await _get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.role == "admin":
        await _ensure_not_last_admin(db, user)

    await db.delete(user)
    await db.commit()
    return {"success": True, "data": {"deleted": user_id}, "timestamp": datetime.utcnow().isoformat()}


async def _get_user_by_id(db: AsyncSession, user_id: str) -> User | None:
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


async def _get_user_by_username(db: AsyncSession, username: str) -> User | None:
    result = await db.execute(select(User).where(User.username == username))
    return result.scalar_one_or_none()


async def _ensure_not_last_admin(db: AsyncSession, user: User):
    """Raise 400 if the given user is the only remaining admin."""
    if user.role != "admin":
        return
    result = await db.execute(select(func.count()).where(User.role == "admin", User.is_active == True))
    admin_count = result.scalar() or 0
    if admin_count <= 1:
        raise HTTPException(status_code=400, detail="系统中必须保留至少一个管理员账号")
