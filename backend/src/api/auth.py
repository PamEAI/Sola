from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from src.deps import get_db
from src.auth.security import verify_password, get_password_hash, create_access_token
from src.auth.dependencies import get_current_active_user
from src.db.models import User

router = APIRouter()


@router.post("/login")
async def login(data: dict = Body(...), db: AsyncSession = Depends(get_db)):
    username = data.get("username")
    password = data.get("password")

    result = await db.execute(select(User).where(User.username == username))
    user = result.scalar_one_or_none()

    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Incorrect username or password")

    access_token = create_access_token(data={"sub": user.id, "role": user.role})
    return {
        "success": True,
        "data": {
            "access_token": access_token,
            "token_type": "bearer",
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "role": user.role,
            },
        },
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.post("/register")
async def register(data: dict = Body(...), db: AsyncSession = Depends(get_db)):
    username = data.get("username")
    password = data.get("password")
    email = data.get("email")

    # Check existing user
    result = await db.execute(select(User).where(User.username == username))
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Username already registered")

    if email:
        result = await db.execute(select(User).where(User.email == email))
        if result.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="Email already registered")

    # First user becomes admin
    result = await db.execute(select(func.count(User.id)))
    is_first = result.scalar() == 0

    user = User(
        username=username,
        email=email,
        hashed_password=get_password_hash(password),
        role="admin" if is_first else "user",
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    access_token = create_access_token(data={"sub": user.id, "role": user.role})
    return {
        "success": True,
        "data": {
            "access_token": access_token,
            "token_type": "bearer",
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "role": user.role,
            },
        },
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/setup-status")
async def get_setup_status(db: AsyncSession = Depends(get_db)):
    """Return whether any user exists. Used by the frontend to decide
    whether to show the register page on first launch."""
    result = await db.execute(select(func.count(User.id)))
    count = result.scalar() or 0
    return {
        "success": True,
        "data": {"hasUsers": count > 0},
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/me")
async def get_me(current_user: User = Depends(get_current_active_user)):
    return {
        "success": True,
        "data": {
            "id": current_user.id,
            "username": current_user.username,
            "email": current_user.email,
            "role": current_user.role,
        },
        "timestamp": datetime.utcnow().isoformat(),
    }
