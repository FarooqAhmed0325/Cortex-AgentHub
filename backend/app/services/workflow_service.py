import json

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.context import RequestContext
from app.core.errors import AppError, bad_request, not_found
from app.db.base import utcnow
from app.models import Agent, AgentVersion, LLMProviderConfig, Workflow, WorkflowSchedule, WorkflowVersion
from app.orchestration.definition import WorkflowDefinition
from app.schemas.workflows import DraftUpdate, WorkflowCreate
from app.services import audit_service

EMPTY_DEFINITION = {"input_schema": [], "steps": [], "edges": [], "start": "", "limits": {}}
MAX_DEFINITION_BYTES = 200_000


def _check_size(definition: dict) -> None:
    if len(json.dumps(definition)) > MAX_DEFINITION_BYTES:
        raise bad_request("Workflow definition is too large")


def _load(db: Session, ctx: RequestContext, workflow_id: str) -> Workflow:
    wf = db.scalar(
        select(Workflow).where(Workflow.id == workflow_id, Workflow.workspace_id == ctx.workspace.id)
        .options(selectinload(Workflow.versions))
    )
    if wf is None:
        raise not_found("Workflow")
    return wf


get_workflow = _load


def list_workflows(db: Session, ctx: RequestContext, include_archived: bool = False) -> list[Workflow]:
    q = select(Workflow).where(Workflow.workspace_id == ctx.workspace.id).options(selectinload(Workflow.versions))
    if not include_archived:
        q = q.where(Workflow.is_archived.is_(False))
    return list(db.scalars(q.order_by(Workflow.updated_at.desc())))


def latest_published(wf: Workflow) -> WorkflowVersion | None:
    pubs = [v for v in wf.versions if v.status == "published"]
    return max(pubs, key=lambda v: v.version) if pubs else None


def draft_of(wf: Workflow) -> WorkflowVersion | None:
    return next((v for v in wf.versions if v.status == "draft"), None)


def workflow_out(wf: Workflow) -> dict:
    pub, draft = latest_published(wf), draft_of(wf)
    shown = (draft or pub)
    return {
        "id": wf.id, "name": wf.name, "description": wf.description, "is_archived": wf.is_archived,
        "created_at": wf.created_at, "updated_at": wf.updated_at,
        "latest_published_version": pub.version if pub else None, "has_draft": draft is not None,
        "step_count": len((shown.definition or {}).get("steps", [])) if shown else 0,
    }


def workflow_detail_out(wf: Workflow) -> dict:
    pub, draft = latest_published(wf), draft_of(wf)
    out = workflow_out(wf)
    out["versions"] = sorted(wf.versions, key=lambda v: -v.version)
    out["draft"] = draft.definition if draft else None
    out["published"] = pub.definition if pub else None
    return out


def create_workflow(db: Session, ctx: RequestContext, payload: WorkflowCreate) -> Workflow:
    definition = payload.definition or EMPTY_DEFINITION
    _check_size(definition)
    wf = Workflow(workspace_id=ctx.workspace.id, name=payload.name.strip(), description=payload.description,
                  created_by=ctx.user.id)
    db.add(wf)
    db.flush()
    db.add(WorkflowVersion(workflow_id=wf.id, version=1, status="draft", definition=definition, created_by=ctx.user.id))
    db.flush()
    audit_service.record(db, "workflow.create", ctx=ctx, resource_type="workflow", resource_id=wf.id,
                         data={"name": wf.name})
    return _load(db, ctx, wf.id)


def save_draft(db: Session, ctx: RequestContext, workflow_id: str, payload: DraftUpdate) -> Workflow:
    wf = _load(db, ctx, workflow_id)
    if wf.is_archived:
        raise bad_request("Archived workflows cannot be edited")
    _check_size(payload.definition)
    if payload.name is not None:
        wf.name = payload.name.strip()
    if payload.description is not None:
        wf.description = payload.description
    draft = draft_of(wf)
    if draft is None:
        draft = WorkflowVersion(workflow_id=wf.id, version=max((v.version for v in wf.versions), default=0) + 1,
                                status="draft", definition=payload.definition, created_by=ctx.user.id)
        db.add(draft)
    else:
        draft.definition = payload.definition
    wf.updated_at = utcnow()
    db.flush()
    audit_service.record(db, "workflow.save_draft", ctx=ctx, resource_type="workflow", resource_id=wf.id,
                         data={"version": draft.version})
    db.expire(wf, ["versions"])
    return _load(db, ctx, workflow_id)


def validation_errors(db: Session, ctx: RequestContext, definition: dict) -> list[str]:
    """Strict validation used by /validate and publish: structure + references to real, usable agents."""
    try:
        defn = WorkflowDefinition.model_validate(definition)
    except ValidationError as exc:
        return [
            (".".join(str(p) for p in e["loc"]) + ": " if e["loc"] else "") + e["msg"].removeprefix("Value error, ")
            for e in exc.errors()
        ]
    errors: list[str] = []
    limit = defn.limits.timeout_seconds
    if limit and limit > get_settings().max_run_timeout_seconds:
        errors.append(f"timeout_seconds cannot exceed {get_settings().max_run_timeout_seconds}")
    for step in defn.steps:
        if step.type != "agent":
            continue
        agent = db.scalar(select(Agent).where(Agent.id == step.agent_id, Agent.workspace_id == ctx.workspace.id))
        if agent is None:
            errors.append(f"step '{step.id}': agent not found in this workspace")
            continue
        if not agent.is_active:
            errors.append(f"step '{step.id}': agent '{agent.name}' is deactivated")
            continue
        provider_id = db.scalar(select(AgentVersion.provider_config_id).where(
            AgentVersion.agent_id == agent.id, AgentVersion.version == agent.current_version))
        active = provider_id and db.scalar(select(LLMProviderConfig.is_active).where(LLMProviderConfig.id == provider_id))
        if not active:
            errors.append(f"step '{step.id}': agent '{agent.name}' has no active LLM provider")
    return errors


def publish(db: Session, ctx: RequestContext, workflow_id: str) -> Workflow:
    wf = _load(db, ctx, workflow_id)
    draft = draft_of(wf)
    if draft is None:
        raise bad_request("There is no draft to publish", "no_draft")
    errors = validation_errors(db, ctx, draft.definition)
    if errors:
        raise AppError(422, "invalid_workflow", "Workflow is not valid and cannot be published", errors)
    defn = WorkflowDefinition.model_validate(draft.definition).model_dump(mode="json")
    for step in defn["steps"]:  # pin the agent version so the published workflow is reproducible
        if step["type"] == "agent":
            step["agent_version"] = db.scalar(select(Agent.current_version).where(Agent.id == step["agent_id"]))
    draft.definition = defn
    draft.status, draft.published_at, draft.published_by = "published", utcnow(), ctx.user.id
    wf.updated_at = utcnow()
    audit_service.record(db, "workflow.publish", ctx=ctx, resource_type="workflow", resource_id=wf.id,
                         data={"version": draft.version})
    db.flush()
    db.expire(wf, ["versions"])
    return _load(db, ctx, workflow_id)


def archive(db: Session, ctx: RequestContext, workflow_id: str) -> None:
    wf = _load(db, ctx, workflow_id)
    wf.is_archived = True
    for s in db.scalars(select(WorkflowSchedule).where(WorkflowSchedule.workflow_id == wf.id)):
        s.is_active = False
    audit_service.record(db, "workflow.archive", ctx=ctx, resource_type="workflow", resource_id=wf.id,
                         data={"name": wf.name})
