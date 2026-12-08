from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Body
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from src.deps import get_db
from src.auth.dependencies import get_current_active_user, require_admin
from src.auth.api_key_encryption import encrypt_api_key, decrypt_api_key, mask_api_key, is_encrypted
from src.db.models import AvailableModel, ModelRouteConfig, User
from src.models.providers import test_connection, clear_model_pool

router = APIRouter()


def _safe_decrypt(stored: str) -> str:
    """Decrypt API key if encrypted, return as-is otherwise (legacy plaintext)."""
    if not stored:
        return ""
    if is_encrypted(stored):
        return decrypt_api_key(stored)
    return stored  # legacy plaintext


def _safe_mask(stored: str) -> str:
    """Mask API key for frontend display."""
    if not stored:
        return ""
    if is_encrypted(stored):
        return mask_api_key(decrypt_api_key(stored))
    return mask_api_key(stored)


@router.get("")
async def list_models(db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    """列出可用模型池中的模型。"""
    result = await db.execute(select(AvailableModel).where(AvailableModel.is_active == True))
    models = result.scalars().all()
    return {
        "success": True,
        "data": [
            {
                "id": m.id, "name": m.name, "baseUrl": m.base_url, "isActive": m.is_active,
                "apiKeyMasked": _safe_mask(m.api_key),
                "extraHeaders": m.extra_headers,
            }
            for m in models
        ],
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.post("/available")
async def create_available_model(data: dict = Body(...), db: AsyncSession = Depends(get_db), _: User = Depends(require_admin)):
    model = AvailableModel(
        name=data["name"],
        base_url=data["baseUrl"],
        api_key=encrypt_api_key(data.get("apiKey", "")),
        extra_headers=data.get("extraHeaders") or None,
        is_active=data.get("isActive", True),
    )
    db.add(model)
    await db.commit()
    await db.refresh(model)
    clear_model_pool()
    return {"success": True, "data": {"id": model.id}, "timestamp": datetime.utcnow().isoformat()}


@router.put("/available/{model_id}")
async def update_available_model(model_id: str, data: dict = Body(...), db: AsyncSession = Depends(get_db), _: User = Depends(require_admin)):
    result = await db.execute(select(AvailableModel).where(AvailableModel.id == model_id))
    model = result.scalar_one_or_none()
    if not model:
        return {"success": False, "error": {"message": "Model not found"}, "timestamp": datetime.utcnow().isoformat()}

    if "name" in data:
        model.name = data["name"]
    if "baseUrl" in data:
        model.base_url = data["baseUrl"]
    if "apiKey" in data:
        model.api_key = encrypt_api_key(data["apiKey"])
    if "extraHeaders" in data:
        model.extra_headers = data["extraHeaders"] or None
    if "isActive" in data:
        model.is_active = data["isActive"]

    await db.commit()
    clear_model_pool()
    return {"success": True, "data": {"id": model.id}, "timestamp": datetime.utcnow().isoformat()}


@router.delete("/available/{model_id}")
async def delete_available_model(model_id: str, db: AsyncSession = Depends(get_db), _: User = Depends(require_admin)):
    result = await db.execute(select(AvailableModel).where(AvailableModel.id == model_id))
    model = result.scalar_one_or_none()
    if not model:
        return {"success": False, "error": {"message": "Model not found"}, "timestamp": datetime.utcnow().isoformat()}

    await db.delete(model)
    await db.commit()
    clear_model_pool()
    return {"success": True, "data": {"deleted": model_id}, "timestamp": datetime.utcnow().isoformat()}


@router.post("/available/test")
async def test_model_connection(data: dict = Body(...), current_user: User = Depends(get_current_active_user)):
    ok = await test_connection(
        data.get("baseUrl", ""),
        data.get("apiKey", ""),
        model_name=data.get("modelName") or None,
        extra_headers=data.get("extraHeaders") or None,
    )
    return {"success": True, "data": {"ok": ok}, "timestamp": datetime.utcnow().isoformat()}


@router.post("/available/{model_id}/test")
async def test_available_model_by_id(model_id: str, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    """使用模型池中存储的 API Key 测试指定模型的连通性。"""
    result = await db.execute(select(AvailableModel).where(AvailableModel.id == model_id))
    model = result.scalar_one_or_none()
    if not model:
        return {"success": False, "error": {"message": "Model not found"}, "timestamp": datetime.utcnow().isoformat()}

    api_key = _safe_decrypt(model.api_key or "")
    ok = await test_connection(model.base_url, api_key, model_name=model.name, extra_headers=model.extra_headers)
    return {"success": True, "data": {"ok": ok}, "timestamp": datetime.utcnow().isoformat()}


@router.get("/available")
async def list_available_models(db: AsyncSession = Depends(get_db)):
    """列出可用模型池中的模型（兼容旧版路径）。"""
    return await list_models(db)


@router.get("/route-task-types")
async def list_route_task_types(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """列出模型路由配置中所有已存在的任务类型。"""
    result = await db.execute(select(ModelRouteConfig.task_type))
    types = [row[0] for row in result.all()]
    return {"success": True, "data": types, "timestamp": datetime.utcnow().isoformat()}


@router.get("/routes")
async def get_route_configs(db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    result = await db.execute(select(ModelRouteConfig))
    configs = result.scalars().all()
    return {
        "success": True,
        "data": [
            {
                "taskType": c.task_type,
                "primaryModel": c.primary_model,
                "fallbackModel": c.fallback_model,
                "temperature": c.temperature,
            }
            for c in configs
        ],
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.put("/routes")
async def update_route_configs(data: list = Body(...), db: AsyncSession = Depends(get_db), _: User = Depends(require_admin)):
    for item in data:
        result = await db.execute(
            select(ModelRouteConfig).where(ModelRouteConfig.task_type == item["taskType"])
        )
        config = result.scalar_one_or_none()
        if config:
            config.primary_model = item.get("primaryModel", "")
            config.fallback_model = item.get("fallbackModel")
            config.temperature = item.get("temperature", 0.7)
        else:
            config = ModelRouteConfig(
                task_type=item["taskType"],
                primary_model=item.get("primaryModel", ""),
                fallback_model=item.get("fallbackModel"),
                temperature=item.get("temperature", 0.7),
            )
            db.add(config)

    await db.commit()
    clear_model_pool()
    return {"success": True, "data": {"updated": len(data)}, "timestamp": datetime.utcnow().isoformat()}


@router.post("/warmup")
async def warmup_models(db: AsyncSession = Depends(get_db), _: User = Depends(require_admin)):
    """预热所有已配置的模型连接。"""
    from src.models.router import ModelRouter
    from src.models.providers import build_chat_model

    router = ModelRouter(db)
    result = await db.execute(select(ModelRouteConfig))
    configs = result.scalars().all()

    warmed = []
    for config in configs:
        if not config.primary_model:
            continue
        try:
            model = await router.get_chat_model(config.task_type)
            warmed.append(config.task_type)
        except Exception as e:
            pass

    return {"success": True, "data": {"warmed": warmed}, "timestamp": datetime.utcnow().isoformat()}


@router.get("/{model_name}")
async def get_model(model_name: str, db: AsyncSession = Depends(get_db)):
    """获取单个模型详情。"""
    result = await db.execute(select(AvailableModel).where(AvailableModel.name == model_name))
    model = result.scalar_one_or_none()
    if not model:
        return {"success": False, "error": {"message": "Model not found"}, "timestamp": datetime.utcnow().isoformat()}
    return {
        "success": True,
        "data": {
            "id": model.id, "name": model.name, "baseUrl": model.base_url, "isActive": model.is_active,
            "apiKeyMasked": _safe_mask(model.api_key),
            "extraHeaders": model.extra_headers,
        },
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.post("/{model_name}/load")
async def load_model(model_name: str):
    """加载模型（兼容性 stub）。"""
    return {"success": True, "data": {"loaded": model_name}, "timestamp": datetime.utcnow().isoformat()}


@router.post("/{model_name}/unload")
async def unload_model(model_name: str):
    """卸载模型（兼容性 stub）。"""
    return {"success": True, "data": {"unloaded": model_name}, "timestamp": datetime.utcnow().isoformat()}


@router.put("/{model_name}/config")
async def update_model_config(model_name: str, data: dict = Body(...), db: AsyncSession = Depends(get_db)):
    """更新模型配置。"""
    result = await db.execute(select(AvailableModel).where(AvailableModel.name == model_name))
    model = result.scalar_one_or_none()
    if not model:
        return {"success": False, "error": {"message": "Model not found"}, "timestamp": datetime.utcnow().isoformat()}

    if "baseUrl" in data:
        model.base_url = data["baseUrl"]
    if "apiKey" in data:
        model.api_key = encrypt_api_key(data["apiKey"])
    if "extraHeaders" in data:
        model.extra_headers = data["extraHeaders"] or None
    if "isActive" in data:
        model.is_active = data["isActive"]

    await db.commit()
    clear_model_pool()
    return {"success": True, "data": {"id": model.id}, "timestamp": datetime.utcnow().isoformat()}
