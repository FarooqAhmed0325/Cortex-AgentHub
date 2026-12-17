from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import ORM


class WorkflowCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)
    definition: dict[str, Any] | None = None


class DraftUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    definition: dict[str, Any]  # drafts may be incomplete; strict validation happens on publish


class ValidateIn(BaseModel):
    definition: dict[str, Any]


class ValidateOut(BaseModel):
    valid: bool
    errors: list[str]


class VersionOut(ORM):
    id: str
    version: int
    status: str
    created_at: datetime
    published_at: datetime | None


class WorkflowOut(BaseModel):
    id: str
    name: str
    description: str
    is_archived: bool
    created_at: datetime
    updated_at: datetime
    latest_published_version: int | None
    has_draft: bool
    step_count: int


class WorkflowDetailOut(WorkflowOut):
    versions: list[VersionOut]
    draft: dict[str, Any] | None
    published: dict[str, Any] | None


class RunTriggerIn(BaseModel):
    input: dict[str, Any] = Field(default_factory=dict)


class ScheduleCreate(BaseModel):
    workflow_id: str
    name: str = Field(min_length=1, max_length=120)
    cron: str = Field(min_length=5, max_length=64, description="5-field cron, e.g. '0 9 * * 1-5'")
    timezone: str = Field(default="UTC", max_length=64)
    input: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True


class ScheduleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    cron: str | None = Field(default=None, min_length=5, max_length=64)
    timezone: str | None = Field(default=None, max_length=64)
    input: dict[str, Any] | None = None
    is_active: bool | None = None


class ScheduleOut(ORM):
    id: str
    workflow_id: str
    name: str
    cron: str
    timezone: str
    input: dict
    is_active: bool
    next_run_at: datetime | None
    last_run_at: datetime | None
    created_at: datetime
    workflow_name: str | None = None
