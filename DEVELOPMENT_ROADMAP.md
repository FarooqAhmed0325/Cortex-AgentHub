# Development roadmap (what is NOT done yet)

**Before real production use**
1. Verify the Groq adapter against the live API with a real key (only tested with a fake client).
2. Run and fix `docker compose` in an environment with Docker (never executed).
3. CI pipeline (tests, typecheck, build, migration check) and a frontend test suite (none yet beyond manual Playwright smoke).
4. Data retention: run events/attempt traces and LangGraph checkpoints (esp. for cancelled runs) grow unbounded.
5. Harden `http_get` against DNS rebinding (resolve-then-connect pinning).
6. Registration currently gives the creator all four roles; add invite flow with email so members need not pre-register.
7. Observability: structured logs, metrics, tracing; load testing of worker concurrency.

**Features**
- SSE/WebSocket live updates (polling today), more providers (OpenAI/Anthropic), custom tool definitions with sandboxing, parallel branches, workflow import/export, notification of approvers (email/Slack), replay of missed schedule slots (skipped today), API tokens for external triggers/webhooks.
