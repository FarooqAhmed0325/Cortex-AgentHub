"""Groq provider (OpenAI-compatible chat completions with tool calling) via the official `groq` SDK."""

from typing import Any

import groq

from app.llm.base import LLMResponse, ProviderError, ToolCall

_RETRYABLE = (groq.RateLimitError, groq.APIConnectionError, groq.APITimeoutError, groq.InternalServerError)


class GroqProvider:
    name = "groq"
    is_mock = False

    def __init__(self, api_key: str, client: Any | None = None):
        # max_retries=0: retries are owned by the workflow step policy so every attempt is recorded.
        self._client = client or groq.Groq(api_key=api_key, max_retries=0)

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
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "timeout": timeout,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        try:
            resp = self._client.chat.completions.create(**kwargs)
        except _RETRYABLE as exc:
            raise ProviderError(f"Groq temporary error: {type(exc).__name__}", retryable=True) from exc
        except groq.AuthenticationError as exc:
            raise ProviderError("Groq rejected the API key (authentication failed)", retryable=False) from exc
        except groq.APIStatusError as exc:
            raise ProviderError(f"Groq API error {exc.status_code}: {_short(exc)}", retryable=False) from exc

        choice = resp.choices[0]
        msg = choice.message
        calls = [
            ToolCall(id=tc.id, name=tc.function.name, arguments=tc.function.arguments or "{}")
            for tc in (msg.tool_calls or [])
        ]
        usage = getattr(resp, "usage", None)
        return LLMResponse(
            content=msg.content,
            tool_calls=calls,
            prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
            model=getattr(resp, "model", model),
        )


def _short(exc: Exception) -> str:
    return str(exc)[:200]
