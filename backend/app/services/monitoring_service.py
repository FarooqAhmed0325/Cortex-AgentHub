import logging
from datetime import timedelta

import redis
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.context import RequestContext
from app.db.base import utcnow
from app.models import Agent, ApprovalRequest, Workflow, WorkflowRun
from app.services import run_service

logger = logging.getLogger("agenthub")
ACTIVE = ["pending", "queued", "running", "waiting_for_approval"]


def _status_counts(db: Session, workspace_id: str) -> dict[str, int]:
    rows = db.execute(select(WorkflowRun.status, func.count()).where(WorkflowRun.workspace_id == workspace_id)
                      .group_by(WorkflowRun.status)).all()
    counts = {s: 0 for s in [*ACTIVE, "completed", "failed", "rejected", "cancelled"]}
    counts.update({status: n for status, n in rows})
    return counts


def dashboard(db: Session, ctx: RequestContext) -> dict:
    ws = ctx.workspace.id
    today = utcnow().date()
    start = today - timedelta(days=6)
    rows = db.execute(
        select(func.date(WorkflowRun.created_at), WorkflowRun.status, func.count())
        .where(WorkflowRun.workspace_id == ws, WorkflowRun.created_at >= utcnow() - timedelta(days=7))
        .group_by(func.date(WorkflowRun.created_at), WorkflowRun.status)
    ).all()
    by_day = {(start + timedelta(days=i)).isoformat(): {"total": 0, "completed": 0, "failed": 0} for i in range(7)}
    for day, status, n in rows:
        bucket = by_day.get(day.isoformat())
        if bucket:
            bucket["total"] += n
            if status in ("completed", "failed"):
                bucket[status] += n
    recent = list(db.scalars(select(WorkflowRun).where(WorkflowRun.workspace_id == ws)
                             .order_by(WorkflowRun.created_at.desc()).limit(8)))
    return {
        "counts": _status_counts(db, ws),
        "pending_approvals": db.scalar(select(func.count()).select_from(ApprovalRequest).where(
            ApprovalRequest.workspace_id == ws, ApprovalRequest.status == "pending")) or 0,
        "agents": db.scalar(select(func.count()).select_from(Agent).where(Agent.workspace_id == ws)) or 0,
        "workflows": db.scalar(select(func.count()).select_from(Workflow).where(
            Workflow.workspace_id == ws, Workflow.is_archived.is_(False))) or 0,
        "runs_by_day": [{"date": d, **v} for d, v in by_day.items()],
        "recent_runs": run_service.runs_out(db, recent),
    }


def task_queue(db: Session, ctx: RequestContext) -> dict:
    settings = get_settings()
    broker_ok, depth, workers = False, None, []
    try:
        r = redis.Redis.from_url(settings.redis_url, socket_timeout=1, socket_connect_timeout=1)
        r.ping()
        broker_ok, depth = True, int(r.llen("celery"))
        if not settings.celery_task_always_eager:
            from app.workers.celery_app import celery_app

            reply = celery_app.control.ping(timeout=0.7) or []
            workers = sorted(name for item in reply for name in item)
    except Exception:
        logger.warning("Task queue broker check failed", exc_info=False)
    runs = list(db.scalars(select(WorkflowRun).where(WorkflowRun.workspace_id == ctx.workspace.id,
                                                     WorkflowRun.status.in_(ACTIVE))
                           .order_by(WorkflowRun.created_at).limit(100)))
    counts = _status_counts(db, ctx.workspace.id)
    return {"broker_ok": broker_ok, "queue_depth": depth, "workers": workers,
            "counts": {k: counts[k] for k in ACTIVE}, "items": run_service.runs_out(db, runs)}
