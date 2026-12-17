from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.context import RequestContext
from app.core.errors import bad_request, conflict, not_found
from app.db.base import utcnow
from app.models import ApprovalRequest, User, Workflow, WorkflowRun
from app.orchestration.events import emit
from app.services import audit_service


def approvals_out(db: Session, items: list[ApprovalRequest]) -> list[dict]:
    run_ids = {a.run_id for a in items}
    user_ids = {a.decided_by for a in items if a.decided_by}
    wf_names = dict(
        db.execute(
            select(WorkflowRun.id, Workflow.name).join(Workflow, Workflow.id == WorkflowRun.workflow_id)
            .where(WorkflowRun.id.in_(run_ids))
        ).all()
    ) if run_ids else {}
    users = dict(db.execute(select(User.id, User.full_name).where(User.id.in_(user_ids))).all()) if user_ids else {}
    return [
        {
            "id": a.id, "run_id": a.run_id, "step_id": a.step_id, "status": a.status, "title": a.title,
            "instructions": a.instructions, "content": a.content, "requested_at": a.requested_at,
            "decided_at": a.decided_at, "decided_by": a.decided_by, "decided_by_name": users.get(a.decided_by),
            "comment": a.comment, "workflow_name": wf_names.get(a.run_id),
        }
        for a in items
    ]


def list_approvals(db: Session, ctx: RequestContext, status: str | None, limit: int, offset: int):
    q = select(ApprovalRequest).where(ApprovalRequest.workspace_id == ctx.workspace.id)
    if status:
        q = q.where(ApprovalRequest.status.in_(status.split(",")))
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = list(db.scalars(q.order_by(ApprovalRequest.requested_at.desc()).limit(limit).offset(offset)))
    return approvals_out(db, rows), total


def get_approval(db: Session, ctx: RequestContext, approval_id: str) -> dict:
    a = db.scalar(select(ApprovalRequest).where(ApprovalRequest.id == approval_id,
                                                ApprovalRequest.workspace_id == ctx.workspace.id))
    if a is None:
        raise not_found("Approval request")
    return approvals_out(db, [a])[0]


def decide(db: Session, ctx: RequestContext, approval_id: str, decision: str, comment: str) -> str:
    """Record a decision exactly once and make the run resumable. Returns run_id; caller enqueues AFTER commit.

    Race safety: the approval row is locked (SELECT ... FOR UPDATE) and re-checked, so two simultaneous
    submissions serialize and the second one receives 409 instead of creating a conflicting decision.
    """
    comment = comment.strip()
    if decision == "reject" and not comment:
        raise bad_request("Please provide feedback when rejecting", "comment_required")
    ap = db.scalar(
        select(ApprovalRequest).where(ApprovalRequest.id == approval_id, ApprovalRequest.workspace_id == ctx.workspace.id)
        .with_for_update()
    )
    if ap is None:
        raise not_found("Approval request")
    if ap.status != "pending":
        raise conflict(f"This request was already {ap.status}", "already_decided")
    run = db.get(WorkflowRun, ap.run_id, with_for_update=True)
    if run is None or run.status != "waiting_for_approval":
        raise conflict("The run is no longer waiting for approval", "run_not_waiting")
    ap.status = "approved" if decision == "approve" else "rejected"
    ap.decided_by, ap.decided_at, ap.comment = ctx.user.id, utcnow(), comment or None
    run.status, run.queued_at = "queued", utcnow()  # runnable again; a worker will claim and resume it
    emit(run.id, run.workspace_id, "approval_decided",
         f"{ctx.user.full_name} {ap.status} '{ap.title}'" + (f": {comment}" if comment else ""),
         step_id=ap.step_id, data={"decision": ap.status}, db=db)
    audit_service.record(db, f"approval.{ap.status}", ctx=ctx, resource_type="approval", resource_id=ap.id,
                         data={"run_id": run.id, "step_id": ap.step_id, "comment": comment})
    return run.id
