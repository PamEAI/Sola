from datetime import datetime
from fastapi import APIRouter, Depends, Body
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from src.deps import get_db
from src.auth.dependencies import get_current_active_user, require_admin
from src.auth.api_key_encryption import decrypt_api_key, is_encrypted
from src.db.models import SystemConfig, User, AvailableModel
from src.cache.redis_cache import cache_get, cache_set, cache_delete_pattern
from src.models.providers import clear_model_pool, _is_private_url
import logging

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("")
async def get_system_config(db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    cache_key = "system_config"
    cached = await cache_get(cache_key)
    if cached:
        return {
            "success": True,
            "data": cached,
            "timestamp": datetime.utcnow().isoformat(),
        }

    result = await db.execute(select(SystemConfig))
    configs = {c.key: c.value for c in result.scalars().all()}
    data = {
        "systemName": configs.get("system_name", "SoLa"),
        "systemPrompt": configs.get("system_prompt", "") or configs.get("agent_prompt", ""),
        "maxTokens": int(configs.get("max_tokens", "4096")),
        "temperature": float(configs.get("default_temperature", "0.7")),
        "theme": configs.get("theme", "light"),
        "language": configs.get("language", "zh-CN"),
        "ollamaHost": configs.get("ollama_host", "http://localhost:11434"),
        "defaultChatModel": configs.get("default_chat_model", ""),
    }
    await cache_set(cache_key, data, expire=300)
    return {
        "success": True,
        "data": data,
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.put("")
async def update_system_config(data: dict = Body(...), db: AsyncSession = Depends(get_db), _: User = Depends(require_admin)):
    for key, val in data.items():
        result = await db.execute(select(SystemConfig).where(SystemConfig.key == key))
        config = result.scalar_one_or_none()
        if config:
            config.value = str(val)
        else:
            config = SystemConfig(key=key, value=str(val))
            db.add(config)
    await db.commit()
    # Invalidate cache
    await cache_delete_pattern("system_config")
    await cache_delete_pattern("route_config:*")
    # If LLM endpoint or default chat model changed, clear the in-memory model pool
    if any(k in data for k in ("ollama_host", "default_chat_model")):
        clear_model_pool()
    return {"success": True, "data": {"updated": len(data)}, "timestamp": datetime.utcnow().isoformat()}


@router.get("/status")
async def get_system_status(db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    """系统状态，探测默认 LLM 端点连通性。支持任意 OpenAI-compatible 端点。"""
    import asyncio
    import httpx
    import os

    result = await db.execute(
        select(SystemConfig).where(SystemConfig.key.in_(["ollama_host", "default_chat_model"]))
    )
    configs = {c.key: c.value for c in result.scalars().all()}

    # 默认 LLM 端点地址：优先使用 default_chat_model 对应的模型配置，
    # 回退到 ollama_host 配置或 OLLAMA_HOST 环境变量，最后兜底 localhost。
    default_model = configs.get("default_chat_model", "").strip()

    llm_host = "http://localhost:11434"
    if default_model:
        model_result = await db.execute(
            select(AvailableModel).where(AvailableModel.name == default_model)
        )
        model = model_result.scalar_one_or_none()
        if model and model.base_url:
            llm_host = model.base_url.rstrip("/")
    if llm_host == "http://localhost:11434":
        env_host = os.environ.get("OLLAMA_HOST", "").strip() or configs.get("ollama_host", "").strip()
        if env_host:
            llm_host = env_host.rstrip("/")
    probe_url = f"{llm_host}/v1/models"
    api_key = "ollama"

    if default_model:
        model_result = await db.execute(
            select(AvailableModel).where(AvailableModel.name == default_model)
        )
        model = model_result.scalar_one_or_none()
        if model and model.base_url:
            probe_url = f"{model.base_url.rstrip('/')}/v1/models"
            stored_key = model.api_key or ""
            api_key = decrypt_api_key(stored_key) if is_encrypted(stored_key) else stored_key
            if not api_key:
                api_key = "ollama"

    # SSRF guard: 默认对话模型地址由 admin 配置，但状态接口所有登录用户均可触发，
    # 因此仍要阻止非回环私网地址探测（回环地址保留以兼容本地 Ollama）。
    if _is_private_url(llm_host):
        logger.warning(f"System status probe blocked for private URL: {llm_host}")
        return {
            "success": True,
            "data": {
                "status": "running",
                "version": "3.1.0",
                "database": "connected",
                "llm": {"connected": False, "host": llm_host},
                "models": [],
            },
            "timestamp": datetime.utcnow().isoformat(),
        }

    async def _probe_llm() -> tuple[bool, list[dict]]:
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(
                    probe_url,
                    headers={"Authorization": f"Bearer {api_key}"},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    models = []
                    if isinstance(data, dict) and isinstance(data.get("data"), list):
                        models = [{"name": m.get("id") or m.get("name"), "size": m.get("size")} for m in data.get("data", [])]
                    elif isinstance(data, dict) and isinstance(data.get("models"), list):
                        # Ollama native /api/tags format
                        models = [{"name": m.get("name"), "size": m.get("size")} for m in data.get("models", [])]
                    return len(models) > 0, models
        except Exception as e:
            logger.debug(f"LLM probe failed for {probe_url}: {e}")
        return False, []

    try:
        llm_connected, models = await asyncio.wait_for(_probe_llm(), timeout=4.0)
    except asyncio.TimeoutError:
        llm_connected, models = False, []

    return {
        "success": True,
        "data": {
            "status": "running",
            "version": "3.1.0",
            "database": "connected",
            "llm": {
                "connected": llm_connected,
                "host": llm_host,
            },
            "models": models,
        },
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/config")
async def get_system_config_v2(db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    """兼容旧版路径 /system/config。"""
    return await get_system_config(db)


@router.put("/config")
async def update_system_config_v2(data: dict = Body(...), db: AsyncSession = Depends(get_db), _: User = Depends(require_admin)):
    """兼容旧版路径 /system/config。"""
    return await update_system_config(data, db)


@router.get("/logs")
async def get_system_logs(page: int = 1, limit: int = 20, _: User = Depends(require_admin)):
    """系统日志（暂无实现）。"""
    return {
        "success": True,
        "data": {"items": [], "total": 0, "page": page, "limit": limit},
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/health")
async def system_health(current_user: User = Depends(get_current_active_user)):
    """兼容旧版路径 /system/health。"""
    return {"success": True, "data": {"status": "ok"}, "timestamp": datetime.utcnow().isoformat()}
