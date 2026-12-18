from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, SecretStr

from app.schemas.common import ORM

# ---- LLM providers ---------------------------------------------------------------------------


class ProviderIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    provider: Literal["groq", "openrouter", "mock"]
    default_model: str | None = Field(default=None, max_length=120)
    api_key: SecretStr | None = Field(default=None, max_length=500)


class ProviderUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    default_model: str | None = Field(default=None, min_length=1, max_length=120)
    api_key: SecretStr | None = Field(default=None, min_length=8, max_length=500)  # replaces the stored key
    is_active: bool | None = None


class ProviderOut(ORM):
    id: str
    name: str
    provider: str
    default_model: str
    key_hint: str | None  # masked; the key itself is never returned
    is_active: bool
    created_at: datetime
    is_mock: bool = False
    has_key: bool = False


class ProviderTestOut(BaseModel):
    ok: bool
    is_mock: bool
    message: str
    latency_ms: int


# ---- tools -----------------------------------------------------------------------------------


class ToolOut(ORM):
    id: str
    name: str
    display_name: str
    description: str
    config: dict
    is_enabled: bool
    risk: str = "low"


class ToolUpdate(BaseModel):
    is_enabled: bool | None = None
    config: dict | None = None


# ---- agents ----------------------------------------------------------------------------------


class AgentConfigIn(BaseModel):
    role: str = Field(default="", max_length=200)
    system_instructions: str = Field(min_length=1, max_length=8000)
    provider_config_id: str
    model: str | None = Field(default=None, max_length=120)
    temperature: float = Field(default=0.2, ge=0, le=2)
    max_tokens: int = Field(default=1024, ge=16, le=8192)
    timeout_seconds: int = Field(default=60, ge=5, le=300)
    max_tool_iterations: int = Field(default=5, ge=0, le=10)
    tool_ids: list[str] = Field(default_factory=list, max_length=20)


class AgentCreate(AgentConfigIn):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)


class AgentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None
    role: str | None = Field(default=None, max_length=200)
    system_instructions: str | None = Field(default=None, min_length=1, max_length=8000)
    provider_config_id: str | None = None
    model: str | None = Field(default=None, max_length=120)
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, ge=16, le=8192)
    timeout_seconds: int | None = Field(default=None, ge=5, le=300)
    max_tool_iterations: int | None = Field(default=None, ge=0, le=10)
    tool_ids: list[str] | None = Field(default=None, max_length=20)


class AgentToolRef(BaseModel):
    id: str
    name: str
    display_name: str


class AgentVersionOut(BaseModel):
    version: int
    role: str
    system_instructions: str
    provider_config_id: str | None
    provider_name: str | None
    model: str | None
    temperature: float
    max_tokens: int
    timeout_seconds: int
    max_tool_iterations: int
    tools: list[AgentToolRef]
    created_at: datetime


class AgentOut(BaseModel):
    id: str
    name: str
    description: str
    is_active: bool
    current_version: int
    created_at: datetime
    updated_at: datetime
    config: AgentVersionOut
