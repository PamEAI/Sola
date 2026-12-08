"""工具函数内部解析模型路由的辅助模块。

由于 @tool 装饰的工具函数不接收 FastAPI 的 db session，需要自行创建异步 session
从 ModelRouter 获取配置好的 ChatOpenAI 实例。所有 AI 调用均通过 OpenAI 兼容协议，
因此 Ollama、SiliconFlow、阿里云百炼等任意端点只需在「可用模型池 + 模型路由」中配置即可使用。
"""

from typing import Optional
from langchain_openai import ChatOpenAI
from src.db.engine import async_session_maker
from src.models.router import ModelRouter


async def get_chat_model_for_task(
    task_type: str,
    fallback_names: Optional[list[str]] = None,
    temperature: Optional[float] = None,
) -> Optional[ChatOpenAI]:
    """根据任务类型从模型路由获取 ChatOpenAI 实例，未配置路由时按 fallback_names 查找。"""
    async with async_session_maker() as db:
        router = ModelRouter(db)

        # 1. 优先按任务路由获取主/备模型（未配置路由时返回 None 或抛异常均继续 fallback）
        try:
            model = await router.get_chat_model(task_type, streaming=False)
            if model is not None:
                return model
        except Exception:
            pass

        # 2. 未命中路由时，按名称逐个查找可用模型池
        if fallback_names:
            for name in fallback_names:
                try:
                    return await router.get_chat_model_by_name(
                        name, temperature=temperature or 0.7, streaming=False
                    )
                except Exception:
                    continue

    return None


async def get_primary_and_fallback_models(
    task_type: str,
    fallback_names: Optional[list[str]] = None,
    temperature: Optional[float] = None,
) -> tuple[Optional[ChatOpenAI], Optional[ChatOpenAI]]:
    """返回指定任务类型的主模型和备用模型实例（如已配置）。"""
    async with async_session_maker() as db:
        router = ModelRouter(db)

        primary: Optional[ChatOpenAI] = None
        fallback: Optional[ChatOpenAI] = None

        # 1. 按任务路由获取主/备模型
        try:
            route = await router.get_route_config(task_type)
            if route and route.primary_model:
                primary = await router.get_chat_model_by_name(
                    route.primary_model, temperature=temperature or route.temperature
                )
            if route and route.fallback_model:
                fallback = await router.get_chat_model_by_name(
                    route.fallback_model, temperature=temperature or route.temperature
                )
        except Exception:
            pass

        # 2. fallback_names 兜底
        if not primary and fallback_names:
            for name in fallback_names:
                try:
                    model = await router.get_chat_model_by_name(
                        name, temperature=temperature or 0.7
                    )
                    if not primary:
                        primary = model
                    elif not fallback:
                        fallback = model
                        break
                except Exception:
                    continue

    return primary, fallback
