"""LangGraph node implementations for workflow steps.

Important LangGraph semantics (verified in tests): when a node that called `interrupt()` is resumed, the node body
runs again from the top. So an approval node must perform NO side effects before `interrupt()`.
Each database write here uses its own short transaction so progress is visible to pollers immediately and
survives a worker crash.
"""

import json
import logging
import time
from dataclasses import dataclass
from typing import Any

from langgraph.types import interrupt
from sqlalchemy import select

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.base import session_scope, utcnow
from app.llm.base import ProviderError
from app.llm.factory import DEFAULT_MODELS, build_provider
from app.models import (
    Agent,
    AgentToolAssignment,
    AgentVersion,
    ExecutionAttempt,
    LLMProviderConfig,
    StepExecution,
    Tool,
    WorkflowRun,
)
from app.orchestration.events import emit
from app.orchestration.runtime import run_agent, system_prompt_for
from app.orchestration.templating import render
from app.tools.registry import ToolExecutor, ToolResult

logger = logging.getLogger("agenthub.engine")


class RunCancelled(Exception):
    pass


class RunTimeout(Exception):
    pass


class StepFailed(Exception):
    pass


@dataclass
class RunContext:
    run_id: str
    workspace_id: str


# ---- shared helpers ------------------------------------------------------------------------


def touch_and_check(run_id: str) -> None:
    """Heartbeat + cooperative cancellation / deadline check. Called at node start and every LLM iteration."""
    with session_scope() as db:
        run = db.get(WorkflowRun, run_id)
        if run is None or run.cancel_requested or run.status == "cancelled":
            raise RunCancelled()
        if run.deadline_at and utcnow() > run.deadline_at:
            raise RunTimeout()
        run.heartbeat_at = utcnow()


def _begin_step(ctx: RunContext, step: dict, iteration: int, step_input: dict) -> str:
    """Get-or-create the StepExecution (idempotent across crashes/retries). Enforces the step limit."""
    settings = get_settings()
    with session_scope() as db:
        run = db.get(WorkflowRun, ctx.run_id)
        run.step_count += 1
        run.current_step_id = step["id"]
        if run.step_count > settings.max_step_executions_per_run:
            raise StepFailed(f"Step execution limit ({settings.max_step_executions_per_run}) exceeded")
        se = db.scalar(
            select(StepExecution).where(
                StepExecution.run_id == ctx.run_id, StepExecution.step_id == step["id"],
                StepExecution.iteration == iteration,
            )
        )
        if se is None:
            se = StepExecution(
                run_id=ctx.run_id, step_id=step["id"], step_name=step["name"], step_type=step["type"],
                iteration=iteration,
            )
            db.add(se)
        se.status = "running"
        se.error = None
        se.finished_at = None
        se.input = step_input
        se.started_at = se.started_at or utcnow()
        db.flush()
        emit(ctx.run_id, ctx.workspace_id, "step_started", f"Step '{step['name']}' started",
             step_id=step["id"], data={"iteration": iteration}, db=db)
        return se.id


def _finish_step(ctx: RunContext, se_id: str, status: str, *, output: dict | None = None, error: str | None = None,
                 event: str, message: str, step_id: str) -> None:
    with session_scope() as db:
        se = db.get(StepExecution, se_id)
        se.status = status
        se.output = output
        se.error = error
        se.finished_at = utcnow()
        emit(ctx.run_id, ctx.workspace_id, event, message, step_id=step_id, db=db)


def _start_attempt(se_id: str) -> tuple[str, int]:
    with session_scope() as db:
        last = db.scalar(
            select(ExecutionAttempt.attempt_no).where(ExecutionAttempt.step_execution_id == se_id)
            .order_by(ExecutionAttempt.attempt_no.desc()).limit(1)
        )
        att = ExecutionAttempt(step_execution_id=se_id, attempt_no=(last or 0) + 1)
        db.add(att)
        db.flush()
        return att.id, att.attempt_no


