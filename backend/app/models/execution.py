"""Execution state: runs, step executions, attempts, approvals, events and audit logs."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, created_col, ts_col, uuid_fk, uuid_pk


class WorkflowRun(Base):
    """One execution of a specific, immutable workflow version. PostgreSQL is the source of truth."""

    __tablename__ = "workflow_runs"
    __table_args__ = (
        UniqueConstraint("schedule_id", "scheduled_for", name="uq_run_schedule_slot"),  # no duplicate cron runs
        Index("ix_runs_workspace_status", "workspace_id", "status"),
    )

    id: Mapped[str] = uuid_pk()
    workspace_id: Mapped[str] = uuid_fk("workspaces.id", ondelete="CASCADE")
    workflow_id: Mapped[str] = uuid_fk("workflows.id", ondelete="CASCADE")
    workflow_version_id: Mapped[str] = uuid_fk("workflow_versions.id")
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    trigger: Mapped[str] = mapped_column(String(16), default="manual")  # manual | schedule
    triggered_by: Mapped[str | None] = uuid_fk("users.id", nullable=True, ondelete="SET NULL", index=False)
    schedule_id: Mapped[str | None] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("workflow_schedules.id", ondelete="SET NULL"), nullable=True
    )
    scheduled_for: Mapped[datetime | None] = ts_col()
    input: Mapped[dict] = mapped_column(JSONB, default=dict)
    output: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    uses_mock: Mapped[bool] = mapped_column(Boolean, default=False)  # any step ran on the Mock provider
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    current_step_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    step_count: Mapped[int] = mapped_column(Integer, default=0)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=900)
    deadline_at: Mapped[datetime | None] = ts_col()
    heartbeat_at: Mapped[datetime | None] = ts_col()
    created_at: Mapped[datetime] = created_col()
    queued_at: Mapped[datetime | None] = ts_col()
    started_at: Mapped[datetime | None] = ts_col()
    finished_at: Mapped[datetime | None] = ts_col()

    step_executions: Mapped[list["StepExecution"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="StepExecution.created_at"
    )


class StepExecution(Base):
    __tablename__ = "step_executions"
    __table_args__ = (UniqueConstraint("run_id", "step_id", "iteration"),)

    id: Mapped[str] = uuid_pk()
    run_id: Mapped[str] = uuid_fk("workflow_runs.id", ondelete="CASCADE")
    step_id: Mapped[str] = mapped_column(String(64))
    step_name: Mapped[str] = mapped_column(String(160))
    step_type: Mapped[str] = mapped_column(String(16))  # agent | approval
    iteration: Mapped[int] = mapped_column(Integer, default=1)  # >1 when a rejection loops back
    status: Mapped[str] = mapped_column(String(32), default="pending")
    input: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    output: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = created_col()
    started_at: Mapped[datetime | None] = ts_col()
    finished_at: Mapped[datetime | None] = ts_col()

    run: Mapped[WorkflowRun] = relationship(back_populates="step_executions")
    attempts: Mapped[list["ExecutionAttempt"]] = relationship(
        back_populates="step_execution", cascade="all, delete-orphan", order_by="ExecutionAttempt.attempt_no"
    )


class ExecutionAttempt(Base):
    __tablename__ = "execution_attempts"
    __table_args__ = (UniqueConstraint("step_execution_id", "attempt_no"),)

    id: Mapped[str] = uuid_pk()
    step_execution_id: Mapped[str] = uuid_fk("step_executions.id", ondelete="CASCADE")
    attempt_no: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="running")  # running | succeeded | failed
    provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_mock: Mapped[bool] = mapped_column(Boolean, default=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    trace: Mapped[list | None] = mapped_column(JSONB, nullable=True)  # sanitized LLM/tool call trace
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = created_col()
    finished_at: Mapped[datetime | None] = ts_col()

    step_execution: Mapped[StepExecution] = relationship(back_populates="attempts")


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"
    __table_args__ = (UniqueConstraint("step_execution_id"),)  # one request per approval step execution

    id: Mapped[str] = uuid_pk()
    workspace_id: Mapped[str] = uuid_fk("workspaces.id", ondelete="CASCADE")
    run_id: Mapped[str] = uuid_fk("workflow_runs.id", ondelete="CASCADE")
    step_execution_id: Mapped[str] = uuid_fk("step_executions.id", ondelete="CASCADE")
    step_id: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    title: Mapped[str] = mapped_column(String(200))
    instructions: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[str] = mapped_column(Text, default="")  # the agent output under review
    requested_at: Mapped[datetime] = created_col()
    decided_by: Mapped[str | None] = uuid_fk("users.id", nullable=True, ondelete="SET NULL", index=False)
    decided_at: Mapped[datetime | None] = ts_col()
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)

    run: Mapped[WorkflowRun] = relationship()


class RunEvent(Base):
    """Ordered per-run timeline (what the monitoring UI and polling clients read)."""

    __tablename__ = "run_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = uuid_fk("workflow_runs.id", ondelete="CASCADE")
    workspace_id: Mapped[str] = uuid_fk("workspaces.id", ondelete="CASCADE")
    type: Mapped[str] = mapped_column(String(48))
    step_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    message: Mapped[str] = mapped_column(Text, default="")
    data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = created_col()


class AuditLog(Base):
    """Append-only security / user-action trail. Sensitive values are redacted before insert."""

    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_workspace_created", "workspace_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    workspace_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), nullable=True, index=True)
    actor_user_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), nullable=True)
    actor_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    action: Mapped[str] = mapped_column(String(64), index=True)
    resource_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = created_col()
