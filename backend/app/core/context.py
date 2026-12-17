from dataclasses import dataclass

from app.core.constants import PERMISSIONS, Role
from app.models import Membership, User, Workspace


@dataclass
class RequestContext:
    """Who is acting, in which workspace, with which roles. Built by the auth dependency for every request."""

    user: User
    workspace: Workspace
    membership: Membership
    ip: str | None = None

    @property
    def roles(self) -> set[str]:
        return set(self.membership.roles or [])

    def can(self, permission: str) -> bool:
        allowed = PERMISSIONS.get(permission, set())
        return any(Role(r) in allowed for r in self.roles if r in Role._value2member_map_)
