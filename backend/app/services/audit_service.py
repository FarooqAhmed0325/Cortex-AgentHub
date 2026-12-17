from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.context import RequestContext
from app.core.security import redact
from app.models import AuditLog, User


def record(
    db: Session,
    action: str,
    *,
    ctx: RequestContext | None = None,
    user: User | None = None,
    workspace_id: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    data: dict[str, Any] | None = None,
    ip: str | None = None,
    actor_email: str | None = None,
) -> None:
    """Append an audit entry in the caller's transaction (so it commits or rolls back with the action)."""
    actor = ctx.user if ctx else user
    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id if ctx else workspace_id,
            actor_user_id=actor.id if actor else None,
            actor_email=actor.email if actor else actor_email,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            data=redact(data) if data else None,
            ip_address=ctx.ip if ctx else ip,
        )
    )


def list_logs(
    db: Session,
    ctx: RequestContext,
    *,
    action: str | None,
    resource_type: str | None,
    actor_email: str | None,
    since: datetime | None,
    until: datetime | None,
    limit: int,
    offset: int,
) -> tuple[list[AuditLog], int]:
    q = select(AuditLog).where(AuditLog.workspace_id == ctx.workspace.id)
    if action:
        q = q.where(AuditLog.action.ilike(f"%{action}%"))
    if resource_type:
        q = q.where(AuditLog.resource_type == resource_type)
    if actor_email:
        q = q.where(AuditLog.actor_email.ilike(f"%{actor_email}%"))
    if since:
        q = q.where(AuditLog.created_at >= since)
    if until:
        q = q.where(AuditLog.created_at <= until)
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    items = db.scalars(q.order_by(AuditLog.id.desc()).limit(limit).offset(offset)).all()
    return list(items), total
