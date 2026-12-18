"""Builds a provider instance from a stored provider configuration."""

from app.core.errors import AppError
from app.core.security import decrypt_secret
from app.llm.base import LLMProvider
from app.llm.groq_provider import GroqProvider
from app.llm.mock import MockProvider
from app.llm.openrouter_provider import OpenRouterProvider
from app.models import LLMProviderConfig

SUPPORTED_PROVIDERS = {
    "groq": "Groq",
    "openrouter": "OpenRouter",
    "mock": "Mock (testing only)",
}

DEFAULT_MODELS = {
    "groq": "llama-3.3-70b-versatile",
    "openrouter": "openrouter/free",
    "mock": "mock",
}


def build_provider(config: LLMProviderConfig) -> LLMProvider:
    if config.provider == "mock":
        return MockProvider()

    if config.provider not in {"groq", "openrouter"}:
        raise AppError(
            400,
            "unsupported_provider",
            f"Unsupported provider '{config.provider}'",
        )

    if not config.encrypted_api_key:
        raise AppError(
            400,
            "missing_api_key",
            f"Provider '{config.name}' has no API key configured",
        )

    api_key = decrypt_secret(config.encrypted_api_key)

    if config.provider == "groq":
        return GroqProvider(api_key=api_key)

    return OpenRouterProvider(api_key=api_key)
