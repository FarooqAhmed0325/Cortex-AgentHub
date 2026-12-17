from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.constants import Role
from app.schemas.common import ORM


def _roles(v: list[str]) -> list[str]:
    valid = {r.value for r in Role}
    bad = [r for r in v if r not in valid]
    if bad:
        raise ValueError(f"Unknown role(s): {', '.join(bad)}")
    if not v:
        raise ValueError("At least one role is required")
    return sorted(set(v))


class WorkspaceCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class WorkspaceUpdateIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class WorkspaceOut(ORM):
    id: str
    name: str
    created_at: datetime


class MemberOut(BaseModel):
    id: str
    user_id: str
    email: str
    full_name: str
    roles: list[str]
    created_at: datetime


class MemberAddIn(BaseModel):
    email: EmailStr
    roles: list[str]

    _r = field_validator("roles")(_roles)


class MemberUpdateIn(BaseModel):
    roles: list[str]

    _r = field_validator("roles")(_roles)