def _finish_attempt(att_id: str, run_id: str, *, ok: bool, error: str | None = None, result=None) -> None:
    with session_scope() as db:
        att = db.get(ExecutionAttempt, att_id)
        att.status = "succeeded" if ok else "failed"
        att.error = error[:2000] if error else None
        att.finished_at = utcnow()
        if result is not None:
            att.provider, att.model, att.is_mock = result.provider, result.model, result.is_mock
            att.prompt_tokens, att.completion_tokens = result.prompt_tokens, result.completion_tokens
            att.trace = result.trace
            if result.is_mock:
                db.get(WorkflowRun, run_id).uses_mock = True


# ---- agent step ----------------------------------------------------------------------------


@dataclass
class _AgentConfig:
    system_prompt: str
    provider: Any
    model: str
    temperature: float
    max_tokens: int
    timeout: int
    max_tool_iterations: int
    tools: ToolExecutor


def _load_agent_config(ctx: RunContext, step: dict) -> _AgentConfig:
    with session_scope() as db:
        agent = db.get(Agent, step["agent_id"])
        if agent is None or agent.workspace_id != ctx.workspace_id:  # workspace isolation
            raise AppError(400, "agent_missing", "Agent not found in this workspace")
        if not agent.is_active:
            raise AppError(400, "agent_inactive", f"Agent '{agent.name}' is deactivated")
        version = db.scalar(
            select(AgentVersion).where(
                AgentVersion.agent_id == agent.id,
                AgentVersion.version == (step.get("agent_version") or agent.current_version),
            )
        )
        if version is None:
            raise AppError(400, "agent_version_missing", "Pinned agent version not found")
        cfg = db.get(LLMProviderConfig, version.provider_config_id) if version.provider_config_id else None
        if cfg is None or cfg.workspace_id != ctx.workspace_id or not cfg.is_active:
            raise AppError(400, "provider_unavailable", f"Agent '{agent.name}' has no active LLM provider")
        provider = build_provider(cfg)
        rows = db.execute(
            select(Tool.name, Tool.config)
            .join(AgentToolAssignment, AgentToolAssignment.tool_id == Tool.id)
            .where(
                AgentToolAssignment.agent_version_id == version.id,
                Tool.workspace_id == ctx.workspace_id,
                Tool.is_enabled.is_(True),
            )
        ).all()
        return _AgentConfig(
            system_prompt=system_prompt_for(version.role, version.system_instructions),
            provider=provider,
            model=version.model or cfg.default_model or DEFAULT_MODELS.get(cfg.provider, ""),
            temperature=version.temperature,
            max_tokens=version.max_tokens,
            timeout=version.timeout_seconds,
            max_tool_iterations=version.max_tool_iterations,
            tools=ToolExecutor({name: config or {} for name, config in rows}),
        )


def _build_prompt(step: dict, state: dict) -> str:
    template = step.get("prompt") or ""
    if not template.strip():
        prompt = (
            f"Workflow input:\n{json.dumps(state.get('input', {}), indent=2)}\n\n"
            f"Previous step output:\n{state.get('final', '')}"
        )
    else:
        prompt = render(template, state)
    if state.get("feedback") and "{{feedback}}" not in template:
        prompt += f"\n\nA human reviewer rejected the previous attempt with this feedback:\n{state['feedback']}"
    return prompt


