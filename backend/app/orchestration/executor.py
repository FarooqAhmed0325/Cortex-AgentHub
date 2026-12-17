"""Durable run executor. PostgreSQL (workflow_runs & friends) is the source of truth; the LangGraph checkpoint
(thread_id == run_id) holds only the engine's position inside the graph.

Lifecycle handled here:
  claim (queued -> running, conditional UPDATE => idempotent under duplicate Celery delivery)
  -> start fresh | resume after approval | continue/retry from the last checkpoint
  -> paused for approval (worker released) | completed | rejected | failed | cancelled
"""

import logging
from datetime import timedelta
from typing import Any

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.errors import GraphRecursionError
from langgraph.types import Command
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from sqlalchemy import func, select, update

from app.core.config import get_settings
from app.db.base import session_scope, utcnow
from app.models import ApprovalRequest, StepExecution, WorkflowRun, WorkflowVersion
from app.orchestration.compiler import compile_workflow
from app.orchestration.events import emit
from app.orchestration.nodes import RunCancelled, RunContext, RunTimeout, StepFailed

logger = logging.getLogger("agenthub.engine")

_pool: ConnectionPool | None = None
_saver: PostgresSaver | None = None


def get_checkpointer() -> PostgresSaver:
    """Process-wide Postgres checkpointer (created lazily, so it is safe after a Celery fork)."""
    global _pool, _saver
    if _saver is None:
        _pool = ConnectionPool(
            get_settings().psycopg_url, min_size=1, max_size=4, open=True,
            kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": 0},
        )
        saver = PostgresSaver(_pool)
        saver.setup()  # idempotent: creates LangGraph's checkpoint tables if missing
        _saver = saver
    return _saver


def reset_checkpointer() -> None:
    global _pool, _saver
    if _pool is not None:
        _pool.close()
    _pool, _saver = None, None


# ---- public entry point --------------------------------------------------------------------


def process_run(run_id: str) -> str:
    """Advance a run as far as possible. Returns a short outcome string (also used by tests)."""
    if not _claim(run_id):
        return "skipped"
    try:
        return _drive(run_id)
    except RunCancelled:
        _finish_run(run_id, "cancelled", event="run_cancelled", message="Run cancelled")
        return "cancelled"
    except RunTimeout:
        _finish_run(run_id, "failed", error="Run exceeded its time limit", event="run_failed",
                    message="Run exceeded its time limit")
        return "failed"
    except StepFailed as exc:
        _finish_run(run_id, "failed", error=str(exc), event="run_failed", message=str(exc))
        return "failed"
    except GraphRecursionError:
        msg = "Workflow exceeded the maximum number of steps"
        _finish_run(run_id, "failed", error=msg, event="run_failed", message=msg)
        return "failed"
    except Exception as exc:
        logger.exception("Run %s crashed", run_id)
        msg = f"Internal error: {type(exc).__name__}"
        _finish_run(run_id, "failed", error=msg, event="run_failed", message=msg)
        return "failed"


# ---- internals -----------------------------------------------------------------------------


def _claim(run_id: str) -> bool:
    """Atomically move pending/queued -> running. A duplicate delivery finds nothing to claim and exits."""
    now = utcnow()
    with session_scope() as db:
        run = db.get(WorkflowRun, run_id)
        if run is None:
            return False
        first_start = run.started_at is None
        res = db.execute(
            update(WorkflowRun)
            .where(WorkflowRun.id == run_id, WorkflowRun.status.in_(["pending", "queued"]))
            .values(
                status="running",
                started_at=func.coalesce(WorkflowRun.started_at, now),
                heartbeat_at=now,
                # the timeout bounds each active processing segment; time spent waiting for a human is excluded
                deadline_at=now + timedelta(seconds=run.timeout_seconds),
            )
            .returning(WorkflowRun.id)
        )
        if res.first() is None:
            return False
        emit(run_id, run.workspace_id, "run_started" if first_start else "run_resumed",
             "Run started" if first_start else "Run resumed", db=db)
        return True


def _pending_interrupt(snapshot: Any) -> dict | None:
    for task in snapshot.tasks:
        if task.interrupts:
            return task.interrupts[0].value
    return None


