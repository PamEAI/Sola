"""MCP (Model Context Protocol) Server 管理接口（架构预留）。

当前仅提供配置管理 CRUD，未来可扩展为：
- 连接 MCP Server 并发现工具
- 将 MCP 工具转换为 SoLa AgentTool
- 通过 MCP Client 调用外部工具
"""

from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.deps import get_db
from src.auth.dependencies import require_admin
from src.db.models import User
from src.db.mcp_models import MCPServerConfig

router = APIRouter()


class MCPServerCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    transport: str = Field(default="stdio")
    command: Optional[str] = None
    args: Optional[list] = None
    url: Optional[str] = None
    env: Optional[dict] = None
    headers: Optional[dict] = None
    is_active: bool = True


class MCPServerUpdate(BaseModel):
    description: Optional[str] = None
    transport: Optional[str] = None
    command: Optional[str] = None
    args: Optional[list] = None
    url: Optional[str] = None
    env: Optional[dict] = None
    headers: Optional[dict] = None
    is_active: Optional[bool] = None


@router.get("/mcp-servers")
async def list_mcp_servers(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """列出所有 MCP Server 配置。"""
    result = await db.execute(select(MCPServerConfig).order_by(MCPServerConfig.created_at.desc()))
    servers = result.scalars().all()
    return {
        "success": True,
        "data": [
            {
                "id": s.id,
                "name": s.name,
                "description": s.description,
                "transport": s.transport,
                "is_active": s.is_active,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in servers
        ],
    }


@router.post("/mcp-servers")
async def create_mcp_server(
    req: MCPServerCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """创建 MCP Server 配置。"""
    existing = await db.execute(select(MCPServerConfig).where(MCPServerConfig.name == req.name))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="MCP Server 名称已存在")

    server = MCPServerConfig(**req.model_dump())
    db.add(server)
    await db.commit()
    await db.refresh(server)
    return {"success": True, "data": {"id": server.id, "name": server.name}}


@router.put("/mcp-servers/{server_id}")
async def update_mcp_server(
    server_id: str,
    req: MCPServerUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """更新 MCP Server 配置。"""
    result = await db.execute(select(MCPServerConfig).where(MCPServerConfig.id == server_id))
    server = result.scalar_one_or_none()
    if not server:
        raise HTTPException(status_code=404, detail="MCP Server 不存在")

    for key, value in req.model_dump(exclude_unset=True).items():
        setattr(server, key, value)
    server.updated_at = datetime.utcnow()
    await db.commit()
    return {"success": True, "data": {"id": server.id}}


@router.delete("/mcp-servers/{server_id}")
async def delete_mcp_server(
    server_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """删除 MCP Server 配置，并同步删除/停用由该 Server 导入的 AgentTool。"""
    from src.db.models import AgentTool

    result = await db.execute(select(MCPServerConfig).where(MCPServerConfig.id == server_id))
    server = result.scalar_one_or_none()
    if not server:
        raise HTTPException(status_code=404, detail="MCP Server 不存在")

    # 同步停用由该 Server 导入的 MCP 工具
    stmt = (
        AgentTool.__table__.update()
        .where(
            AgentTool.implementation_type == "mcp",
            AgentTool.runtime_config["mcp_server_id"].as_string() == server_id,
        )
        .values(status="inactive")
    )
    await db.execute(stmt)

    await db.delete(server)
    await db.commit()
    return {"success": True, "data": {"id": server_id}}


@router.post("/mcp-servers/{server_id}/discover")
async def discover_mcp_tools(
    server_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """连接 MCP Server，发现工具列表，并自动导入为 AgentTool。

    导入后的工具 implementation_type 为 `mcp`，runtime_config 中记录
    mcp_server_id 与 mcp_tool_name。Agent 在匹配到该工具时会通过
    MCP SDK 调用外部 Server。
    """
    result = await db.execute(select(MCPServerConfig).where(MCPServerConfig.id == server_id))
    server = result.scalar_one_or_none()
    if not server:
        raise HTTPException(status_code=404, detail="MCP Server 不存在")

    try:
        from src.mcp_client.client import discover_mcp_tools as mcp_discover
        from src.mcp_client.converter import convert_mcp_tool_to_agent_tool
        from src.agent_tools.registry import create_or_update_tool

        tools = await mcp_discover(server)
        imported_tool_ids = []
        for tool_def in tools:
            agent_tool_data = convert_mcp_tool_to_agent_tool(server_id, tool_def)
            await create_or_update_tool(db, agent_tool_data)
            imported_tool_ids.append(agent_tool_data["tool_id"])

        return {
            "success": True,
            "data": {
                "server_id": server_id,
                "status": "connected",
                "tools": tools,
                "imported_tool_ids": imported_tool_ids,
            },
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"MCP 配置错误: {str(e)}")
    except ImportError as e:
        raise HTTPException(status_code=500, detail=f"MCP SDK 未安装，请在容器中安装 mcp 包: {str(e)}")
    except FileNotFoundError as e:
        raise HTTPException(status_code=400, detail=f"MCP 命令未找到: {str(e)}。若为 stdio transport，请确认 Docker 容器中已安装对应运行时（如 node/python）且命令路径正确")
    except ConnectionError as e:
        raise HTTPException(status_code=400, detail=f"MCP 连接失败: {str(e)}。若为 sse transport，请确认 URL 可从容内部访问（localhost 指向容器自身而非宿主机）")
    except Exception as e:
        import logging
        logging.getLogger("sola.mcp").exception("MCP discover failed for server %s", server_id)
        raise HTTPException(status_code=500, detail=f"MCP 发现失败: {type(e).__name__}: {str(e)}")
