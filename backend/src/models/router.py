from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from langchain_openai import ChatOpenAI

from src.db.models import AvailableModel, ModelRouteConfig
from src.models.providers import build_chat_model
from src.cache.redis_cache import cache_get, cache_set, cache_delete_pattern
from src.auth.api_key_encryption import decrypt_api_key, is_encrypted


def _safe_decrypt(stored: str) -> str:
    """Decrypt API key if encrypted, return as-is otherwise."""
    if not stored:
        return ""
    if is_encrypted(stored):
        return decrypt_api_key(stored)
    return stored


class ModelRouter:
    """替代 Node.js 的 ModelRouter.ts，负责根据任务类型路由到正确模型。"""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_route_config(self, task_type: str) -> Optional[ModelRouteConfig]:
        cache_key = f"route_config:{task_type}"
        cached = await cache_get(cache_key)
        if cached:
            # Reconstruct from cache dict
            rc = ModelRouteConfig(
                id=cached.get("id"),
                task_type=cached.get("task_type"),
                primary_model=cached.get("primary_model"),
                fallback_model=cached.get("fallback_model"),
                temperature=cached.get("temperature"),
            )
            return rc

        result = await self.db.execute(
            select(ModelRouteConfig).where(ModelRouteConfig.task_type == task_type)
        )
        config = result.scalar_one_or_none()
        if config:
            await cache_set(cache_key, {
                "id": config.id,
                "task_type": config.task_type,
                "primary_model": config.primary_model,
                "fallback_model": config.fallback_model,
                "temperature": config.temperature,
            }, expire=600)
        return config

    async def resolve_model(self, model_name: str) -> Optional[AvailableModel]:
        if not model_name:
            return None
        cache_key = f"available_model:{model_name}"
        cached = await cache_get(cache_key)
        if cached:
            return AvailableModel(
                id=cached.get("id"),
                name=cached.get("name"),
                base_url=cached.get("base_url"),
                api_key=cached.get("api_key"),
                extra_headers=cached.get("extra_headers"),
                is_active=cached.get("is_active"),
            )

        result = await self.db.execute(
            select(AvailableModel).where(
                AvailableModel.name == model_name,
                AvailableModel.is_active == True,
            )
        )
        model = result.scalar_one_or_none()
        if model:
            await cache_set(cache_key, {
                "id": model.id,
                "name": model.name,
                "base_url": model.base_url,
                "api_key": model.api_key,
                "extra_headers": model.extra_headers,
                "is_active": model.is_active,
            }, expire=600)
        return model

    async def get_chat_model(
        self,
        task_type: str,
        fallback_to_default: bool = True,
        streaming: bool = True,
    ) -> ChatOpenAI:
        """获取指定任务类型的 ChatModel，支持主/备 fallback。"""
        route = await self.get_route_config(task_type)
        if not route or not route.primary_model:
            raise ValueError(
                f'任务类型 "{task_type}" 未配置主模型，请前往 设置 > 模型路由配置 中进行配置'
            )

        candidates = [route.primary_model]
        if route.fallback_model:
            candidates.append(route.fallback_model)

        for model_name in candidates:
            model = await self.resolve_model(model_name)
            if model:
                return build_chat_model(
                    model_name=model.name,
                    base_url=model.base_url,
                    api_key=_safe_decrypt(model.api_key),
                    temperature=route.temperature,
                    streaming=streaming,
                    extra_headers=model.extra_headers,
                )

        raise ValueError(
            f'任务类型 "{task_type}" 配置的主模型 "{route.primary_model}" 不是可用的对话模型，'
            '或未在可用模型池中找到可用的 fallback 对话模型'
        )

    async def get_chat_model_by_name(self, model_name: str, temperature: float = 0.7, streaming: bool = True) -> ChatOpenAI:
        """根据模型名称直接获取 ChatModel（用于默认对话模型）。"""
        model = await self.resolve_model(model_name)
        if not model:
            raise ValueError(f'模型 "{model_name}" 在可用模型池中未找到')
        return build_chat_model(
            model_name=model.name,
            base_url=model.base_url,
            api_key=_safe_decrypt(model.api_key),
            temperature=temperature,
            streaming=streaming,
            extra_headers=model.extra_headers,
        )
