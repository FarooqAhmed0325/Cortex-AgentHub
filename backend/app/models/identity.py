from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, created_col, ts_col, uuid_fk, uuid_pk


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = uuid_pk()
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = created_col()
    last_login_at: Mapped[datetime | None] = ts_col()

    memberships: Mapped[list["Membership"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class RefreshToken(Base):
    """Opaque refresh tokens are stored hashed. Rotated on every use; reuse revokes the whole family."""

    __tablename__ = "refresh_tokens"

    id: Mapped[str] = uuid_pk()
    user_id: Mapped[str] = uuid_fk("users.id", ondelete="CASCADE")
    family_id: Mapped[str] = mapped_column(String(36), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = ts_col()
    created_at: Mapped[datetime] = created_col()


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[str] = uuid_pk()
    name: Mapped[str] = mapped_column(String(120))
    created_by: Mapped[str | None] = uuid_fk("users.id", nullable=True, ondelete="SET NULL", index=False)
    created_at: Mapped[datetime] = created_col()

    memberships: Mapped[list["Membership"]] = relationship(back_populates="workspace", cascade="all, delete-orphan")


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("workspace_id", "user_id"),)

    id: Mapped[str] = uuid_pk()
    workspace_id: Mapped[str] = uuid_fk("workspaces.id", ondelete="CASCADE")
    user_id: Mapped[str] = uuid_fk("users.id", ondelete="CASCADE")
    roles: Mapped[list[str]] = mapped_column(JSONB, default=list)  # a user may hold several roles
    created_at: Mapped[datetime] = created_col()

    workspace: Mapped[Workspace] = relationship(back_populates="memberships")
    user: Mapped[User] = relationship(back_populates="memberships")
