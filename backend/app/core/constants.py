"""Enumerations and the role -> permission matrix."""

from enum import StrEnum


class Role(StrEnum):
    ADMIN = "admin"  # workspace owner: everything, including member management
    DESIGNER = "designer"  # Workflow Designer
    APPROVER = "approver"  # Human Approver
    OPERATOR = "operator"  # Operator


class RunStatus(StrEnum):
    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    WAITING_FOR_APPROVAL = "waiting_for_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


TERMINAL_RUN_STATUSES = {RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.REJECTED, RunStatus.CANCELLED}
ACTIVE_RUN_STATUSES = {RunStatus.PENDING, RunStatus.QUEUED, RunStatus.RUNNING, RunStatus.WAITING_FOR_APPROVAL}


class StepStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    WAITING_FOR_APPROVAL = "waiting_for_approval"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


ALL_ROLES = {Role.ADMIN, Role.DESIGNER, Role.APPROVER, Role.OPERATOR}
_ADMIN = {Role.ADMIN}
_BUILDERS = {Role.ADMIN, Role.DESIGNER}
_WATCHERS = {Role.ADMIN, Role.DESIGNER, Role.OPERATOR}
_APPROVERS = {Role.ADMIN, Role.APPROVER}

# permission -> roles that hold it. Enforced in the API layer (never only in the UI).
PERMISSIONS: dict[str, set[Role]] = {
    "workspace:read": ALL_ROLES,
    "workspace:update": _ADMIN,
    "members:read": ALL_ROLES,
    "members:manage": _ADMIN,
    "agents:read": ALL_ROLES,
    "agents:write": _BUILDERS,
    "tools:read": ALL_ROLES,
    "tools:write": _BUILDERS,
    "providers:read": _BUILDERS,
    "providers:write": _BUILDERS,
    "workflows:read": ALL_ROLES,
    "workflows:write": _BUILDERS,
    "workflows:trigger": _BUILDERS,
    "schedules:read": _WATCHERS,
    "schedules:write": _BUILDERS,
    "runs:read": _WATCHERS,
    "runs:manage": _WATCHERS,  # cancel / retry
    "queue:read": _WATCHERS,
    "approvals:read": _APPROVERS,
    "approvals:decide": _APPROVERS,
    "audit:read": _WATCHERS,
}


def permissions_for(roles: set[str]) -> list[str]:
    return sorted(p for p, allowed in PERMISSIONS.items() if any(r in allowed for r in roles))
