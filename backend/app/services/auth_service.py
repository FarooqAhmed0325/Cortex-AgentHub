import uuid
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import conflict, unauthorized
from app.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_refresh_token,
    verify_password,
)
from app.db.base import utcnow
from app.models import RefreshToken, User
from app.schemas.auth import RegisterIn
from app.services import audit_service, workspace_service

# A fixed hash so login takes the same time whether or not the email exists (no user enumeration by timing).
_DUMMY_HASH = hash_password("not-a-real-password-1")


def register(db: Session, payload: RegisterIn, ip: str | None) -> User:
    email = payload.email.lower()
    user = User(email=email, password_hash=hash_password(payload.password), full_name=payload.full_name.strip())
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise conflict("An account with this email already exists", "email_taken") from None
    ws = workspace_service.create_workspace(db, user, payload.workspace_name or f"{user.full_name}'s workspace")
    audit_service.record(db, "auth.register", user=user, workspace_id=ws.id, resource_type="user",
                         resource_id=user.id, ip=ip)
    return user


def authenticate(db: Session, email: str, password: str, ip: str | None) -> User:
    user = db.scalar(select(User).where(User.email == email.lower()))
    ok = verify_password(user.password_hash if user else _DUMMY_HASH, password)
    if not user or not ok or not user.is_active:
        audit_service.record(db, "auth.login_failed", ip=ip, actor_email=email.lower())
        db.commit()  # keep the failure record even though we are about to raise
        raise unauthorized("Invalid email or password")
    user.last_login_at = utcnow()
    audit_service.record(db, "auth.login", user=user, resource_type="user", resource_id=user.id, ip=ip)
    return user


def issue_tokens(db: Session, user: User, family_id: str | None = None) -> tuple[str, int, str]:
    """Returns (access_token, expires_in, refresh_token). The refresh token is stored hashed."""
    settings = get_settings()
    access, expires_in = create_access_token(user.id)
    raw = new_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id, family_id=family_id or str(uuid.uuid4()), token_hash=hash_token(raw),
            expires_at=utcnow() + timedelta(days=settings.refresh_token_days),
        )
    )
    return access, expires_in, raw


def rotate_refresh(db: Session, raw: str | None) -> tuple[User, str, int, str]:
    """Single-use refresh tokens. Presenting an already-used token revokes the whole family (theft signal)."""
    if not raw:
        raise unauthorized("Missing refresh token")
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)).with_for_update())
    if token is None:
        raise unauthorized("Invalid refresh token")
    if token.revoked_at is not None:
        db.execute(
            update(RefreshToken).where(RefreshToken.family_id == token.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )
        db.commit()
        raise unauthorized("Refresh token was already used; please sign in again")
    if token.expires_at < utcnow():
        raise unauthorized("Refresh token expired")
    user = db.get(User, token.user_id)
    if user is None or not user.is_active:
        raise unauthorized("Account disabled")
    token.revoked_at = utcnow()
    access, expires_in, new_raw = issue_tokens(db, user, family_id=token.family_id)
    return user, access, expires_in, new_raw


def revoke_family(db: Session, raw: str | None) -> None:
    if not raw:
        return
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)))
    if token:
        db.execute(
            update(RefreshToken).where(RefreshToken.family_id == token.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )


def change_password(db: Session, user: User, current: str, new: str, ip: str | None) -> None:
    if not verify_password(user.password_hash, current):
        raise unauthorized("Current password is incorrect")
    user.password_hash = hash_password(new)
    db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
               .values(revoked_at=utcnow()))  # sign out other sessions
    audit_service.record(db, "auth.password_changed", user=user, resource_type="user", resource_id=user.id, ip=ip)
