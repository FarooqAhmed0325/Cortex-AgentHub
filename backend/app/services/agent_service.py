from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.context import RequestContext
from app.core.errors import bad_request, conflict, not_found
from app.models import Agent, AgentToolAssignment, AgentVersion, LLMProviderConfig, Tool
from app.schemas.config import AgentCreate, AgentUpdate
from app.services import audit_service

CONFIG_FIELDS = ("role", "system_instructions", "provider_config_id", "model", "temperature", "max_tokens",
                 "timeout_seconds", "max_tool_iterations")


def _validate_refs(db: Session, ctx: RequestContext, provider_id: str, tool_ids: list[str]) -> list[Tool]:
    provider = db.scalar(
        select(LLMProviderConfig).where(LLMProviderConfig.id == provider_id,
                                        LLMProviderConfig.workspace_id == ctx.workspace.id)
    )
    if provider is None:
        raise bad_request("LLM provider not found in this workspace", "invalid_provider")
    if not provider.is_active:
        raise bad_request("The selected LLM provider is inactive", "inactive_provider")
    tools: list[Tool] = []
    if tool_ids:
        tools = list(db.scalars(select(Tool).where(Tool.id.in_(set(tool_ids)), Tool.workspace_id == ctx.workspace.id)))
        if len(tools) != len(set(tool_ids)):
            raise bad_request("One or more tools do not exist in this workspace", "invalid_tool")
    return tools


def _add_version(db: Session, ctx: RequestContext, agent: Agent, version: int, cfg: dict, tools: list[Tool]) -> AgentVersion:
    v = AgentVersion(agent_id=agent.id, version=version, created_by=ctx.user.id, **cfg)
    v.tools = [AgentToolAssignment(tool_id=t.id) for t in tools]
    db.add(v)
    db.flush()
    return v


def create_agent(db: Session, ctx: RequestContext, payload: AgentCreate) -> Agent:
    tools = _validate_refs(db, ctx, payload.provider_config_id, payload.tool_ids)
    agent = Agent(workspace_id=ctx.workspace.id, name=payload.name.strip(), description=payload.description,
                  created_by=ctx.user.id, current_version=1)
    db.add(agent)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise conflict("An agent with this name already exists") from None
    cfg = payload.model_dump(include=set(CONFIG_FIELDS))
    _add_version(db, ctx, agent, 1, cfg, tools)
    audit_service.record(db, "agent.create", ctx=ctx, resource_type="agent", resource_id=agent.id,
                         data={"name": agent.name, "tools": [t.name for t in tools]})
    return agent


def _load(db: Session, ctx: RequestContext, agent_id: str) -> Agent:
    agent = db.scalar(
        select(Agent).where(Agent.id == agent_id, Agent.workspace_id == ctx.workspace.id)
        .options(selectinload(Agent.versions).selectinload(AgentVersion.tools).selectinload(AgentToolAssignment.tool))
    )
    if agent is None:
        raise not_found("Agent")
    return agent


get_agent = _load


def list_agents(db: Session, ctx: RequestContext, include_inactive: bool = True) -> list[Agent]:
    q = (
        select(Agent).where(Agent.workspace_id == ctx.workspace.id).order_by(Agent.name)
        .options(selectinload(Agent.versions).selectinload(AgentVersion.tools).selectinload(AgentToolAssignment.tool))
    )
    if not include_inactive:
        q = q.where(Agent.is_active.is_(True))
    return list(db.scalars(q))


def update_agent(db: Session, ctx: RequestContext, agent_id: str, payload: AgentUpdate) -> Agent:
    agent = _load(db, ctx, agent_id)
    current = next(v for v in agent.versions if v.version == agent.current_version)
    changed: dict = {}
    if payload.name is not None and payload.name.strip() != agent.name:
        agent.name = payload.name.strip()
        changed["name"] = agent.name
    if payload.description is not None:
        agent.description = payload.description
    if payload.is_active is not None and payload.is_active != agent.is_active:
        agent.is_active = payload.is_active
        changed["is_active"] = agent.is_active

    new_cfg = {f: getattr(current, f) for f in CONFIG_FIELDS}
    given = payload.model_dump(exclude_unset=True)
    for f in CONFIG_FIELDS:
        if f in given and given[f] != new_cfg[f]:
            new_cfg[f] = given[f]
    current_tool_ids = sorted(a.tool_id for a in current.tools)
    new_tool_ids = sorted(set(given["tool_ids"])) if given.get("tool_ids") is not None else current_tool_ids
    config_changed = new_cfg != {f: getattr(current, f) for f in CONFIG_FIELDS} or new_tool_ids != current_tool_ids
    if config_changed:  # configuration is immutable per version: any change creates a new one
        tools = _validate_refs(db, ctx, new_cfg["provider_config_id"], new_tool_ids)
        agent.current_version += 1
        _add_version(db, ctx, agent, agent.current_version, new_cfg, tools)
        changed["new_version"] = agent.current_version
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise conflict("An agent with this name already exists") from None
    if changed:
        audit_service.record(db, "agent.update", ctx=ctx, resource_type="agent", resource_id=agent.id, data=changed)
    db.expire(agent, ["versions"])
    return _load(db, ctx, agent_id)


def delete_agent(db: Session, ctx: RequestContext, agent_id: str) -> None:
    """Agents referenced by workflow runs cannot be hard-deleted; deactivate instead."""
    from app.models import WorkflowVersion

    agent = _load(db, ctx, agent_id)
    refs = db.scalars(select(WorkflowVersion.definition).join(WorkflowVersion.workflow)
                      .where(WorkflowVersion.workflow.has(workspace_id=ctx.workspace.id)))
    if any(any(s.get("agent_id") == agent.id for s in (d or {}).get("steps", [])) for d in refs):
        raise conflict("This agent is used by workflows. Deactivate it instead.", "agent_in_use")
    audit_service.record(db, "agent.delete", ctx=ctx, resource_type="agent", resource_id=agent.id,
                         data={"name": agent.name})
    db.delete(agent)


def agent_out(db: Session, agent: Agent, version: AgentVersion | None = None) -> dict:
    v = version or next(x for x in agent.versions if x.version == agent.current_version)
    provider_name = None
    if v.provider_config_id:
        provider_name = db.scalar(select(LLMProviderConfig.name).where(LLMProviderConfig.id == v.provider_config_id))
    return {
        "id": agent.id, "name": agent.name, "description": agent.description, "is_active": agent.is_active,
        "current_version": agent.current_version, "created_at": agent.created_at, "updated_at": agent.updated_at,
        "config": {
            "version": v.version, "role": v.role, "system_instructions": v.system_instructions,
            "provider_config_id": v.provider_config_id, "provider_name": provider_name, "model": v.model,
            "temperature": v.temperature, "max_tokens": v.max_tokens, "timeout_seconds": v.timeout_seconds,
            "max_tool_iterations": v.max_tool_iterations,
            "tools": [{"id": a.tool.id, "name": a.tool.name, "display_name": a.tool.display_name} for a in v.tools],
            "created_at": v.created_at,
        },
    }


def count_agents(db: Session, workspace_id: str) -> int:
    return db.scalar(select(func.count()).select_from(Agent).where(Agent.workspace_id == workspace_id)) or 0
