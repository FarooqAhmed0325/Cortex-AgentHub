"""Celery tasks and the dispatch helper used by the API."""

import logging
from datetime import timedelta

from sqlalchemy import select, update

from app.core.config import get_settings
from app.db.base import session_scope, utcnow
from app.models import WorkflowRun
from app.orchestration.events import emit
from app.orchestration.executor import process_run
from app.workers.celery_app import celery_app

logger = logging.getLogger("agenthub.worker")


@celery_app.task(name="agenthub.process_run")
def process_run_task(run_id: str) -> str:
    """Start OR resume a run. Safe to deliver more than once: the executor claims the run atomically."""
    return process_run(run_id)


@celery_app.task(name="agenthub.dispatch_due_schedules")
def dispatch_due_schedules_task() -> int:
    from app.services.schedule_service import dispatch_due_schedules

    return dispatch_due_schedules()


@celery_app.task(name="agenthub.reconcile_runs")
def reconcile_runs_task() -> int:
    return reconcile_runs()


def dispatch_run(run_id: str) -> bool:
    """Enqueue a run for processing. Call AFTER the database transaction that made it runnable has committed.

    If the broker is unreachable the run stays `pending`/`queued` in PostgreSQL and the reconciler re-enqueues it.
    """
    try:
        process_run_task.apply_async(args=[run_id])
    except Exception:
        logger.exception("Could not enqueue run %s; reconciler will retry", run_id)
        return False
    with session_scope() as db:
        db.execute(
            update(WorkflowRun)
            .where(WorkflowRun.id == run_id, WorkflowRun.status == "pending")
            .values(status="queued", queued_at=utcnow())
        )
    return True


def reconcile_runs() -> int:
    """Self-healing sweep: re-enqueue runs stuck in pending/queued, and recover runs whose worker died."""
    s = get_settings()
    now = utcnow()
    to_dispatch: list[str] = []
    with session_scope() as db:
        stuck = db.scalars(
            select(WorkflowRun).where(
                WorkflowRun.status.in_(["pending", "queued"]),
                WorkflowRun.created_at < now - timedelta(seconds=s.stuck_queue_seconds),
                (WorkflowRun.queued_at.is_(None)) | (WorkflowRun.queued_at < now - timedelta(seconds=s.stuck_queue_seconds)),
            ).with_for_update(skip_locked=True)
        ).all()
        for run in stuck:
            run.queued_at = now
            to_dispatch.append(run.id)
        dead = db.scalars(
            select(WorkflowRun).where(
                WorkflowRun.status == "running",
                WorkflowRun.heartbeat_at < now - timedelta(seconds=s.stale_run_seconds),
            ).with_for_update(skip_locked=True)
        ).all()
        for run in dead:
            run.status, run.queued_at = "queued", now  # executor resumes from the last checkpoint
            emit(run.id, run.workspace_id, "run_recovered", "Worker heartbeat lost; run re-queued", db=db)
            to_dispatch.append(run.id)
    for run_id in to_dispatch:
        try:
            process_run_task.apply_async(args=[run_id])
        except Exception:
            logger.exception("Reconciler could not enqueue %s", run_id)
    return len(to_dispatch)
