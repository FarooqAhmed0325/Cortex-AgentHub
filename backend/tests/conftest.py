import os
from pathlib import Path

# Must be set BEFORE the app is imported: tests use a separate database and run Celery tasks inline.
os.environ.update(
    APP_ENV="test",
    DATABASE_URL="postgresql+psycopg://agenthub:agenthub@localhost:5432/agenthub_test",
    SECRET_KEY="test-secret-key-that-is-long-enough-0123456789abcdef",
    FERNET_KEY="Gz0Yx4v0uFq2mHn1kQw3tXx0n5r8sYb9cVd7eLpA2oM=",
    CELERY_TASK_ALWAYS_EAGER="true",
    RATE_LIMIT_ENABLED="false",
)

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.core.config import get_settings
from app.db.base import Base, get_engine, reset_engine
import app.models  # noqa: F401
from app.main import app
from app.orchestration.executor import reset_checkpointer

ROOT = Path(__file__).resolve().parents[1]
CHECKPOINT_TABLES = ["checkpoints", "checkpoint_blobs", "checkpoint_writes"]


@pytest.fixture(scope="session", autouse=True)
def _schema():
    """Build the schema with the real Alembic migration (this also verifies the migration)."""
    engine = create_engine(get_settings().database_url)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    engine.dispose()
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    command.upgrade(cfg, "head")
    yield
    reset_checkpointer()
    reset_engine()


@pytest.fixture(autouse=True)
def _clean_db():
    yield
    engine = get_engine()
    tables = [t.name for t in Base.metadata.sorted_tables]
    with engine.begin() as conn:
        existing = {r[0] for r in conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname='public'"))}
        names = tables + [t for t in CHECKPOINT_TABLES if t in existing]
        conn.execute(text("TRUNCATE " + ",".join(names) + " RESTART IDENTITY CASCADE"))


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def make_client():
    """Factory for independent clients (separate cookie jars = separate users)."""
    clients = []

    def _make():
        c = TestClient(app)
        clients.append(c)
        return c

    yield _make
    for c in clients:
        c.close()
