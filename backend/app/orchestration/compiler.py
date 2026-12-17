"""Compiles a stored workflow definition into an executable LangGraph StateGraph.

Workflows are *data* (JSON in `workflow_versions.definition`); LangGraph graphs are normally code. This module is
the bridge. Node bodies live in `nodes.py`; this file only wires structure.
"""

from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.orchestration.nodes import RunContext, make_agent_node, make_approval_node, rejected_node

REJECTED_NODE = "_rejected"


def _merge(a: dict | None, b: dict | None) -> dict:
    return {**(a or {}), **(b or {})}


class RunState(TypedDict, total=False):
    input: dict[str, Any]
    outputs: Annotated[dict[str, str], _merge]  # step_id -> latest output text
    decisions: Annotated[dict[str, dict], _merge]  # approval step_id -> latest decision
    iterations: Annotated[dict[str, int], _merge]  # step_id -> times executed (rejection loops)
    final: str  # most recent step output ({{last_output}})
    feedback: str  # reviewer comment from the latest rejection ({{feedback}})
    outcome: str  # "rejected" when a rejection ended the run


def compile_workflow(definition: dict[str, Any], ctx: RunContext, checkpointer):
    steps = {s["id"]: s for s in definition["steps"]}
    outgoing: dict[str, dict[str, str]] = {sid: {} for sid in steps}
    for e in definition.get("edges", []):
        outgoing[e["source"]][e.get("condition", "always")] = e["target"]

    g = StateGraph(RunState)
    for sid, step in steps.items():
        g.add_node(sid, make_agent_node(step, ctx) if step["type"] == "agent" else make_approval_node(step, ctx))
    g.add_node(REJECTED_NODE, rejected_node)

    g.add_edge(START, definition["start"])
    for sid, step in steps.items():
        edges = outgoing[sid]
        if step["type"] == "agent":
            g.add_edge(sid, edges.get("always", END))
        else:
            approved_target = edges.get("approved", END)
            rejected_target = edges.get("rejected", REJECTED_NODE)

            def route(state: RunState, _sid: str = sid) -> str:
                return "approved" if state["decisions"][_sid]["decision"] == "approved" else "rejected"

            g.add_conditional_edges(sid, route, {"approved": approved_target, "rejected": rejected_target})
    g.add_edge(REJECTED_NODE, END)
    return g.compile(checkpointer=checkpointer)
