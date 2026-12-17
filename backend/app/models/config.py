"""Workspace configuration: LLM providers, tools, agents, workflows, schedules."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, created_col, ts_col, uuid_fk, uuid_pk, utcnow


class LLMProviderConfig(Base):
    __tablename__ = "llm_provider_configs"

    id: Mapped[str] = uuid_pk()
    workspace_id: Mapped[str] = uuid_fk("workspaces.id", ondelete="CASCADE")
    name: Mapped[str] = mapped_column(String(120))
    provider: Mapped[str] = mapped_column(String(32))  # groq | mock
    default_model: Mapped[str] = mapped_column(String(120))
    encrypted_api_key: Mapped[str | None] = mapped_column(Text, nullable=True)  # Fernet ciphertext
    key_hint: Mapped[str | None] = mapped_column(String(16), nullable=True)  # masked display value
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[str | None] = uuid_fk("users.id", nullable=True, ondelete="SET NULL", index=False)
    created_at: Mapped[datetime] = created_col()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    __table_args__ = (UniqueConstraint("workspace_id", "name"),)


class Tool(Base):
    """A tool the workspace may assign to agents. Implementations are built-in (see app/tools)."""

    __tablename__ = "tools"
    __table_args__ = (UniqueConstraint("workspace_id", "name"),)

    id: Mapped[str] = uuid_pk()
    workspace_id: Mapped[str] = uuid_fk("workspaces.id", ondelete="CASCADE")
    name: Mapped[str] = mapped_column(String(64))  # registry key, e.g. "calculator"
    display_name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    config: Mapped[dict] = mapped_column(JSONB, default=dict)  # per-workspace settings, e.g. allowed domains
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = created_col()


class Agent(Base):
    __tablename__ = "agents"
    __table_args__ = (UniqueConstraint("workspace_id", "name"),)

    id: Mapped[str] = uuid_pk()
    workspace_id: Mapped[str] = uuid_fk("workspaces.id", ondelete="CASCADE")
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[str | None] = uuid_fk("users.id", nullable=True, ondelete="SET NULL", index=False)
    created_at: Mapped[datetime] = created_col()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    versions: Mapped[list["AgentVersion"]] = relationship(
        back_populates="agent", cascade="all, delete-orphan", order_by="AgentVersion.version"
    )


class AgentVersion(Base):
    """Immutable snapshot of an agent's configuration. Workflows pin a version when published."""

    __tablename__ = "agent_versions"
    __table_args__ = (UniqueConstraint("agent_id", "version"),)

    id: Mapped[str] = uuid_pk()
    agent_id: Mapped[str] = uuid_fk("agents.id", ondelete="CASCADE")
    version: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String(200), default="")
    system_instructions: Mapped[str] = mapped_column(Text)
    provider_config_id: Mapped[str | None] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("llm_provider_configs.id", ondelete="SET NULL"), nullable=True
    )
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)  # None -> provider default
    temperature: Mapped[float] = mapped_column(Float, default=0.2)
    max_tokens: Mapped[int] = mapped_column(Integer, default=1024)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=60)
    max_tool_iterations: Mapped[int] = mapped_column(Integer, default=5)
    created_by: Mapped[str | None] = uuid_fk("users.id", nullable=True, ondelete="SET NULL", index=False)
    created_at: Mapped[datetime] = created_col()

    agent: Mapped[Agent] = relationship(back_populates="versions")
    tools: Mapped[list["AgentToolAssignment"]] = relationship(cascade="all, delete-orphan")


class AgentToolAssignment(Base):
    __tablename__ = "agent_tool_assignments"

    agent_version_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("agent_versions.id", ondelete="CASCADE"), primary_key=True
    )
    tool_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("tools.id", ondelete="CASCADE"), primary_key=True
    )

    tool: Mapped[Tool] = relationship()


class Workflow(Base):
    __tablename__ = "workflows"

    id: Mapped[str] = uuid_pk()
    workspace_id: Mapped[str] = uuid_fk("workspaces.id", ondelete="CASCADE")
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[str | None] = uuid_fk("users.id", nullable=True, ondelete="SET NULL", index=False)
    created_at: Mapped[datetime] = created_col()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    versions: Mapped[list["WorkflowVersion"]] = relationship(
        back_populates="workflow", cascade="all, delete-orphan", order_by="WorkflowVersion.version"
    )


class WorkflowVersion(Base):
    """Steps and edges live in `definition`. Once published a version is immutable."""

    __tablename__ = "workflow_versions"
    __table_args__ = (UniqueConstraint("workflow_id", "version"),)

    id: Mapped[str] = uuid_pk()
    workflow_id: Mapped[str] = uuid_fk("workflows.id", ondelete="CASCADE")
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="draft")  # draft | published
    definition: Mapped[dict] = mapped_column(JSONB)
    created_by: Mapped[str | None] = uuid_fk("users.id", nullable=True, ondelete="SET NULL", index=False)
    created_at: Mapped[datetime] = created_col()
    published_at: Mapped[datetime | None] = ts_col()
    published_by: Mapped[str | None] = uuid_fk("users.id", nullable=True, ondelete="SET NULL", index=False)

    workflow: Mapped[Workflow] = relationship(back_populates="versions")


class WorkflowSchedule(Base):
    __tablename__ = "workflow_schedules"

    id: Mapped[str] = uuid_pk()
    workspace_id: Mapped[str] = uuid_fk("workspaces.id", ondelete="CASCADE")
    workflow_id: Mapped[str] = uuid_fk("workflows.id", ondelete="CASCADE")
    name: Mapped[str] = mapped_column(String(120))
    cron: Mapped[str] = mapped_column(String(64))
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    input: Mapped[dict] = mapped_column(JSONB, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    next_run_at: Mapped[datetime | None] = ts_col()
    last_run_at: Mapped[datetime | None] = ts_col()
    created_by: Mapped[str | None] = uuid_fk("users.id", nullable=True, ondelete="SET NULL", index=False)
    created_at: Mapped[datetime] = created_col()
