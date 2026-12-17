from fastapi import APIRouter, Cookie, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.deps import client_ip, get_current_user
from app.core.config import get_settings
from app.core.constants import permissions_for
from app.core.ratelimit import check_rate_limit
from app.db.base import get_db
from app.models import Membership, User, Workspace
from app.schemas.auth import (
    ChangePasswordIn,
    LoginIn,
    MeOut,
    RegisterIn,
    TokenOut,
    UpdateMeIn,
    UserOut,
)
from app.schemas.common import Message
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])
COOKIE = "refresh_token"
COOKIE_PATH = "/api/v1/auth"


def _set_cookie(response: Response, raw: str) -> None:
    s = get_settings()
    response.set_cookie(COOKIE, raw, httponly=True, secure=s.cookie_secure, samesite="lax",
                        max_age=s.refresh_token_days * 86400, path=COOKIE_PATH)


@router.post("/register", response_model=TokenOut, status_code=201)
def register(payload: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    check_rate_limit("register", ip or "unknown", 20, 3600)
    user = auth_service.register(db, payload, ip)
    access, expires_in, raw = auth_service.issue_tokens(db, user)
    db.commit()
    _set_cookie(response, raw)
    return TokenOut(access_token=access, expires_in=expires_in)


@router.post("/login", response_model=TokenOut)
def login(payload: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    check_rate_limit("login", f"{ip}:{payload.email.lower()}", 10, 300)
    user = auth_service.authenticate(db, payload.email, payload.password, ip)
    access, expires_in, raw = auth_service.issue_tokens(db, user)
    db.commit()
    _set_cookie(response, raw)
    return TokenOut(access_token=access, expires_in=expires_in)


@router.post("/refresh", response_model=TokenOut)
def refresh(response: Response, db: Session = Depends(get_db), refresh_token: str | None = Cookie(default=None)):
    _, access, expires_in, raw = auth_service.rotate_refresh(db, refresh_token)
    db.commit()
    _set_cookie(response, raw)
    return TokenOut(access_token=access, expires_in=expires_in)


@router.post("/logout", status_code=204)
def logout(response: Response, db: Session = Depends(get_db), refresh_token: str | None = Cookie(default=None)):
    auth_service.revoke_family(db, refresh_token)
    db.commit()
    response.delete_cookie(COOKIE, path=COOKIE_PATH)
    response.status_code = 204
    return response


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Membership, Workspace).join(Workspace, Workspace.id == Membership.workspace_id)
        .where(Membership.user_id == user.id).order_by(Workspace.created_at)
    ).all()
    return MeOut(
        user=UserOut.model_validate(user),
        workspaces=[
            {"workspace_id": w.id, "workspace_name": w.name, "roles": m.roles, "permissions": permissions_for(set(m.roles))}
            for m, w in rows
        ],
    )


@router.patch("/me", response_model=UserOut)
def update_me(payload: UpdateMeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.full_name = payload.full_name.strip()
    db.commit()
    return user


@router.post("/change-password", response_model=Message)
def change_password(payload: ChangePasswordIn, request: Request, response: Response,
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    auth_service.change_password(db, user, payload.current_password, payload.new_password, client_ip(request))
    access, _, raw = auth_service.issue_tokens(db, user)  # keep THIS session signed in with a fresh family
    db.commit()
    _set_cookie(response, raw)
    return Message(message="Password updated. Other sessions were signed out.")
