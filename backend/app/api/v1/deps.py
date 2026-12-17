"""Authentication and authorization dependencies. Permissions are enforced HERE, on the server."""

import re
from collections.abc import Callable

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.context import RequestContext
from app.core.errors import bad_request, forbidden, unauthorized
from app.core.security import decode_access_token
from app.db.base import get_db
from app.models import Membership, User, Workspace

_bearer = HTTPBearer(auto_error=False)
_UUID = re.compile(r"^[0-9a-fA-F-]{36}$")


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)
) -> User:
    if creds is None:
        raise unauthorized()
    user = db.get(User, decode_access_token(creds.credentials))
    if user is None or not user.is_active:
        raise unauthorized("Account not found or disabled")
    return user


def get_ctx(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    x_workspace_id: str | None = Header(default=None),
) -> RequestContext:
    """Resolve the acting workspace from the X-Workspace-Id header and verify membership (tenant isolation)."""
    if not x_workspace_id:
        raise bad_request("X-Workspace-Id header is required", "workspace_required")
    if not _UUID.match(x_workspace_id):
        raise bad_request("Invalid workspace id", "invalid_workspace")
    row = db.execute(
        select(Membership, Workspace).join(Workspace, Workspace.id == Membership.workspace_id)
        .where(Membership.user_id == user.id, Membership.workspace_id == x_workspace_id)
    ).first()
    if row is None:  # same response whether the workspace exists or not
        raise forbidden("You are not a member of this workspace")
    return RequestContext(user=user, workspace=row[1], membership=row[0], ip=client_ip(request))


def require(permission: str) -> Callable[..., RequestContext]:
    def dependency(ctx: RequestContext = Depends(get_ctx)) -> RequestContext:
        if not ctx.can(permission):
            raise forbidden()
        return ctx

    return dependency
