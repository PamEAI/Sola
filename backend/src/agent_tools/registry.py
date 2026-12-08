"""Agent 工具注册表：管理 agent_tools 表的读写与缓存。"""

from typing import Optional, List
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import AgentTool
from src.cache.redis_cache import cache_delete_pattern


async def get_tool(db: AsyncSession, tool_id: str) -> Optional[AgentTool]:
    """根据 tool_id 获取单个工具。"""
    result = await db.execute(select(AgentTool).where(AgentTool.tool_id == tool_id))
    return result.scalar_one_or_none()


async def list_active_tools(
    db: AsyncSession,
    domain: Optional[str] = None,
    scope: Optional[str] = None,
) -> List[AgentTool]:
    """获取所有 active 工具，可选按 domain / scope 过滤。"""
    stmt = select(AgentTool).where(AgentTool.status == "active")
    if domain:
        stmt = stmt.where(AgentTool.domain == domain)
    if scope:
        stmt = stmt.where(AgentTool.scope == scope)
    stmt = stmt.order_by(AgentTool.priority.asc())
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def list_builtin_tools(db: AsyncSession) -> List[AgentTool]:
    """获取所有内置工具。"""
    result = await db.execute(
        select(AgentTool).where(AgentTool.is_builtin == True)
    )
    return list(result.scalars().all())


async def create_or_update_tool(db: AsyncSession, data: dict) -> AgentTool:
    """创建或更新工具。用于启动时注册内置工具和管理接口。"""
    tool_id = data["tool_id"]
    result = await db.execute(select(AgentTool).where(AgentTool.tool_id == tool_id))
    existing = result.scalar_one_or_none()

    if existing:
        for key, value in data.items():
            if hasattr(existing, key) and key != "id":
                setattr(existing, key, value)
        tool = existing
    else:
        tool = AgentTool(**data)
        db.add(tool)

    await db.commit()
    await db.refresh(tool)
    await _invalidate_cache()
    return tool


async def _invalidate_cache() -> None:
    await cache_delete_pattern("agent_tool:*")
