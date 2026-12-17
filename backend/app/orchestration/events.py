"""Run timeline events (what monitoring UIs read)."""

from typing import Any

from sqlalchemy.orm import Session

from app.core.security import redact
from app.db.base import session_scope
from app.models import RunEvent


def emit(
    run_id: str,
    workspace_id: str,
    type_: str,
    message: str = "",
    *,
    step_id: str | None = None,
    data: dict[str, Any] | None = None,
    db: Session | None = None,
) -> None:
    """Record an event. Uses the caller's session if given, otherwise its own short transaction."""
    event = RunEvent(
        run_id=run_id,
        workspace_id=workspace_id,
        type=type_,
        step_id=step_id,
        message=message[:1000],
        data=redact(data) if data else None,
    )
    if db is not None:
        db.add(event)
        return
    with session_scope() as s:
        s.add(event)
