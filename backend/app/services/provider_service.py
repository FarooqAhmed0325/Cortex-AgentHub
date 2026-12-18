import time

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.context import RequestContext
from app.core.errors import bad_request, conflict, not_found
from app.core.security import encrypt_secret, secret_hint
from app.llm.base import ProviderError
from app.llm.factory import DEFAULT_MODELS, build_provider
from app.models import AgentVersion, LLMProviderConfig
from app.schemas.config import ProviderIn, ProviderUpdate
from app.services import audit_service


def provider_out(p: LLMProviderConfig) -> dict:
    return {
        "id": p.id, "name": p.name, "provider": p.provider, "default_model": p.default_model,
        "key_hint": p.key_hint, "is_active": p.is_active, "created_at": p.created_at,
        "is_mock": p.provider == "mock", "has_key": bool(p.encrypted_api_key),
    }


def get_provider(db: Session, ctx: RequestContext, provider_id: str) -> LLMProviderConfig:
    p = db.scalar(
        select(LLMProviderConfig).where(LLMProviderConfig.id == provider_id, LLMProviderConfig.workspace_id == ctx.workspace.id)
    )
    if p is None:
        raise not_found("LLM provider")
    return p


def list_providers(db: Session, ctx: RequestContext) -> list[LLMProviderConfig]:
    return list(
        db.scalars(
            select(LLMProviderConfig).where(LLMProviderConfig.workspace_id == ctx.workspace.id)
            .order_by(LLMProviderConfig.created_at)
        )
    )


def create_provider(db: Session, ctx: RequestContext, payload: ProviderIn) -> LLMProviderConfig:
    key = payload.api_key.get_secret_value().strip() if payload.api_key else None
    if payload.provider in {"groq", "openrouter"} and (not key or len(key) < 8):
        raise bad_request(f"A {payload.provider.capitalize()} API key is required", "missing_api_key")
    p = LLMProviderConfig(
        workspace_id=ctx.workspace.id, name=payload.name.strip(), provider=payload.provider,
        default_model=(payload.default_model or DEFAULT_MODELS[payload.provider]).strip(),
        encrypted_api_key=encrypt_secret(key) if key and payload.provider != "mock" else None,
        key_hint=secret_hint(key) if key and payload.provider != "mock" else None,
        created_by=ctx.user.id,
    )
    db.add(p)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise conflict("A provider with this name already exists") from None
    audit_service.record(  # the key is deliberately NOT included
        db, "provider.create", ctx=ctx, resource_type="llm_provider", resource_id=p.id,
        data={"name": p.name, "provider": p.provider, "model": p.default_model, "has_key": bool(key)},
    )
    return p


def update_provider(db: Session, ctx: RequestContext, provider_id: str, payload: ProviderUpdate) -> LLMProviderConfig:
    p = get_provider(db, ctx, provider_id)
    changes: dict = {}
    if payload.name is not None:
        p.name = payload.name.strip()
        changes["name"] = p.name
    if payload.default_model is not None:
        p.default_model = payload.default_model.strip()
        changes["model"] = p.default_model
    if payload.is_active is not None:
        p.is_active = payload.is_active
        changes["is_active"] = p.is_active
    if payload.api_key is not None:
        if p.provider == "mock":
            raise bad_request("The Mock provider does not use an API key")
        key = payload.api_key.get_secret_value().strip()
        p.encrypted_api_key, p.key_hint = encrypt_secret(key), secret_hint(key)
        changes["api_key"] = "rotated"
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise conflict("A provider with this name already exists") from None
    audit_service.record(db, "provider.update", ctx=ctx, resource_type="llm_provider", resource_id=p.id, data=changes)
    return p


def delete_provider(db: Session, ctx: RequestContext, provider_id: str) -> None:
    p = get_provider(db, ctx, provider_id)
    in_use = db.scalar(select(AgentVersion.id).where(AgentVersion.provider_config_id == p.id).limit(1))
    if in_use:
        raise conflict("This provider is used by agents. Deactivate it instead of deleting.", "provider_in_use")
    audit_service.record(db, "provider.delete", ctx=ctx, resource_type="llm_provider", resource_id=p.id,
                         data={"name": p.name})
    db.delete(p)


def test_provider(db: Session, ctx: RequestContext, provider_id: str) -> dict:
    p = get_provider(db, ctx, provider_id)
    start = time.monotonic()
    try:
        provider = build_provider(p)
        resp = provider.chat(
            model=p.default_model, messages=[{"role": "user", "content": "Reply with the single word: pong"}],
            tools=None, temperature=0, max_tokens=16, timeout=15,
        )
        ok, msg = True, (
            "Mock provider responded (no external call was made)" if provider.is_mock
            else f"Connected. Model replied: {(resp.content or '').strip()[:60]}"
        )
        is_mock = provider.is_mock
    except ProviderError as exc:
        ok, msg, is_mock = False, str(exc), p.provider == "mock"
    except Exception as exc:
        ok, msg, is_mock = False, getattr(exc, "message", None) or f"Test failed: {type(exc).__name__}", p.provider == "mock"
    audit_service.record(db, "provider.test", ctx=ctx, resource_type="llm_provider", resource_id=p.id, data={"ok": ok})
    return {"ok": ok, "is_mock": is_mock, "message": msg, "latency_ms": int((time.monotonic() - start) * 1000)}
