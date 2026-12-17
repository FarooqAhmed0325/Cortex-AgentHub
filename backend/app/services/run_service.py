from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.context import RequestContext
from app.core.errors import AppError, bad_request, conflict, not_found
from app.db.base import utcnow
from app.models import (
    ApprovalRequest,
    RunEvent,
    StepExecution,
    User,
    Workflow,
    WorkflowRun,
    WorkflowVersion,
)
from app.orchestration.definition import WorkflowDefinition, validate_run_input
from app.orchestration.events import emit
from app.services import audit_service, workflow_service

TERMINAL = {"completed", "failed", "rejected", "cancelled"}


def create_run(
    db: Session,
    *,
    workflow: Workflow,
    version: WorkflowVersion,
    input_data: dict[str, Any],
    trigger: str = "manual",
    triggered_by: str | None = None,
    schedule_id: str | None = None,
    scheduled_for: datetime | None = None,
) -> WorkflowRun:
    settings = get_settings()
    defn = WorkflowDefinition.model_validate(version.definition)
    try:
        clean = validate_run_input(defn, input_data)
    except ValueError as exc:
        raise AppError(422, "invalid_input", str(exc)) from exc
    timeout = min(defn.limits.timeout_seconds or settings.default_run_timeout_seconds, settings.max_run_timeout_seconds)
    run = WorkflowRun(
        workspace_id=workflow.workspace_id, workflow_id=workflow.id, workflow_version_id=version.id,
        status="pending", trigger=trigger, triggered_by=triggered_by, schedule_id=schedule_id,
        scheduled_for=scheduled_for, input=clean, timeout_seconds=timeout,
    )
    db.add(run)
    db.flush()
    emit(run.id, run.workspace_id, "run_created", f"Run created ({trigger}) for '{workflow.name}' v{version.version}",
         db=db)
    return run


def trigger_run(db: Session, ctx: RequestContext, workflow_id: str, input_data: dict[str, Any]) -> WorkflowRun:
    wf = workflow_service.get_workflow(db, ctx, workflow_id)
    if wf.is_archived:
        raise bad_request("Archived workflows cannot be run")
    version = workflow_service.latest_published(wf)
    if version is None:
        raise bad_request("Publish the workflow before running it", "not_published")
    run = create_run(db, workflow=wf, version=version, input_data=input_data, triggered_by=ctx.user.id)
    audit_service.record(db, "run.trigger", ctx=ctx, resource_type="run", resource_id=run.id,
                         data={"workflow": wf.name, "version": version.version})
    return run


def _get(db: Session, ctx: RequestContext, run_id: str, lock: bool = False) -> WorkflowRun:
    q = select(WorkflowRun).where(WorkflowRun.id == run_id, WorkflowRun.workspace_id == ctx.workspace.id)
    if lock:
        q = q.with_for_update()
    run = db.scalar(q)
    if run is None:
        raise not_found("Run")
    return run


def runs_out(db: Session, runs: list[WorkflowRun]) -> list[dict]:
    wf_ids = {r.workflow_id for r in runs}
    ver_ids = {r.workflow_version_id for r in runs}
    user_ids = {r.triggered_by for r in runs if r.triggered_by}
    names = dict(db.execute(select(Workflow.id, Workflow.name).where(Workflow.id.in_(wf_ids))).all()) if wf_ids else {}
    vers = dict(db.execute(select(WorkflowVersion.id, WorkflowVersion.version)
                           .where(WorkflowVersion.id.in_(ver_ids))).all()) if ver_ids else {}
    users = dict(db.execute(select(User.id, User.full_name).where(User.id.in_(user_ids))).all()) if user_ids else {}
    return [
        {
            "id": r.id, "workflow_id": r.workflow_id, "workflow_name": names.get(r.workflow_id),
            "workflow_version": vers.get(r.workflow_version_id), "status": r.status, "trigger": r.trigger,
            "triggered_by": r.triggered_by, "triggered_by_name": users.get(r.triggered_by), "uses_mock": r.uses_mock,
            "current_step_id": r.current_step_id, "step_count": r.step_count, "retry_count": r.retry_count,
            "error": r.error, "created_at": r.created_at, "started_at": r.started_at, "finished_at": r.finished_at,
        }
        for r in runs
    ]