def make_agent_node(step: dict, ctx: RunContext):
    settings = get_settings()

    def node(state: dict) -> dict:
        touch_and_check(ctx.run_id)
        sid = step["id"]
        iteration = state.get("iterations", {}).get(sid, 0) + 1
        prompt = _build_prompt(step, state)
        se_id = _begin_step(ctx, step, iteration, {"prompt": prompt})

        retry = step.get("retry") or {}
        max_attempts = min(int(retry.get("max_attempts", 2)), settings.max_step_attempts)
        backoff = float(retry.get("backoff_seconds", 2))
        last_error = "unknown error"
        for n in range(1, max_attempts + 1):
            att_id, att_no = _start_attempt(se_id)
            try:
                cfg = _load_agent_config(ctx, step)
                result = run_agent(
                    provider=cfg.provider, model=cfg.model, system_prompt=cfg.system_prompt, user_prompt=prompt,
                    temperature=cfg.temperature, max_tokens=cfg.max_tokens, timeout=cfg.timeout, tools=cfg.tools,
                    max_iterations=cfg.max_tool_iterations,
                    on_iteration=lambda: touch_and_check(ctx.run_id),
                    on_tool=lambda name, res, _sid=sid: _log_tool(ctx, _sid, name, res),
                )
            except (RunCancelled, RunTimeout):
                _finish_attempt(att_id, ctx.run_id, ok=False, error="interrupted (cancelled or timed out)")
                raise
            except ProviderError as exc:
                retryable, last_error = exc.retryable, str(exc)
            except AppError as exc:
                retryable, last_error = False, exc.message
            except Exception as exc:  # unexpected: record it, do not retry blindly
                logger.exception("Unexpected error in step %s", sid)
                retryable, last_error = False, f"Unexpected error: {type(exc).__name__}"
            else:
                _finish_attempt(att_id, ctx.run_id, ok=True, result=result)
                _finish_step(
                    ctx, se_id, "succeeded", output={"text": result.text, "mock": result.is_mock},
                    event="step_succeeded", message=f"Step '{step['name']}' succeeded", step_id=sid,
                )
                return {
                    "outputs": {sid: result.text},
                    "final": result.text,
                    "iterations": {sid: iteration},
                    "feedback": "",
                }
            _finish_attempt(att_id, ctx.run_id, ok=False, error=last_error)
            if retryable and n < max_attempts:
                delay = min(backoff * (2 ** (n - 1)), settings.max_retry_backoff_seconds)
                emit(ctx.run_id, ctx.workspace_id, "step_retry",
                     f"Attempt {att_no} failed ({last_error}); retrying in {delay:.0f}s",
                     step_id=sid, data={"attempt": att_no})
                time.sleep(delay)
                touch_and_check(ctx.run_id)
                continue
            break
        _finish_step(ctx, se_id, "failed", error=last_error, event="step_failed",
                     message=f"Step '{step['name']}' failed: {last_error}", step_id=sid)
        raise StepFailed(f"Step '{step['name']}' failed: {last_error}")

    return node


def _log_tool(ctx: RunContext, step_id: str, name: str, res: ToolResult) -> None:
    kind = "tool_denied" if res.denied else "tool_invoked"
    emit(ctx.run_id, ctx.workspace_id, kind, f"Tool '{name}' {'ok' if res.ok else 'returned an error'}",
         step_id=step_id, data={"tool": name, "ok": res.ok, "duration_ms": res.duration_ms})


# ---- approval step -------------------------------------------------------------------------


def make_approval_node(step: dict, ctx: RunContext):
    def node(state: dict) -> dict:
        touch_and_check(ctx.run_id)
        sid = step["id"]
        iteration = state.get("iterations", {}).get(sid, 0) + 1
        content = render(step.get("content_template") or "{{last_output}}", state)
        # ---- NO side effects above this line: on resume this body runs again from the top. ----
        decision = interrupt(
            {
                "step_id": sid,
                "step_name": step["name"],
                "iteration": iteration,
                "title": step["name"],
                "instructions": render(step.get("instructions", ""), state),
                "content": content,
            }
        )
        # ---- executes once, after a human decision has been supplied ----
        approved = decision["decision"] == "approved"
        with session_scope() as db:
            se = db.scalar(
                select(StepExecution).where(
                    StepExecution.run_id == ctx.run_id, StepExecution.step_id == sid,
                    StepExecution.iteration == iteration,
                )
            )
            if se is not None:
                se.status = "succeeded" if approved else "rejected"
                se.output = {"decision": decision["decision"], "comment": decision.get("comment", "")}
                se.finished_at = utcnow()
            emit(ctx.run_id, ctx.workspace_id, "step_succeeded" if approved else "step_rejected",
                 f"Approval '{step['name']}' {decision['decision']}", step_id=sid, db=db)
        return {
            "decisions": {sid: decision},
            "iterations": {sid: iteration},
            "feedback": "" if approved else (decision.get("comment") or ""),
        }

    return node


def rejected_node(state: dict) -> dict:
    return {"outcome": "rejected"}
