import logging
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from croniter import croniter
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.context import RequestContext
from app.core.errors import bad_request, not_found
from app.db.base import session_scope, utcnow
from app.models import Workflow, WorkflowSchedule
from app.schemas.workflows import ScheduleCreate, ScheduleUpdate
from app.services import audit_service, run_service, workflow_service

logger = logging.getLogger("agenthub.schedules")


def compute_next(cron: str, tz_name: str, after: datetime) -> datetime:
    try:
        tz = ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        raise bad_request(f"Unknown timezone '{tz_name}'") from None
    if not croniter.is_valid(cron) or len(cron.split()) != 5:
        raise bad_request("Invalid cron expression (use 5 fields, e.g. '0 9 * * 1-5')")
    return croniter(cron, after.astimezone(tz)).get_next(datetime).astimezone(after.tzinfo)


def schedule_out(db: Session, s: WorkflowSchedule) -> dict:
    name = db.scalar(select(Workflow.name).where(Workflow.id == s.workflow_id))
    return {
        "id": s.id, "workflow_id": s.workflow_id, "workflow_name": name, "name": s.name, "cron": s.cron,
        "timezone": s.timezone, "input": s.input, "is_active": s.is_active, "next_run_at": s.next_run_at,
        "last_run_at": s.last_run_at, "created_at": s.created_at,
    }


def _get(db: Session, ctx: RequestContext, schedule_id: str) -> WorkflowSchedule:
    s = db.scalar(select(WorkflowSchedule).where(WorkflowSchedule.id == schedule_id,
                                                 WorkflowSchedule.workspace_id == ctx.workspace.id))
    if s is None:
        raise not_found("Schedule")
    return s


def list_schedules(db: Session, ctx: RequestContext) -> list[WorkflowSchedule]:
    return list(db.scalars(select(WorkflowSchedule).where(WorkflowSchedule.workspace_id == ctx.workspace.id)
                           .order_by(WorkflowSchedule.created_at.desc())))


def create_schedule(db: Session, ctx: RequestContext, payload: ScheduleCreate) -> WorkflowSchedule:
    wf = workflow_service.get_workflow(db, ctx, payload.workflow_id)
    if workflow_service.latest_published(wf) is None:
        raise bad_request("Publish the workflow before scheduling it", "not_published")
    nxt = compute_next(payload.cron, payload.timezone, utcnow())
    s = WorkflowSchedule(workspace_id=ctx.workspace.id, workflow_id=wf.id, name=payload.name, cron=payload.cron.strip(),
                         timezone=payload.timezone, input=payload.input, is_active=payload.is_active,
                         next_run_at=nxt, created_by=ctx.user.id)
    db.add(s)
    db.flush()
    audit_service.record(db, "schedule.create", ctx=ctx, resource_type="schedule", resource_id=s.id,
                         data={"workflow": wf.name, "cron": s.cron, "timezone": s.timezone})
    return s


def update_schedule(db: Session, ctx: RequestContext, schedule_id: str, payload: ScheduleUpdate) -> WorkflowSchedule:
    s = _get(db, ctx, schedule_id)
    for field in ("name", "input", "is_active"):
        v = getattr(payload, field)
        if v is not None:
            setattr(s, field, v)
    if payload.cron is not None:
        s.cron = payload.cron.strip()
    if payload.timezone is not None:
        s.timezone = payload.timezone
    s.next_run_at = compute_next(s.cron, s.timezone, utcnow()) if s.is_active else None
    audit_service.record(db, "schedule.update", ctx=ctx, resource_type="schedule", resource_id=s.id,
                         data=payload.model_dump(exclude_unset=True))
    return s


def delete_schedule(db: Session, ctx: RequestContext, schedule_id: str) -> None:
    s = _get(db, ctx, schedule_id)
    audit_service.record(db, "schedule.delete", ctx=ctx, resource_type="schedule", resource_id=s.id,
                         data={"name": s.name})
    db.delete(s)


def dispatch_due_schedules() -> int:
    """Called by Celery beat. Creates one run per due slot; a unique (schedule_id, scheduled_for) constraint
    plus row locks make it safe if beat fires twice or two beats run. Missed slots are skipped, not replayed."""
    from app.workers.tasks import dispatch_run

    created: list[str] = []
    now = utcnow()
    with session_scope() as db:
        due = db.scalars(
            select(WorkflowSchedule).where(WorkflowSchedule.is_active.is_(True), WorkflowSchedule.next_run_at <= now)
            .with_for_update(skip_locked=True).limit(50)
        ).all()
        for s in due:
            slot = s.next_run_at
            wf = db.get(Workflow, s.workflow_id)
            version = None
            if wf is not None and not wf.is_archived:
                from sqlalchemy.orm import selectinload

                wf = db.scalar(select(Workflow).where(Workflow.id == wf.id).options(selectinload(Workflow.versions)))
                version = workflow_service.latest_published(wf)
            if version is not None:
                try:
                    with db.begin_nested():
                        run = run_service.create_run(db, workflow=wf, version=version, input_data=s.input,
                                                     trigger="schedule", triggered_by=s.created_by,
                                                     schedule_id=s.id, scheduled_for=slot)
                    created.append(run.id)
                    s.last_run_at = now
                except IntegrityError:
                    logger.info("Schedule %s slot %s already dispatched", s.id, slot)
                except Exception:
                    logger.exception("Schedule %s could not create a run", s.id)
            s.next_run_at = compute_next(s.cron, s.timezone, max(now, slot))
    for run_id in created:
        dispatch_run(run_id)
    return len(created)
