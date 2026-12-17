"""LLM providers, tools and agents."""

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.v1.deps import require
from app.core.context import RequestContext
from app.db.base import get_db
from app.llm.factory import DEFAULT_MODELS, SUPPORTED_PROVIDERS
from app.schemas.common import PathId
from app.schemas.config import (
    AgentCreate,
    AgentOut,
    AgentUpdate,
    AgentVersionOut,
    ProviderIn,
    ProviderOut,
    ProviderTestOut,
    ProviderUpdate,
    ToolOut,
    ToolUpdate,
)
from app.services import agent_service, provider_service, tool_service

router = APIRouter(tags=["configuration"])


# ---- LLM providers ---------------------------------------------------------------------------


@router.get("/llm-providers/catalog")
def provider_catalog(ctx: RequestContext = Depends(require("providers:read"))):
    return [{"provider": k, "label": v, "default_model": DEFAULT_MODELS[k]} for k, v in SUPPORTED_PROVIDERS.items()]


@router.get("/llm-providers", response_model=list[ProviderOut])
def list_providers(ctx: RequestContext = Depends(require("providers:read")), db: Session = Depends(get_db)):
    return [provider_service.provider_out(p) for p in provider_service.list_providers(db, ctx)]


@router.post("/llm-providers", response_model=ProviderOut, status_code=201)
def create_provider(payload: ProviderIn, ctx: RequestContext = Depends(require("providers:write")),
                    db: Session = Depends(get_db)):
    p = provider_service.create_provider(db, ctx, payload)
    db.commit()
    return provider_service.provider_out(p)


@router.patch("/llm-providers/{provider_id}", response_model=ProviderOut)
def update_provider(provider_id: PathId, payload: ProviderUpdate,
                    ctx: RequestContext = Depends(require("providers:write")), db: Session = Depends(get_db)):
    p = provider_service.update_provider(db, ctx, provider_id, payload)
    db.commit()
    return provider_service.provider_out(p)


@router.delete("/llm-providers/{provider_id}", status_code=204)
def delete_provider(provider_id: PathId, ctx: RequestContext = Depends(require("providers:write")),
                    db: Session = Depends(get_db)):
    provider_service.delete_provider(db, ctx, provider_id)
    db.commit()
    return Response(status_code=204)


@router.post("/llm-providers/{provider_id}/test", response_model=ProviderTestOut)
def test_provider(provider_id: PathId, ctx: RequestContext = Depends(require("providers:write")),
                  db: Session = Depends(get_db)):
    result = provider_service.test_provider(db, ctx, provider_id)
    db.commit()
    return result


# ---- tools -----------------------------------------------------------------------------------


@router.get("/tools", response_model=list[ToolOut])
def list_tools(ctx: RequestContext = Depends(require("tools:read")), db: Session = Depends(get_db)):
    tools = tool_service.list_tools(db, ctx)
    db.commit()  # ensure_builtin_tools may have added rows
    return [tool_service.tool_out(t) for t in tools]


@router.patch("/tools/{tool_id}", response_model=ToolOut)
def update_tool(tool_id: PathId, payload: ToolUpdate, ctx: RequestContext = Depends(require("tools:write")),
                db: Session = Depends(get_db)):
    t = tool_service.update_tool(db, ctx, tool_id, payload)
    db.commit()
    return tool_service.tool_out(t)


# ---- agents ----------------------------------------------------------------------------------


@router.get("/agents", response_model=list[AgentOut])
def list_agents(active_only: bool = Query(default=False), ctx: RequestContext = Depends(require("agents:read")),
                db: Session = Depends(get_db)):
    return [agent_service.agent_out(db, a) for a in agent_service.list_agents(db, ctx, include_inactive=not active_only)]


@router.post("/agents", response_model=AgentOut, status_code=201)
def create_agent(payload: AgentCreate, ctx: RequestContext = Depends(require("agents:write")),
                 db: Session = Depends(get_db)):
    a = agent_service.create_agent(db, ctx, payload)
    db.commit()
    return agent_service.agent_out(db, agent_service.get_agent(db, ctx, a.id))


@router.get("/agents/{agent_id}", response_model=AgentOut)
def get_agent(agent_id: PathId, ctx: RequestContext = Depends(require("agents:read")), db: Session = Depends(get_db)):
    return agent_service.agent_out(db, agent_service.get_agent(db, ctx, agent_id))


@router.patch("/agents/{agent_id}", response_model=AgentOut)
def update_agent(agent_id: PathId, payload: AgentUpdate, ctx: RequestContext = Depends(require("agents:write")),
                 db: Session = Depends(get_db)):
    a = agent_service.update_agent(db, ctx, agent_id, payload)
    db.commit()
    return agent_service.agent_out(db, a)


@router.get("/agents/{agent_id}/versions", response_model=list[AgentVersionOut])
def agent_versions(agent_id: PathId, ctx: RequestContext = Depends(require("agents:read")),
                   db: Session = Depends(get_db)):
    a = agent_service.get_agent(db, ctx, agent_id)
    return [agent_service.agent_out(db, a, v)["config"] for v in sorted(a.versions, key=lambda x: -x.version)]


@router.delete("/agents/{agent_id}", status_code=204)
def delete_agent(agent_id: PathId, ctx: RequestContext = Depends(require("agents:write")),
                 db: Session = Depends(get_db)):
    agent_service.delete_agent(db, ctx, agent_id)
    db.commit()
    return Response(status_code=204)
