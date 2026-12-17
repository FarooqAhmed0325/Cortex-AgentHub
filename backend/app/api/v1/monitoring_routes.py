from datetime import datetime

import redis
from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user, require
from app.core.config import get_settings
from app.core.context import RequestContext
from app.db.base import get_db
from app.schemas.common import Page
from app.schemas.runs import AuditOut, DashboardOut, QueueOut
from app.services import audit_service, monitoring_service

router = APIRouter(tags=["monitoring"])


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(ctx: RequestContext = Depends(require("workspace:read")), db: Session = Depends(get_db)):
    return monitoring_service.dashboard(db, ctx)


@router.get("/task-queue", response_model=QueueOut)
def task_queue(ctx: RequestContext = Depends(require("queue:read")), db: Session = Depends(get_db)):
    return monitoring_service.task_queue(db, ctx)


@router.get("/audit-logs", response_model=Page[AuditOut])
def audit_logs(
    action: str | None = None, resource_type: str | None = None, actor: str | None = None,
    since: datetime | None = None, until: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0),
    ctx: RequestContext = Depends(require("audit:read")), db: Session = Depends(get_db),
):
    items, total = audit_service.list_logs(db, ctx, action=action, resource_type=resource_type, actor_email=actor,
                                           since=since, until=until, limit=limit, offset=offset)
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/health", tags=["health"])
def health(db: Session = Depends(get_db)):
    """Readiness: database and Redis reachable."""
    checks = {"database": False, "redis": False}
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = True
    except Exception:
        pass
    try:
        redis.Redis.from_url(get_settings().redis_url, socket_timeout=1, socket_connect_timeout=1).ping()
        checks["redis"] = True
    except Exception:
        pass
    return {"status": "ok" if all(checks.values()) else "degraded", "checks": checks}


__all__ = ["router", "get_current_user"]
