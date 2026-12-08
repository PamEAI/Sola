"""MCP (Model Context Protocol) Server 配置预留模型。

未来可通过此模型管理外部 MCP Server，将其工具动态接入 SoLa Agent。
当前为架构预留，仅提供数据模型和基础 CRUD 占位。
"""

from datetime import datetime
from typing import Optional
from sqlalchemy import String, Text, JSON, Boolean, DateTime, Index
from sqlalchemy.orm import Mapped, mapped_column

import uuid
from src.db.base import Base


class MCPServerConfig(Base):
    """MCP Server 连接配置。"""

    __tablename__ = "mcp_server_configs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    transport: Mapped[str] = mapped_column(String(20), default="stdio")  # stdio / sse
    command: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)  # stdio command
    args: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)  # stdio args
    url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)  # sse url
    env: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    headers: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index("ix_mcp_server_configs_is_active", "is_active"),
    )
