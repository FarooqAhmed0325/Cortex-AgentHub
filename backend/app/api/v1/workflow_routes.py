"""Workflows, schedules, runs and approvals."""

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.v1.deps import get_ctx, require
from app.core.context import RequestContext
from app.core.errors import forbidden
from app.db.base import get_db
from app.schemas.common import Page, PathId
from app.schemas.runs import ApprovalOut, DecisionIn, EventOut, RunDetailOut, RunOut
from app.schemas.workflows import (
    DraftUpdate,
    RunTriggerIn,
    ScheduleCreate,
    ScheduleOut,
    ScheduleUpdate,
    ValidateIn,
    ValidateOut,
    WorkflowCreate,
    WorkflowDetailOut,
    WorkflowOut,
)
from app.services import approval_service, run_service, schedule_service, workflow_service
from app.workers.tasks import dispatch_run

router = APIRouter(tags=["workflows"])


# ---- workflows -------------------------------------------------------------------------------


@router.get("/workflows", response_model=list[WorkflowOut])
def list_workflows(include_archived: bool = Query(default=False), ctx: RequestContext = Depends(require("workflows:read")),
                   db: Session = Depends(get_db)):
    return [workflow_service.workflow_out(w) for w in workflow_service.list_workflows(db, ctx, include_archived)]


@router.post("/workflows", response_model=WorkflowDetailOut, status_code=201)
def create_workflow(payload: WorkflowCreate, ctx: RequestContext = Depends(require("workflows:write")),
                    db: Session = Depends(get_db)):
    wf = workflow_service.create_workflow(db, ctx, payload)
    db.commit()
    return workflow_service.workflow_detail_out(wf)


@router.post("/workflows/validate", response_model=ValidateOut)
def validate_workflow(payload: ValidateIn, ctx: RequestContext = Depends(require("workflows:write")),
                      db: Session = Depends(get_db)):
    errors = workflow_service.validation_errors(db, ctx, payload.definition)
    return ValidateOut(valid=not errors, errors=errors)


@router.get("/workflows/{workflow_id}", response_model=WorkflowDetailOut)
def get_workflow(workflow_id: PathId, ctx: RequestContext = Depends(require("workflows:read")),
                 db: Session = Depends(get_db)):
    return workflow_service.workflow_detail_out(workflow_service.get_workflow(db, ctx, workflow_id))


@router.put("/workflows/{workflow_id}/draft", response_model=WorkflowDetailOut)
def save_draft(workflow_id: PathId, payload: DraftUpdate, ctx: RequestContext = Depends(require("workflows:write")),
               db: Session = Depends(get_db)):
    wf = workflow_service.save_draft(db, ctx, workflow_id, payload)
    db.commit()
    return workflow_service.workflow_detail_out(wf)


@router.post("/workflows/{workflow_id}/publish", response_model=WorkflowDetailOut)
def publish_workflow(workflow_id: PathId, ctx: RequestContext = Depends(require("workflows:write")),
                     db: Session = Depends(get_db)):
    wf = workflow_service.publish(db, ctx, workflow_id)
    db.commit()
    return workflow_service.workflow_detail_out(wf)


@router.delete("/workflows/{workflow_id}", status_code=204)
def archive_workflow(workflow_id: PathId, ctx: RequestContext = Depends(require("workflows:write")),
                     db: Session = Depends(get_db)):
    workflow_service.archive(db, ctx, workflow_id)
    db.commit()
    return Response(status_code=204)


@router.post("/workflows/{workflow_id}/run", response_model=RunOut, status_code=202)
def run_workflow(workflow_id: PathId, payload: RunTriggerIn, ctx: RequestContext = Depends(require("workflows:trigger")),
                 db: Session = Depends(get_db)):
    run = run_service.trigger_run(db, ctx, workflow_id, payload.input)
    run_id = run.id
    db.commit()  # the run is durable BEFORE it is queued
    dispatch_run(run_id)
    db.expire_all()
    return run_service.runs_out(db, [run_service._get(db, ctx, run_id)])[0]


# ---- schedules -------------------------------------------------------------------------------


@router.get("/schedules", response_model=list[ScheduleOut])
def list_schedules(ctx: RequestContext = Depends(require("schedules:read")), db: Session = Depends(get_db)):
    return [schedule_service.schedule_out(db, s) for s in schedule_service.list_schedules(db, ctx)]


