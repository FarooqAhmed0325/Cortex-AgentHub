# Cortex AgentHub

Multi-agent workflow automation: define agents (instructions, model, allowed tools), chain them into workflows with human approval steps, and run them durably in the background with full history and audit logs.

**Status:** working application, not yet production-hardened. See `PROJECT_STATUS.md` for exactly what is verified and what is not.

## Stack
Backend: FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16, Celery + Redis, LangGraph (Postgres checkpointer). Frontend: React 19, TypeScript, Vite, Tailwind 4. LLM: Groq (real) and Mock (simulated, always labelled).

## Run locally (no Docker)
Prerequisites: Python 3.13, Node 22, PostgreSQL 16, Redis 7.

```bash
# 1. database (once)
sudo -u postgres psql -c "CREATE ROLE agenthub LOGIN PASSWORD 'agenthub';" -c "CREATE DATABASE agenthub OWNER agenthub;"

# 2. backend
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
#   edit .env: set SECRET_KEY and FERNET_KEY using the commands shown in the file
alembic upgrade head
uvicorn app.main:app --port 8000                                   # terminal 1
celery -A app.workers.celery_app worker -l info -c 2               # terminal 2
celery -A app.workers.celery_app beat -l info                      # terminal 3 (schedules + reconciler; run exactly one)

# 3. frontend
cd ../frontend && npm install && npm run dev                       # http://localhost:5173 (proxies /api to :8000)
```
Open http://localhost:5173, register, and either add a Groq provider (Providers page, paste your key) or use the built-in **Mock** provider.

## Run with Docker Compose (UNTESTED here - no Docker daemon was available)
```bash
cp .env.example .env     # fill POSTGRES_PASSWORD, SECRET_KEY, FERNET_KEY
docker compose up --build   # UI on http://localhost:8080
```

## Environment variables
| Variable | Required | Purpose |
|---|---|---|
| `DATABASE_URL` | yes | `postgresql+psycopg://user:pass@host:5432/db` |
| `REDIS_URL` | yes | Celery broker + rate limiter |
| `SECRET_KEY` | yes | signs JWT access tokens (>= 32 chars) |
| `FERNET_KEY` | yes | encrypts provider API keys at rest; losing it loses stored keys |
| `APP_ENV` | no | `development` (default) / `production` (enforces `COOKIE_SECURE=true`) |
| `COOKIE_SECURE` | no | true when served over HTTPS |
| `CORS_ORIGINS` | no | only if frontend is on another origin |
Provider API keys are entered in the UI and stored encrypted; they are never read from or sent to frontend code.

## Tests
```bash
cd backend && . .venv/bin/activate
# one-time: CREATE DATABASE agenthub_test OWNER agenthub;
python -m pytest -q                      # 64 tests, real PostgreSQL, Celery in eager mode
python scripts/smoke_live.py             # against a running API + worker (real Celery/Redis path, Mock provider)
cd ../frontend && npm run typecheck && npm run build
```

## Documentation
`ARCHITECTURE.md`, `API_DOCUMENTATION.md`, `PROJECT_STATUS.md`, `DEVELOPMENT_ROADMAP.md`.