def _drive(run_id: str) -> str:
    settings = get_settings()
    with session_scope() as db:
        run = db.get(WorkflowRun, run_id)
        definition = db.get(WorkflowVersion, run.workflow_version_id).definition
        run_input, workspace_id = run.input, run.workspace_id
    ctx = RunContext(run_id=run_id, workspace_id=workspace_id)
    graph = compile_workflow(definition, ctx, get_checkpointer())
    config = {"configurable": {"thread_id": run_id}, "recursion_limit": settings.max_step_executions_per_run * 3 + 10}

    snapshot = graph.get_state(config)
    payload = _pending_interrupt(snapshot)
    if payload is not None:
        decision = _load_decision(run_id, payload)
        if decision is None:  # duplicate delivery before any decision exists: go back to waiting
            _set_waiting(run_id)
            return "waiting"
        result = graph.invoke(Command(resume=decision), config)
    elif snapshot.next:  # retry of a failed node, or recovery after a worker crash
        result = graph.invoke(None, config)
    elif not snapshot.values:  # brand-new run
        result = graph.invoke(
            {"input": run_input, "outputs": {}, "decisions": {}, "iterations": {}, "final": "", "feedback": "",
             "outcome": ""},
            config,
        )
    else:  # graph already finished; just finalize
        result = snapshot.values

    interrupts = result.get("__interrupt__") if isinstance(result, dict) else None
    if interrupts:
        return _enter_waiting(run_id, interrupts[0].value)
    return _complete(run_id, result)


def _load_decision(run_id: str, payload: dict) -> dict | None:
    with session_scope() as db:
        row = db.execute(
            select(ApprovalRequest)
            .join(StepExecution, StepExecution.id == ApprovalRequest.step_execution_id)
            .where(
                ApprovalRequest.run_id == run_id,
                StepExecution.step_id == payload["step_id"],
                StepExecution.iteration == payload["iteration"],
                ApprovalRequest.status.in_(["approved", "rejected"]),
            )
        ).scalar_one_or_none()
        if row is None:
            return None
        return {"decision": row.status, "comment": row.comment or "", "reviewer_id": row.decided_by}


def _enter_waiting(run_id: str, payload: dict) -> str:
    """Persist the pause (idempotent) and release the worker. No process waits for the human."""
    with session_scope() as db:
        run = db.get(WorkflowRun, run_id, with_for_update=True)
        if run.status != "running":
            return run.status
        se = db.scalar(
            select(StepExecution).where(
                StepExecution.run_id == run_id, StepExecution.step_id == payload["step_id"],
                StepExecution.iteration == payload["iteration"],
            )
        )
        if se is None:
            se = StepExecution(
                run_id=run_id, step_id=payload["step_id"], step_name=payload["step_name"], step_type="approval",
                iteration=payload["iteration"], started_at=utcnow(), input={"content": payload["content"]},
            )
            db.add(se)
            db.flush()
        if run.cancel_requested:
            se.status = "cancelled"
            run.status, run.finished_at = "cancelled", utcnow()
            emit(run_id, run.workspace_id, "run_cancelled", "Run cancelled", db=db)
            return "cancelled"
        se.status = "waiting_for_approval"
        existing = db.scalar(select(ApprovalRequest).where(ApprovalRequest.step_execution_id == se.id))
        if existing is None:
            db.add(
                ApprovalRequest(
                    workspace_id=run.workspace_id, run_id=run_id, step_execution_id=se.id,
                    step_id=payload["step_id"], title=payload["title"],
                    instructions=payload.get("instructions", ""), content=payload.get("content", ""),
                )
            )
        run.status = "waiting_for_approval"
        run.current_step_id = payload["step_id"]
        emit(run_id, run.workspace_id, "approval_requested", f"Approval requested: {payload['title']}",
             step_id=payload["step_id"], db=db)
    return "waiting"


def _set_waiting(run_id: str) -> None:
    with session_scope() as db:
        db.execute(
            update(WorkflowRun).where(WorkflowRun.id == run_id, WorkflowRun.status == "running")
            .values(status="waiting_for_approval")
        )


def _complete(run_id: str, result: dict) -> str:
    if result.get("outcome") == "rejected":
        _finish_run(run_id, "rejected", error="Rejected by a human reviewer", event="run_rejected",
                    message="Run ended: rejected by a human reviewer",
                    output={"text": result.get("final", ""), "steps": result.get("outputs", {})})
        return "rejected"
    _finish_run(run_id, "completed", output={"text": result.get("final", ""), "steps": result.get("outputs", {})},
                event="run_completed", message="Run completed")
    return "completed"


def _finish_run(run_id: str, status: str, *, event: str, message: str, error: str | None = None,
                output: dict | None = None) -> None:
    """Conditional on status == running so a user cancellation is never overwritten."""
    with session_scope() as db:
        res = db.execute(
            update(WorkflowRun)
            .where(WorkflowRun.id == run_id, WorkflowRun.status == "running")
            .values(status=status, error=error, output=output, finished_at=utcnow(), current_step_id=None)
            .returning(WorkflowRun.workspace_id)
        )
        row = res.first()
        if row is not None:
            emit(run_id, row[0], event, message, db=db)
