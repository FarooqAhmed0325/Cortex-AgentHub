from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORM


class AttemptOut(ORM):
    id: str
    attempt_no: int
    status: str
    provider: str | None
    model: str | None
    is_mock: bool
    prompt_tokens: int
    completion_tokens: int
    trace: list | None
    error: str | None
    started_at: datetime
    finished_at: datetime | None


class StepExecutionOut(ORM):
    id: str
    step_id: str
    step_name: str
    step_type: str
    iteration: int
    status: str
    input: dict | None
    output: dict | None
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None
    attempts: list[AttemptOut] = []


class RunOut(ORM):
    id: str
    workflow_id: str
    workflow_name: str | None = None
    workflow_version: int | None = None
    status: str
    trigger: str
    triggered_by: str | None
    triggered_by_name: str | None = None
    uses_mock: bool
    current_step_id: str | None
    step_count: int
    retry_count: int
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class ApprovalOut(ORM):
    id: str
    run_id: str
    step_id: str
    status: str
    title: str
    instructions: str
    content: str
    requested_at: datetime
    decided_at: datetime | None
    decided_by: str | None
    decided_by_name: str | None = None
    comment: str | None
    workflow_name: str | None = None


class RunDetailOut(RunOut):
    input: dict
    output: dict | None
    steps: list[StepExecutionOut]
    approvals: list[ApprovalOut]
    definition: dict[str, Any] | None = None


class EventOut(ORM):
    id: int
    type: str
    step_id: str | None
    message: str
    data: dict | None
    created_at: datetime


class DecisionIn(BaseModel):
    decision: Literal["approve", "reject"]
    comment: str = Field(default="", max_length=4000)


class AuditOut(ORM):
    id: int
    actor_user_id: str | None
    actor_email: str | None
    action: str
    resource_type: str | None
    resource_id: str | None
    data: dict | None
    ip_address: str | None
    created_at: datetime


class QueueOut(BaseModel):
    broker_ok: bool
    queue_depth: int | None
    workers: list[str]
    counts: dict[str, int]
    items: list[RunOut]


class RunsByDayOut(BaseModel):
    date: str
    total: int
    completed: int
    failed: int
    other: int


class DashboardOut(BaseModel):
    counts: dict[str, int]
    pending_approvals: int
    agents: int
    workflows: int
    runs_by_day: list[RunsByDayOut]
    recent_runs: list[RunOut]
