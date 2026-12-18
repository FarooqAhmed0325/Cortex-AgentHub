"""OpenRouter provider using its OpenAI-compatible Chat Completions API."""

import json
from typing import Any

import httpx

from app.llm.base import LLMResponse, ProviderError, ToolCall


BASE_URL = "https://openrouter.ai/api/v1"
RETRYABLE_STATUS_CODES = {408, 409, 425, 429, 500, 502, 503, 504}


class OpenRouterProvider:
    name = "openrouter"
    is_mock = False

    def __init__(self, api_key: str, client: Any | None = None):
        self._api_key = api_key
        self._client = client

    def chat(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        temperature: float,
        max_tokens: int,
        timeout: float,
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        try:
            if self._client is not None:
                response = self._client.post(
                    f"{BASE_URL}/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=timeout,
                )
            else:
                response = httpx.post(
                    f"{BASE_URL}/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=timeout,
                )

        except httpx.TimeoutException as exc:
            raise ProviderError(
                "OpenRouter temporary error: Request timed out",
                retryable=True,
            ) from exc
        except httpx.TransportError as exc:
            raise ProviderError(
                "OpenRouter temporary error: Connection failure",
                retryable=True,
            ) from exc

        try:
            data = response.json()
        except ValueError:
            data = {}

        if response.status_code in RETRYABLE_STATUS_CODES:
            raise ProviderError(
                f"OpenRouter temporary error: HTTP {response.status_code}",
                retryable=True,
            )

        if response.status_code in (401, 403):
            raise ProviderError(
                "OpenRouter rejected the API key (authentication failed)",
                retryable=False,
            )

        if not response.is_success:
            error = data.get("error", {}) if isinstance(data, dict) else {}
            message = error.get("message") if isinstance(error, dict) else None
            message = str(message or response.text or "Unknown error")[:200]

            raise ProviderError(
                f"OpenRouter API error {response.status_code}: {message}",
                retryable=False,
            )

        if not isinstance(data, dict):
            raise ProviderError("OpenRouter returned an invalid response", retryable=False)

        choices = data.get("choices") or []
        if not choices or not isinstance(choices[0], dict):
            raise ProviderError("OpenRouter returned no completion choices", retryable=False)

        message = choices[0].get("message") or {}
        if not isinstance(message, dict):
            raise ProviderError("OpenRouter returned an invalid message", retryable=False)

        tool_calls = []

        for call in message.get("tool_calls") or []:
            if not isinstance(call, dict):
                continue

            function = call.get("function") or {}
            if not isinstance(function, dict):
                continue

            call_id = call.get("id")
            name = function.get("name")
            arguments = function.get("arguments") or "{}"

            if not call_id or not name:
                continue

            if not isinstance(arguments, str):
                arguments = json.dumps(arguments)

            tool_calls.append(
                ToolCall(
                    id=str(call_id),
                    name=str(name),
                    arguments=arguments,
                )
            )

        content = message.get("content")
        if content is not None and not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=False)

        usage = data.get("usage") or {}
        if not isinstance(usage, dict):
            usage = {}

        return LLMResponse(
            content=content,
            tool_calls=tool_calls,
            prompt_tokens=usage.get("prompt_tokens") or 0,
            completion_tokens=usage.get("completion_tokens") or 0,
            model=data.get("model") or model,
        )
