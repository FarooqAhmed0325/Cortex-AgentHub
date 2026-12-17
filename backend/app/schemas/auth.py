import re
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.common import ORM


def _check_password(v: str) -> str:
    if not (re.search(r"[A-Za-z]", v) and re.search(r"\d", v)):
        raise ValueError("Password must contain at least one letter and one digit")
    return v


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=120)
    workspace_name: str | None = Field(default=None, min_length=1, max_length=120)

    _pw = field_validator("password")(_check_password)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)

    _pw = field_validator("new_password")(_check_password)


class UpdateMeIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(ORM):
    id: str
    email: str
    full_name: str
    created_at: datetime


class MembershipOut(BaseModel):
    workspace_id: str
    workspace_name: str
    roles: list[str]
    permissions: list[str]


class MeOut(BaseModel):
    user: UserOut
    workspaces: list[MembershipOut]
