import uuid
from datetime import datetime
from typing import Optional, List
from sqlalchemy import String, Integer, Boolean, Float, DateTime, ForeignKey, Text, JSON, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from src.db.base import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    username: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), unique=True, nullable=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="user")  # admin / user
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    documents: Mapped[List["Document"]] = relationship("Document", back_populates="user")
    tasks: Mapped[List["Task"]] = relationship("Task", back_populates="user")
    templates: Mapped[List["Template"]] = relationship("Template", back_populates="user")
    agent_sessions: Mapped[List["AgentSession"]] = relationship("AgentSession", back_populates="user")


class AgentSession(Base):
    __tablename__ = "agent_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(255), default="新对话")
    messages: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user: Mapped["User"] = relationship("User", back_populates="agent_sessions")

    __table_args__ = (
        Index("ix_agent_sessions_user_id_updated_at", "user_id", "updated_at"),
    )


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    filename: Mapped[str] = mapped_column(String(500))
    file_path: Mapped[str] = mapped_column(String(1000))
    file_size: Mapped[int] = mapped_column(Integer)
    file_type: Mapped[str] = mapped_column(String(50))
    mime_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    file_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(20), default="document_center", nullable=False)
    is_parsed: Mapped[bool] = mapped_column(Boolean, default=False)
    is_extracted: Mapped[bool] = mapped_column(Boolean, default=False)
    page_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    word_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    table_count: Mapped[int] = mapped_column(Integer, default=0)
    image_count: Mapped[int] = mapped_column(Integer, default=0)
    metadata_: Mapped[Optional[dict]] = mapped_column("metadata", JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user: Mapped[Optional["User"]] = relationship("User", back_populates="documents")
    tasks: Mapped[List["Task"]] = relationship("Task", back_populates="document")

    __table_args__ = (
        Index("ix_documents_is_parsed", "is_parsed"),
        Index("ix_documents_is_extracted", "is_extracted"),
        Index("ix_documents_created_at", "created_at"),
        Index("ix_documents_file_type_is_parsed", "file_type", "is_parsed"),
        Index("ix_documents_user_id_created_at", "user_id", "created_at"),
        Index("ix_documents_user_id_file_hash", "user_id", "file_hash"),
        Index("ix_documents_user_id_source", "user_id", "source"),
    )


class Template(Base):
    __tablename__ = "templates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    category: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False)
    fields: Mapped[dict] = mapped_column(JSON)
    prompt_template: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    version: Mapped[str] = mapped_column(String(20), default="1.0")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user: Mapped[Optional["User"]] = relationship("User", back_populates="templates")


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    type: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(50), default="pending")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    document_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    template_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    model_used: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    gpu_used: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    stages: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    result_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    error_msg: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user: Mapped[Optional["User"]] = relationship("User", back_populates="tasks")
    document: Mapped[Optional["Document"]] = relationship("Document", back_populates="tasks")

    __table_args__ = (
        Index("ix_tasks_status", "status"),
        Index("ix_tasks_document_id", "document_id"),
        Index("ix_tasks_created_at", "created_at"),
        Index("ix_tasks_user_id_status", "user_id", "status"),
    )


class SystemConfig(Base):
    __tablename__ = "system_config"

    key: Mapped[str] = mapped_column(String(255), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AvailableModel(Base):
    __tablename__ = "available_models"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    name: Mapped[str] = mapped_column(String(255), unique=True)
    base_url: Mapped[str] = mapped_column(String(500))
    api_key: Mapped[str] = mapped_column(String(500), default="")
    extra_headers: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ModelRouteConfig(Base):
    __tablename__ = "model_route_configs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    task_type: Mapped[str] = mapped_column(String(50), unique=True)
    primary_model: Mapped[str] = mapped_column(String(255), default="")
    fallback_model: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    temperature: Mapped[float] = mapped_column(Float, default=0.7)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class OperationLog(Base):
    __tablename__ = "operation_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(255))
    target_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    target_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    details: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user: Mapped[Optional["User"]] = relationship("User")

    __table_args__ = (
        Index("ix_operation_logs_created_at", "created_at"),
        Index("ix_operation_logs_user_id", "user_id"),
    )


class AgentTool(Base):
    __tablename__ = "agent_tools"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    tool_id: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    domain: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    sub_domain: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    tags: Mapped[Optional[List[str]]] = mapped_column(JSON, nullable=True)

    trigger_keywords: Mapped[str] = mapped_column(Text)
    trigger_patterns: Mapped[Optional[List[str]]] = mapped_column(JSON, nullable=True)

    description: Mapped[str] = mapped_column(Text)
    when_to_use: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    examples: Mapped[Optional[List[dict]]] = mapped_column(JSON, nullable=True)
    variables: Mapped[Optional[List[dict]]] = mapped_column(JSON, nullable=True)
    instructions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    implementation_type: Mapped[str] = mapped_column(String(20), default="prompt")
    model_override: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    task_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    # 作用域：general 通用（自由对话可匹配）/ ontology 本体专属（仅本体 FSM 按 tool_id 调用）
    scope: Mapped[str] = mapped_column(String(20), default="general", index=True)
    bound_ontology: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    parameters: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    response_schema: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    runtime_config: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_clonable: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(20), default="active")
    priority: Mapped[int] = mapped_column(Integer, default=0)
    version: Mapped[str] = mapped_column(String(20), default="1.0.0")
    owner_role: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    icon: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    color: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    usage_count: Mapped[int] = mapped_column(Integer, default=0)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index("ix_agent_tools_domain", "domain"),
        Index("ix_agent_tools_status", "status"),
        Index("ix_agent_tools_priority", "priority"),
    )


class Ontology(Base):
    __tablename__ = "ontologies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    namespace: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    version: Mapped[str] = mapped_column(String(20), nullable=False, default="1.0.0")
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft / active / deprecated
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
    parent_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("ontologies.id"), nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    parent: Mapped[Optional["Ontology"]] = relationship("Ontology", remote_side="Ontology.id", back_populates="children")
    children: Mapped[List["Ontology"]] = relationship("Ontology", back_populates="parent")
    user: Mapped[Optional["User"]] = relationship("User", back_populates="ontologies")

    __table_args__ = (
        Index("ix_ontologies_status", "status"),
        Index("ix_ontologies_is_system", "is_system"),
    )


class OntologyChange(Base):
    __tablename__ = "ontology_changes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    ontology_id: Mapped[str] = mapped_column(String(36), ForeignKey("ontologies.id", ondelete="CASCADE"))
    change_type: Mapped[str] = mapped_column(String(20), nullable=False)  # create / update / delete
    change_detail: Mapped[dict] = mapped_column(JSON, nullable=False)
    applied_by: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    applied_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    reverted_from: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("ontology_changes.id"), nullable=True)

    ontology: Mapped["Ontology"] = relationship("Ontology", back_populates="changes")


class OntologySessionState(Base):
    """FSM 会话状态持久化（用于人机协作断点续传）。"""
    __tablename__ = "ontology_session_states"

    session_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    state: Mapped[str] = mapped_column(String(50), nullable=False)
    context: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# 补全反向关系
User.ontologies = relationship("Ontology", back_populates="user")
Ontology.changes = relationship("OntologyChange", back_populates="ontology")


# 导入其他数据模型以注册到 Base.metadata（供 Alembic 使用）
from src.db.mcp_models import MCPServerConfig  # noqa: F401,E402
