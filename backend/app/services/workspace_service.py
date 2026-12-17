from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.constants import Role
from app.core.context import RequestContext
from app.core.errors import bad_request, conflict, not_found
from app.models import LLMProviderConfig, Membership, User, Workspace
from app.schemas.workspace import MemberAddIn, MemberUpdateIn
from app.services import audit_service, tool_service

ALL_ROLE_VALUES = [r.value for r in Role]


def create_workspace(db: Session, user: User, name: str) -> Workspace:
    """New workspace; creator gets every role. Seeds built-in tools and a clearly labelled Mock provider."""
    ws = Workspace(name=name.strip(), created_by=user.id)
    db.add(ws)
    db.flush()
    db.add(Membership(workspace_id=ws.id, user_id=user.id, roles=ALL_ROLE_VALUES))
    db.add(
        LLMProviderConfig(
            workspace_id=ws.id, name="Mock (testing only)", provider="mock", default_model="mock", created_by=user.id
        )
    )
    tool_service.ensure_builtin_tools(db, ws.id)
    audit_service.record(db, "workspace.create", user=user, workspace_id=ws.id, resource_type="workspace",
                         resource_id=ws.id, data={"name": ws.name})
    return ws


def list_members(db: Session, ctx: RequestContext) -> list[dict]:
    rows = db.execute(
        select(Membership, User).join(User, User.id == Membership.user_id)
        .where(Membership.workspace_id == ctx.workspace.id).order_by(User.full_name)
    ).all()
    return [
        {"id": m.id, "user_id": u.id, "email": u.email, "full_name": u.full_name, "roles": m.roles,
         "created_at": m.created_at}
        for m, u in rows
    ]


def _admin_count(db: Session, workspace_id: str) -> int:
    return db.scalar(
        select(func.count()).select_from(Membership).where(
            Membership.workspace_id == workspace_id, Membership.roles.contains([Role.ADMIN.value])
        )
    ) or 0


def add_member(db: Session, ctx: RequestContext, payload: MemberAddIn) -> Membership:
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if user is None:
        raise not_found("User with that email (they must register first)")
    if db.scalar(select(Membership.id).where(Membership.workspace_id == ctx.workspace.id, Membership.user_id == user.id)):
        raise conflict("User is already a member of this workspace")
    m = Membership(workspace_id=ctx.workspace.id, user_id=user.id, roles=payload.roles)
    db.add(m)
    db.flush()
    audit_service.record(db, "member.add", ctx=ctx, resource_type="membership", resource_id=m.id,
                         data={"email": user.email, "roles": payload.roles})
    return m


def _get_member(db: Session, ctx: RequestContext, member_id: str) -> Membership:
    m = db.scalar(select(Membership).where(Membership.id == member_id, Membership.workspace_id == ctx.workspace.id))
    if m is None:
        raise not_found("Member")
    return m


def update_member(db: Session, ctx: RequestContext, member_id: str, payload: MemberUpdateIn) -> Membership:
    m = _get_member(db, ctx, member_id)
    if Role.ADMIN.value in (m.roles or []) and Role.ADMIN.value not in payload.roles and _admin_count(db, ctx.workspace.id) <= 1:
        raise bad_request("A workspace must keep at least one admin", "last_admin")
    m.roles = payload.roles
    audit_service.record(db, "member.update_roles", ctx=ctx, resource_type="membership", resource_id=m.id,
                         data={"user_id": m.user_id, "roles": payload.roles})
    return m


def remove_member(db: Session, ctx: RequestContext, member_id: str) -> None:
    m = _get_member(db, ctx, member_id)
    if Role.ADMIN.value in (m.roles or []) and _admin_count(db, ctx.workspace.id) <= 1:
        raise bad_request("A workspace must keep at least one admin", "last_admin")
    audit_service.record(db, "member.remove", ctx=ctx, resource_type="membership", resource_id=m.id,
                         data={"user_id": m.user_id})
    db.delete(m)
