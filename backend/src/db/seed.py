"""Seed default data for SoLa installations.

2026-08-29（源码移交改造）：全新部署**不再预置任何大模型配置**——
SystemConfig（LLM 服务地址 / 默认对话模型）、AvailableModel（模型池）、
ModelRouteConfig（任务类型路由）均不自动写入。首次部署后系统内没有任何
模型记录，必须由管理员在「模型配置」页面手动添加模型、填写 API Key
并配置任务路由后方可使用。

已配置的既有环境不受影响：本函数不再写入 / 修改 / 删除任何模型相关数据，
保留空实现仅为了兼容 `src/db/engine.py` 启动流程中的调用。
"""

from sqlalchemy.ext.asyncio import AsyncSession


async def seed_defaults(db: AsyncSession):
    """No-op: fresh installs start with zero model configuration.

    All model configuration (service URL, model pool, API keys, task
    routing) is done manually via the settings UI after deployment.
    """
    return
