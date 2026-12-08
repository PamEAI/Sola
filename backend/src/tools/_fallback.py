"""_fallback.py — 批处理工具的模型降级链。

批处理类工具（batch_parse / batch_extract / file_sort_rename 的 LLM 精读）逐文件
处理时需要「主模型 → 备用模型 → 兜底模型」的降级链：主模型失败用备用模型重试，
仍失败则记 failed 不阻塞整批。

resolve_chain() 返回 ChatOpenAI 实例列表（按优先级排序），供批处理任务逐级尝试。
与 _model_resolver.py / graphs/agent.py 的既有主备逻辑保持一致的来源顺序：
  1. ModelRouteConfig 的 primary_model / fallback_model（按 task_type 路由）
  2. fallback_names 按名查找
  3. 可用模型池第一个 active 模型（最终兜底）
"""

import logging
from typing import Optional

from langchain_openai import ChatOpenAI
from sqlalchemy import select

from src.db.engine import async_session_maker
from src.db.models import AvailableModel
from src.models.providers import build_chat_model
from src.models.router import ModelRouter
from src.tools._model_resolver import get_primary_and_fallback_models

logger = logging.getLogger(__name__)


async def resolve_chain(
    task_type: str,
    fallback_names: Optional[list[str]] = None,
    temperature: Optional[float] = None,
) -> list[ChatOpenAI]:
    """返回主→备→兜底的模型实例链（按优先级排序，去重）。"""
    primary, fallback = await get_primary_and_fallback_models(task_type, fallback_names, temperature)
    chain: list[ChatOpenAI] = []
    for m in (primary, fallback):
        if m and all(c.model_name != m.model_name for c in chain):
            chain.append(m)

    if not chain:
        # 最终兜底：可用模型池第一个 active 模型
        try:
            model = await _first_available_model()
            if model:
                chain.append(model)
        except Exception as e:  # pragma: no cover - 兜底失败仅记日志
            logger.warning(f"resolve_chain 兜底失败: {e}")

    return chain


async def _first_available_model() -> Optional[ChatOpenAI]:
    """返回可用模型池中第一个 active 模型（与 graphs/agent.py 兜底逻辑一致）。"""
    async with async_session_maker() as db:
        result = await db.execute(
            select(AvailableModel)
            .where(AvailableModel.is_active == True)  # noqa: E712
            .order_by(AvailableModel.created_at)
        )
        model = result.scalars().first()
        if not model:
            return None
        from src.auth.api_key_encryption import decrypt_api_key, is_encrypted

        api_key = model.api_key or ""
        if is_encrypted(api_key):
            api_key = decrypt_api_key(api_key)
        return build_chat_model(
            model_name=model.name,
            base_url=model.base_url,
            api_key=api_key,
            temperature=0.7,
            streaming=False,
            extra_headers=model.extra_headers,  # 透传自定义请求头（内网网关认证）
        )
