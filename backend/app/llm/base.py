"""Provider-agnostic LLM interface. Messages/tools use the OpenAI-compatible chat format."""

from dataclasses import dataclass, field
from typing import Any, Protocol


class ProviderError(Exception):
    """Raised by providers. `retryable` tells the step runner whether another attempt can help."""

    def __init__(self, message: str, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # JSON string, exactly as produced by the model


@dataclass
class LLMResponse:
    content: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model: str = ""


class LLMProvider(Protocol):
    name: str
    is_mock: bool

    def chat(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        temperature: float,
        max_tokens: int,
        timeout: float,
    ) -> LLMResponse: ...