def list_runs(db: Session, ctx: RequestContext, *, status: str | None, workflow_id: str | None,
              limit: int, offset: int) -> tuple[list[dict], int]:
    q = select(WorkflowRun).where(WorkflowRun.workspace_id == ctx.workspace.id)
    if status:
        q = q.where(WorkflowRun.status.in_(status.split(",")))
    if workflow_id:
        q = q.where(WorkflowRun.workflow_id == workflow_id)
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    runs = list(db.scalars(q.order_by(WorkflowRun.created_at.desc()).limit(limit).offset(offset)))
    return runs_out(db, runs), total


def run_detail(db: Session, ctx: RequestContext, run_id: str) -> dict:
    run = db.scalar(
        select(WorkflowRun).where(WorkflowRun.id == run_id, WorkflowRun.workspace_id == ctx.workspace.id)
        .options(selectinload(WorkflowRun.step_executions).selectinload(StepExecution.attempts))
    )
    if run is None:
        raise not_found("Run")
    base = runs_out(db, [run])[0]
    approvals = list(db.scalars(select(ApprovalRequest).where(ApprovalRequest.run_id == run.id)
                                .order_by(ApprovalRequest.requested_at)))
    from app.services.approval_service import approvals_out

    version = db.get(WorkflowVersion, run.workflow_version_id)
    return {**base, "input": run.input, "output": run.output, "steps": run.step_executions,
            "approvals": approvals_out(db, approvals), "definition": version.definition if version else None}


def run_has_approvals(db: Session, ctx: RequestContext, run_id: str) -> bool:
    """Approvers may read the run behind an approval request even without general run access."""
    return db.scalar(select(ApprovalRequest.id).where(ApprovalRequest.run_id == run_id,
                                                      ApprovalRequest.workspace_id == ctx.workspace.id).limit(1)) is not None


def list_events(db: Session, ctx: RequestContext, run_id: str, after_id: int, limit: int) -> list[RunEvent]:
    _get(db, ctx, run_id)
    return list(db.scalars(select(RunEvent).where(RunEvent.run_id == run_id, RunEvent.id > after_id)
                           .order_by(RunEvent.id).limit(limit)))


def cancel_run(db: Session, ctx: RequestContext, run_id: str) -> WorkflowRun:
    run = _get(db, ctx, run_id, lock=True)
    if run.status in TERMINAL:
        raise conflict(f"Run is already {run.status}")
    if run.status == "running":
        run.cancel_requested = True  # the worker stops at the next checkpoint (between nodes / LLM iterations)
        emit(run.id, run.workspace_id, "cancel_requested", f"Cancellation requested by {ctx.user.full_name}", db=db)
    else:  # pending | queued | waiting_for_approval: nothing is executing, cancel immediately
        for ap in db.scalars(select(ApprovalRequest).where(ApprovalRequest.run_id == run.id,
                                                           ApprovalRequest.status == "pending")):
            ap.status = "cancelled"
        for se in db.scalars(select(StepExecution).where(StepExecution.run_id == run.id,
                                                         StepExecution.status == "waiting_for_approval")):
            se.status = "cancelled"
        run.status, run.finished_at, run.current_step_id = "cancelled", utcnow(), None
        emit(run.id, run.workspace_id, "run_cancelled", f"Run cancelled by {ctx.user.full_name}", db=db)
    audit_service.record(db, "run.cancel", ctx=ctx, resource_type="run", resource_id=run.id)
    return run


def retry_run(db: Session, ctx: RequestContext, run_id: str) -> WorkflowRun:
    """Re-queue a failed run. The executor continues from the failed step's checkpoint (completed steps are kept)."""
    run = _get(db, ctx, run_id, lock=True)
    if run.status != "failed":
        raise conflict("Only failed runs can be retried")
    run.status, run.error, run.finished_at = "queued", None, None
    run.cancel_requested, run.queued_at = False, utcnow()
    run.retry_count += 1
    emit(run.id, run.workspace_id, "run_retry", f"Retry #{run.retry_count} requested by {ctx.user.full_name}", db=db)
    audit_service.record(db, "run.retry", ctx=ctx, resource_type="run", resource_id=run.id)
    return run
