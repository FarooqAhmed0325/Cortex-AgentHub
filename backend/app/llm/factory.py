"""Builds a provider instance from a stored provider configuration."""

from app.core.errors import AppError
from app.core.security import decrypt_secret
from app.llm.base import LLMProvider
from app.llm.groq_provider import GroqProvider
from app.llm.mock import MockProvider
from app.models import LLMProviderConfig

SUPPORTED_PROVIDERS = {"groq": "Groq", "mock": "Mock (testing only)"}
DEFAULT_MODELS = {"groq": "llama-3.3-70b-versatile", "mock": "mock"}


def build_provider(config: LLMProviderConfig) -> LLMProvider:
    if config.provider == "mock":
        return MockProvider()
    if config.provider == "groq":
        if not config.encrypted_api_key:
            raise AppError(400, "missing_api_key", f"Provider '{config.name}' has no API key configured")
        return GroqProvider(api_key=decrypt_secret(config.encrypted_api_key))
    raise AppError(400, "unsupported_provider", f"Unsupported provider '{config.provider}'")