@router.post("/schedules", response_model=ScheduleOut, status_code=201)
def create_schedule(payload: ScheduleCreate, ctx: RequestContext = Depends(require("schedules:write")),
                    db: Session = Depends(get_db)):
    s = schedule_service.create_schedule(db, ctx, payload)
    db.commit()
    return schedule_service.schedule_out(db, s)


@router.patch("/schedules/{schedule_id}", response_model=ScheduleOut)
def update_schedule(schedule_id: PathId, payload: ScheduleUpdate,
                    ctx: RequestContext = Depends(require("schedules:write")), db: Session = Depends(get_db)):
    s = schedule_service.update_schedule(db, ctx, schedule_id, payload)
    db.commit()
    return schedule_service.schedule_out(db, s)


@router.delete("/schedules/{schedule_id}", status_code=204)
def delete_schedule(schedule_id: PathId, ctx: RequestContext = Depends(require("schedules:write")),
                    db: Session = Depends(get_db)):
    schedule_service.delete_schedule(db, ctx, schedule_id)
    db.commit()
    return Response(status_code=204)


# ---- runs ------------------------------------------------------------------------------------


def _can_read_run(db: Session, ctx: RequestContext, run_id: str) -> None:
    if ctx.can("runs:read"):
        return
    if ctx.can("approvals:read") and run_service.run_has_approvals(db, ctx, run_id):
        return
    raise forbidden()


@router.get("/workflow-runs", response_model=Page[RunOut])
def list_runs(status: str | None = Query(default=None), workflow_id: str | None = Query(default=None),
              limit: int = Query(default=25, ge=1, le=200), offset: int = Query(default=0, ge=0),
              ctx: RequestContext = Depends(require("runs:read")), db: Session = Depends(get_db)):
    items, total = run_service.list_runs(db, ctx, status=status, workflow_id=workflow_id, limit=limit, offset=offset)
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/workflow-runs/{run_id}", response_model=RunDetailOut)
def get_run(run_id: PathId, ctx: RequestContext = Depends(get_ctx), db: Session = Depends(get_db)):
    _can_read_run(db, ctx, run_id)
    return run_service.run_detail(db, ctx, run_id)


@router.get("/workflow-runs/{run_id}/events", response_model=list[EventOut])
def run_events(run_id: PathId, after_id: int = Query(default=0, ge=0), limit: int = Query(default=200, ge=1, le=500),
               ctx: RequestContext = Depends(get_ctx), db: Session = Depends(get_db)):
    _can_read_run(db, ctx, run_id)
    return run_service.list_events(db, ctx, run_id, after_id, limit)


@router.post("/workflow-runs/{run_id}/cancel", response_model=RunOut)
def cancel_run(run_id: PathId, ctx: RequestContext = Depends(require("runs:manage")), db: Session = Depends(get_db)):
    run = run_service.cancel_run(db, ctx, run_id)
    db.commit()
    return run_service.runs_out(db, [run])[0]


@router.post("/workflow-runs/{run_id}/retry", response_model=RunOut, status_code=202)
def retry_run(run_id: PathId, ctx: RequestContext = Depends(require("runs:manage")), db: Session = Depends(get_db)):
    run = run_service.retry_run(db, ctx, run_id)
    rid = run.id
    db.commit()
    dispatch_run(rid)
    db.expire_all()
    return run_service.runs_out(db, [run_service._get(db, ctx, rid)])[0]


# ---- approvals -------------------------------------------------------------------------------


@router.get("/approvals", response_model=Page[ApprovalOut])
def list_approvals(status: str | None = Query(default=None), limit: int = Query(default=25, ge=1, le=200),
                   offset: int = Query(default=0, ge=0), ctx: RequestContext = Depends(require("approvals:read")),
                   db: Session = Depends(get_db)):
    items, total = approval_service.list_approvals(db, ctx, status, limit, offset)
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/approvals/{approval_id}", response_model=ApprovalOut)
def get_approval(approval_id: PathId, ctx: RequestContext = Depends(require("approvals:read")),
                 db: Session = Depends(get_db)):
    return approval_service.get_approval(db, ctx, approval_id)


@router.post("/approvals/{approval_id}/decision", response_model=ApprovalOut)
def decide_approval(approval_id: PathId, payload: DecisionIn, ctx: RequestContext = Depends(require("approvals:decide")),
                    db: Session = Depends(get_db)):
    run_id = approval_service.decide(db, ctx, approval_id, payload.decision, payload.comment)
    db.commit()  # decision + "runnable again" are durable BEFORE the resume job is enqueued
    dispatch_run(run_id)
    db.expire_all()
    return approval_service.get_approval(db, ctx, approval_id)


__all__ = ["router", "datetime"]
