"""Celery application. Redis is only the transport; run state lives in PostgreSQL."""

from celery import Celery
from celery.signals import worker_process_init

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery("agenthub", broker=settings.redis_url, backend=None, include=["app.workers.tasks"])
celery_app.conf.update(
    task_always_eager=settings.celery_task_always_eager,
    task_eager_propagates=False,
    task_acks_late=True,  # message is re-delivered if a worker dies mid-task (execution is idempotent)
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 3600},
    task_time_limit=settings.max_run_timeout_seconds + 120,
    task_soft_time_limit=settings.max_run_timeout_seconds + 60,
    timezone="UTC",
    beat_schedule={
        "dispatch-due-schedules": {"task": "agenthub.dispatch_due_schedules", "schedule": 30.0},
        "reconcile-runs": {"task": "agenthub.reconcile_runs", "schedule": 60.0},
    },
)


@worker_process_init.connect
def _reset_after_fork(**_):
    """Connection pools must not be shared across forked worker processes."""
    from app.db.base import reset_engine
    from app.orchestration.executor import reset_checkpointer

    reset_engine()
    reset_checkpointer()
