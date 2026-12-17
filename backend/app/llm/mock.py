"""Deterministic Mock provider for development and tests.

It performs NO model inference. Every output is prefixed with a visible label and every execution attempt is
stored with is_mock=True so the UI can never present it as real LLM output.

Test directives understood in the prompt:
  calculate: <expr>   -> calls the `calculator` tool if the agent has it
  mentions time/date  -> calls `current_time` if the agent has it
  [[mock:fail]]       -> simulates a retryable provider failure
"""

import json
import re
from typing import Any

from app.llm.base import LLMResponse, ProviderError, ToolCall

MOCK_LABEL = "[MOCK OUTPUT: produced by the Mock provider, not a real LLM]"


class MockProvider:
    name = "mock"
    is_mock = True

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
        system = next((m["content"] for m in messages if m["role"] == "system"), "")
        user = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        tool_results = [m["content"] for m in messages if m["role"] == "tool"]
        available = {t["function"]["name"] for t in (tools or [])}

        if "[[mock:fail]]" in user:
            raise ProviderError("Mock provider simulated failure", retryable=True)

        if available and not tool_results:
            expr = re.search(r"calculate:\s*([0-9+\-*/().%\s]+)", user, re.I)
            if expr and "calculator" in available:
                return self._tool_call("calculator", {"expression": expr.group(1).strip()}, system, user)
            if "current_time" in available and re.search(r"\b(time|date|today)\b", user, re.I):
                return self._tool_call("current_time", {}, system, user)

        lines = [MOCK_LABEL, f"Agent: {system.strip().splitlines()[0][:80] if system.strip() else '(no instructions)'}"]
        lines.append(f"Task: {user.strip()[:400]}")
        if tool_results:
            lines.append("Tool results: " + " | ".join(r[:200] for r in tool_results))
        text = "\n".join(lines)
        return LLMResponse(
            content=text, prompt_tokens=_tokens(system + user), completion_tokens=_tokens(text), model="mock"
        )

    @staticmethod
    def _tool_call(name: str, args: dict, system: str, user: str) -> LLMResponse:
        return LLMResponse(
            content=None,
            tool_calls=[ToolCall(id="mock_call_1", name=name, arguments=json.dumps(args))],
            prompt_tokens=_tokens(system + user),
            completion_tokens=10,
            model="mock",
        )


def _tokens(text: str) -> int:
    return max(1, len(text) // 4)
