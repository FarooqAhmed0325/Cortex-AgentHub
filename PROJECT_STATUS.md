# Project status

Date: 2026-12-15. State: **feature-complete first version for the 20 required modules; not production-ready.**

## Implemented
Auth (register/login/refresh rotation/logout/password change), workspaces + memberships + 4-role RBAC, agents with versioned config, provider management with encrypted keys (Groq, Mock), tool registry + gated tool calling, step-based workflow builder + draft/publish versions, LangGraph orchestration, Celery workers + Redis, persistent human approval pause/resume, schedules (cron + timezone), monitoring dashboard, task queue view, run history + detailed logs/traces, audit logs. 52 API operations; 15+ UI pages (loading/empty/error states, responsive layout).

## Verified (actually executed)
- Backend: **64 pytest tests pass** against real PostgreSQL (auth, RBAC, tools/providers, definition validation, engine: multi-agent passing, tool use, approval approve/reject/loop, restart-survival, duplicate decisions, cancel, retries, timeout, step limit, idempotent delivery, reconciler, schedules, pagination).
- Alembic upgrade/downgrade/upgrade and `alembic check` (no drift).
- Frontend: `tsc` typecheck and `vite build` pass.
- **Live stack:** real uvicorn + real Celery worker + Redis + Postgres, `scripts/smoke_live.py` passes (run -> pause -> reject loop -> 409 on duplicate -> approve -> complete; worker seen by queue endpoint).
- **Browser (Playwright, dev server):** register; every page loads without errors; UI journey create agent -> build workflow -> publish -> run -> Mock banner -> approve -> completed.

## NOT verified / known limitations
- Groq adapter never called against the real API (no key/network here). Default model `llama-3.3-70b-versatile` is editable.
- `docker-compose.yml` and Dockerfiles were never run (no Docker daemon).
- Worker crash mid-run recovery covered by tests (simulated), not by killing a live worker.
- Polling only (no SSE). Beat must run as exactly one instance.
- Members must register before being added; registration grants all roles to the creator.
- Missed cron slots are skipped. No retention policy; checkpoints of cancelled runs stay.
- `http_get` SSRF guard has a DNS-rebinding window. Mock output is simulated, labelled `[MOCK OUTPUT ...]`, and runs are flagged `uses_mock`.
- No frontend unit tests; no load/performance testing; no CI.

## Next action
Run with a real Groq key and a Docker-enabled host, then address `DEVELOPMENT_ROADMAP.md` items 1-4.
