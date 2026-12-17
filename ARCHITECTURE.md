# Architecture

Modular monolith: one FastAPI codebase, run as three processes (API, Celery worker, Celery beat) sharing PostgreSQL and Redis.

```
Browser (React SPA) --HTTPS--> FastAPI API ---> PostgreSQL  (source of truth)
                                   |  enqueue          ^
                                   v                   |
                                 Redis <--- Celery worker (LangGraph executor) ---> LLM provider (Groq / Mock)
                                   ^                   |
                                 Celery beat (schedules, reconciler)
```

## Layers (`backend/app`)
- `api/v1` thin routers: validation, permission check, call services. `schemas` Pydantic models.
- `services` business logic (auth, agents, workflows, runs, approvals, schedules, monitoring, audit).
- `orchestration` workflow engine: JSON definition -> LangGraph `StateGraph` (`compiler.py`), node implementations, executor.
- `llm` provider interface (OpenAI message format) with Groq and Mock adapters. `tools` built-in tool registry. `workers` Celery app/tasks. `models`, `db`, `core` (config, security, errors, RBAC constants).

## Key decisions
- **PostgreSQL is the durable truth.** Runs, step executions, attempts, approvals, events and audit logs are tables. The LangGraph Postgres checkpointer (thread = run id) stores only engine position. Redis holds only the job queue and rate-limit counters.
- **Approval never blocks a worker.** A node calls `interrupt()`; the executor persists a `waiting_for_approval` run + approval request and returns, freeing the worker. A decision (row-locked, double-submit -> 409) marks the run `queued` in the same transaction, then a resume task is enqueued after commit.
- **Idempotent execution.** Runs are claimed with a conditional `UPDATE ... WHERE status IN (pending, queued) RETURNING`; duplicate deliveries are skipped. `acks_late` + a reconciler (beat) re-enqueue stranded or dead runs (stale heartbeat); the executor resumes from the checkpoint.
- **Bounded execution:** per-step retry (<=5 attempts, capped exponential backoff, retryable provider errors only), run timeout (human wait excluded), max step executions, LangGraph recursion limit, per-agent tool-iteration cap, cooperative cancel.
- **Versioning:** every agent config change creates an immutable `AgentVersion`; publishing a workflow pins agent versions; a run references its exact workflow version.
- **Multi-tenancy:** every row is workspace-scoped; membership is checked on each request via `X-Workspace-Id`; roles: admin, designer, approver, operator.
- **Tools:** only registered built-in tools (calculator, current_time, json_extract, text_stats, http_get). Agents can only call tools assigned and enabled; no shell, SQL or free network. `http_get`: https only, per-workspace domain allowlist (empty by default), private-IP/SSRF guard, no redirects, size/time caps.
- **Security:** argon2 passwords; short-lived JWT in memory; rotating hashed refresh tokens in httpOnly cookie with reuse detection; Fernet-encrypted provider keys (masked in API); secret redaction in audit/event data; Redis rate limiting (fails open); security headers.
- **Frontend:** SPA, React Query polling (2-5 s) for live status; permission-aware navigation (server remains the authority).

## Workflow definition
JSON: `input_schema`, `steps` (agent | approval), `edges` (`always`/`approved`/`rejected`), `start`, `limits`. Templating: `{{input.x}}`, `{{steps.<id>.output}}`, `{{last_output}}`, `{{feedback}}`. Cycles are allowed only via a `rejected` approval edge.
