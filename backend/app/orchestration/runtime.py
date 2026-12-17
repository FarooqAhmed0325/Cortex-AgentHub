"""Agent runtime: a small LangGraph graph implementing the LLM <-> tools loop for ONE agent step.

llm node -> (tool calls requested?) -> tools node -> llm node ... -> END
The loop is bounded by `max_iterations`; after that the model is called without tools to force a final answer.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.llm.base import LLMProvider
from app.tools.registry import ToolExecutor, ToolResult


class AgentState(TypedDict, total=False):
    messages: list[dict[str, Any]]
    iteration: int
    trace: list[dict[str, Any]]
    prompt_tokens: int
    completion_tokens: int
    final: str | None


@dataclass
class AgentResult:
    text: str
    trace: list[dict[str, Any]]
    prompt_tokens: int
    completion_tokens: int
    provider: str
    model: str
    is_mock: bool


def _clip(text: str | None, n: int) -> str:
    text = text or ""
    return text if len(text) <= n else text[:n] + "…"


def run_agent(
    *,
    provider: LLMProvider,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int,
    timeout: float,
    tools: ToolExecutor,
    max_iterations: int,
    on_iteration: Callable[[], None] | None = None,
    on_tool: Callable[[str, ToolResult], None] | None = None,
) -> AgentResult:
    last_model = {"name": model}

    def llm_node(state: AgentState) -> AgentState:
        if on_iteration:
            on_iteration()  # heartbeat + cooperative cancel / timeout check
        offer_tools = bool(tools) and state["iteration"] < max_iterations
        resp = provider.chat(
            model=model,
            messages=state["messages"],
            tools=tools.schemas() if offer_tools else None,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
        )
        last_model["name"] = resp.model or model
        wants_tools = bool(resp.tool_calls) and offer_tools
        assistant: dict[str, Any] = {"role": "assistant", "content": resp.content if resp.content else None}
        if wants_tools:
            assistant["tool_calls"] = [
                {"id": tc.id, "type": "function", "function": {"name": tc.name, "arguments": tc.arguments}}
                for tc in resp.tool_calls
            ]
        else:
            assistant["content"] = resp.content or ""
        trace_entry = {
            "type": "llm",
            "iteration": state["iteration"] + 1,
            "content": _clip(resp.content, 2000),
            "tool_calls": [tc.name for tc in resp.tool_calls] if wants_tools else [],
            "prompt_tokens": resp.prompt_tokens,
            "completion_tokens": resp.completion_tokens,
        }
        return {
            "messages": state["messages"] + [assistant],
            "iteration": state["iteration"] + 1,
            "trace": state["trace"] + [trace_entry],
            "prompt_tokens": state["prompt_tokens"] + resp.prompt_tokens,
            "completion_tokens": state["completion_tokens"] + resp.completion_tokens,
            "final": None if wants_tools else (resp.content or ""),
        }

    def tools_node(state: AgentState) -> AgentState:
        calls = state["messages"][-1]["tool_calls"]
        new_messages: list[dict[str, Any]] = []
        new_trace: list[dict[str, Any]] = []
        for call in calls:
            name, args = call["function"]["name"], call["function"]["arguments"]
            result = tools.call(name, args)
            if on_tool:
                on_tool(name, result)
            new_messages.append({"role": "tool", "tool_call_id": call["id"], "content": result.content})
            new_trace.append(
                {
                    "type": "tool",
                    "name": name,
                    "arguments": _clip(args, 500),
                    "ok": result.ok,
                    "denied": result.denied,
                    "result": _clip(result.content, 1000),
                    "duration_ms": result.duration_ms,
                }
            )
        return {"messages": state["messages"] + new_messages, "trace": state["trace"] + new_trace}

    g = StateGraph(AgentState)
    g.add_node("llm", llm_node)
    g.add_node("tools", tools_node)
    g.add_edge(START, "llm")
    g.add_conditional_edges("llm", lambda s: END if s["final"] is not None else "tools", {END: END, "tools": "tools"})
    g.add_edge("tools", "llm")
    graph = g.compile()

    final = graph.invoke(
        {
            "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
            "iteration": 0,
            "trace": [],
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "final": None,
        },
        {"recursion_limit": 2 * (max_iterations + 2) + 5},
    )
    return AgentResult(
        text=final["final"] or "",
        trace=final["trace"],
        prompt_tokens=final["prompt_tokens"],
        completion_tokens=final["completion_tokens"],
        provider=provider.name,
        model=last_model["name"],
        is_mock=provider.is_mock,
    )


def system_prompt_for(role: str, instructions: str) -> str:
    return (f"Role: {role}\n\n" if role else "") + instructions
