import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.context import RequestContext
from app.core.errors import bad_request, not_found
from app.models import Tool
from app.schemas.config import ToolUpdate
from app.services import audit_service
from app.tools.registry import REGISTRY

_DOMAIN = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$")


def ensure_builtin_tools(db: Session, workspace_id: str) -> None:
    """Make sure every built-in tool exists as a row for this workspace (idempotent)."""
    existing = set(db.scalars(select(Tool.name).where(Tool.workspace_id == workspace_id)))
    for name, spec in REGISTRY.items():
        if name not in existing:
            db.add(
                Tool(
                    workspace_id=workspace_id, name=name, display_name=spec.display_name,
                    description=spec.description, config=dict(spec.default_config), is_enabled=True,
                )
            )
    db.flush()


def list_tools(db: Session, ctx: RequestContext) -> list[Tool]:
    ensure_builtin_tools(db, ctx.workspace.id)
    return list(db.scalars(select(Tool).where(Tool.workspace_id == ctx.workspace.id).order_by(Tool.name)))


def _clean_config(name: str, config: dict) -> dict:
    allowed_keys = set(REGISTRY[name].default_config)
    unknown = set(config) - allowed_keys
    if unknown:
        raise bad_request(f"Unknown config key(s) for '{name}': {', '.join(sorted(unknown))}")
    clean = dict(config)
    if "allowed_domains" in clean:
        domains = clean["allowed_domains"]
        if not isinstance(domains, list) or len(domains) > 20:
            raise bad_request("allowed_domains must be a list of at most 20 domains")
        norm = []
        for d in domains:
            d = str(d).strip().lower()
            if not _DOMAIN.match(d):
                raise bad_request(f"'{d}' is not a valid public domain name")
            norm.append(d)
        clean["allowed_domains"] = sorted(set(norm))
    return clean


def update_tool(db: Session, ctx: RequestContext, tool_id: str, payload: ToolUpdate) -> Tool:
    tool = db.scalar(select(Tool).where(Tool.id == tool_id, Tool.workspace_id == ctx.workspace.id))
    if tool is None:
        raise not_found("Tool")
    if payload.is_enabled is not None:
        tool.is_enabled = payload.is_enabled
    if payload.config is not None:
        tool.config = _clean_config(tool.name, payload.config)
    audit_service.record(
        db, "tool.update", ctx=ctx, resource_type="tool", resource_id=tool.id,
        data={"name": tool.name, "is_enabled": tool.is_enabled, "config": tool.config},
    )
    return tool


def tool_out(tool: Tool) -> dict:
    spec = REGISTRY.get(tool.name)
    return {
        "id": tool.id, "name": tool.name, "display_name": tool.display_name, "description": tool.description,
        "config": tool.config or {}, "is_enabled": tool.is_enabled, "risk": spec.risk if spec else "low",
    }
