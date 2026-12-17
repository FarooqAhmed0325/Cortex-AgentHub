from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user, require
from app.core.context import RequestContext
from app.db.base import get_db
from app.models import User
from app.schemas.auth import MembershipOut
from app.schemas.common import PathId
from app.schemas.workspace import (
    MemberAddIn,
    MemberOut,
    MemberUpdateIn,
    WorkspaceCreateIn,
    WorkspaceOut,
    WorkspaceUpdateIn,
)
from app.core.constants import permissions_for
from app.services import audit_service, workspace_service

router = APIRouter(tags=["workspaces"])


@router.post("/workspaces", response_model=MembershipOut, status_code=201)
def create_workspace(payload: WorkspaceCreateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ws = workspace_service.create_workspace(db, user, payload.name)
    db.commit()
    roles = workspace_service.ALL_ROLE_VALUES
    return MembershipOut(workspace_id=ws.id, workspace_name=ws.name, roles=roles, permissions=permissions_for(set(roles)))


@router.get("/workspace", response_model=WorkspaceOut)
def current_workspace(ctx: RequestContext = Depends(require("workspace:read"))):
    return ctx.workspace


@router.patch("/workspace", response_model=WorkspaceOut)
def update_workspace(payload: WorkspaceUpdateIn, ctx: RequestContext = Depends(require("workspace:update")),
                     db: Session = Depends(get_db)):
    ws = db.merge(ctx.workspace)
    ws.name = payload.name.strip()
    audit_service.record(db, "workspace.update", ctx=ctx, resource_type="workspace", resource_id=ws.id,
                         data={"name": ws.name})
    db.commit()
    return ws


@router.get("/members", response_model=list[MemberOut])
def list_members(ctx: RequestContext = Depends(require("members:read")), db: Session = Depends(get_db)):
    return workspace_service.list_members(db, ctx)


@router.post("/members", response_model=MemberOut, status_code=201)
def add_member(payload: MemberAddIn, ctx: RequestContext = Depends(require("members:manage")),
               db: Session = Depends(get_db)):
    m = workspace_service.add_member(db, ctx, payload)
    db.commit()
    return next(x for x in workspace_service.list_members(db, ctx) if x["id"] == m.id)


@router.patch("/members/{member_id}", response_model=MemberOut)
def update_member(member_id: PathId, payload: MemberUpdateIn, ctx: RequestContext = Depends(require("members:manage")),
                  db: Session = Depends(get_db)):
    m = workspace_service.update_member(db, ctx, member_id, payload)
    db.commit()
    return next(x for x in workspace_service.list_members(db, ctx) if x["id"] == m.id)


@router.delete("/members/{member_id}", status_code=204)
def remove_member(member_id: PathId, ctx: RequestContext = Depends(require("members:manage")),
                  db: Session = Depends(get_db)):
    workspace_service.remove_member(db, ctx, member_id)
    db.commit()
    return Response(status_code=204)
