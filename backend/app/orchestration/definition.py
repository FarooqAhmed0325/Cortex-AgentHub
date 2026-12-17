"""Workflow definition schema + structural validation (pure Python, no database access)."""

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

STEP_ID = r"^[a-z][a-z0-9_]{0,39}$"
RESERVED_IDS = {"_rejected", "__start__", "__end__"}
_VAR = re.compile(r"\{\{\s*([A-Za-z0-9_.]+)\s*\}\}")


class RetryPolicy(BaseModel):
    max_attempts: int = Field(default=2, ge=1, le=5)
    backoff_seconds: float = Field(default=2.0, ge=0, le=30)


class Step(BaseModel):
    id: str = Field(pattern=STEP_ID)
    name: str = Field(min_length=1, max_length=120)
    type: Literal["agent", "approval"]
    # agent steps
    agent_id: str | None = None
    agent_version: int | None = Field(default=None, ge=1)  # stamped when the workflow is published
    prompt: str = Field(default="", max_length=8000)
    retry: RetryPolicy = Field(default_factory=RetryPolicy)
    # approval steps
    instructions: str = Field(default="", max_length=4000)
    content_template: str = Field(default="", max_length=4000)


class Edge(BaseModel):
    source: str
    target: str
    condition: Literal["always", "approved", "rejected"] = "always"


class InputField(BaseModel):
    name: str = Field(pattern=r"^[a-zA-Z_][a-zA-Z0-9_]{0,39}$")
    label: str = Field(default="", max_length=120)
    type: Literal["string", "text", "number", "boolean"] = "string"
    required: bool = True
    default: Any = None


class Limits(BaseModel):
    timeout_seconds: int | None = Field(default=None, ge=10, le=3600)


class WorkflowDefinition(BaseModel):
    input_schema: list[InputField] = Field(default_factory=list, max_length=20)
    steps: list[Step] = Field(min_length=1, max_length=30)
    edges: list[Edge] = Field(default_factory=list, max_length=100)
    start: str
    limits: Limits = Field(default_factory=Limits)

    @model_validator(mode="after")
    def _check_structure(self) -> "WorkflowDefinition":
        errors = structure_errors(self)
        if errors:
            raise ValueError("; ".join(errors))
        return self


def referenced_vars(template: str) -> list[str]:
    return _VAR.findall(template or "")


def structure_errors(defn: WorkflowDefinition) -> list[str]:
    errors: list[str] = []
    ids = [s.id for s in defn.steps]
    by_id = {s.id: s for s in defn.steps}
    if len(set(ids)) != len(ids):
        errors.append("step ids must be unique")
    for sid in ids:
        if sid in RESERVED_IDS:
            errors.append(f"step id '{sid}' is reserved")
    if defn.start not in by_id:
        errors.append(f"start step '{defn.start}' does not exist")
    for s in defn.steps:
        if s.type == "agent" and not s.agent_id:
            errors.append(f"agent step '{s.id}' needs an agent")

    seen: set[tuple[str, str]] = set()
    out: dict[str, list[Edge]] = {sid: [] for sid in ids}
    for e in defn.edges:
        if e.source not in by_id or e.target not in by_id:
            errors.append(f"edge {e.source}->{e.target} references an unknown step")
            continue
        allowed = {"always"} if by_id[e.source].type == "agent" else {"approved", "rejected"}
        if e.condition not in allowed:
            errors.append(f"step '{e.source}' ({by_id[e.source].type}) cannot have a '{e.condition}' edge")
        if (e.source, e.condition) in seen:
            errors.append(f"step '{e.source}' has more than one '{e.condition}' edge")
        seen.add((e.source, e.condition))
        out[e.source].append(e)

    if defn.start in by_id and not errors:
        # every step must be reachable from start
        reach, stack = set(), [defn.start]
        while stack:
            n = stack.pop()
            if n in reach:
                continue
            reach.add(n)
            stack.extend(e.target for e in out[n])
        for sid in ids:
            if sid not in reach:
                errors.append(f"step '{sid}' is not reachable from the start step")
        # loops are only allowed through a human 'rejected' edge (prevents unattended infinite loops)
        state: dict[str, int] = {}

        def dfs(n: str) -> bool:
            state[n] = 1
            for e in out[n]:
                if e.condition == "rejected":
                    continue
                if state.get(e.target) == 1 or (state.get(e.target) is None and dfs(e.target)):
                    return True
            state[n] = 2
            return False

        if dfs(defn.start):
            errors.append("cycles are only allowed through a 'rejected' approval edge")

    names = {f.name for f in defn.input_schema}
    for s in defn.steps:
        for tpl in (s.prompt, s.content_template, s.instructions):
            for var in referenced_vars(tpl):
                if var in ("last_output", "feedback"):
                    continue
                if var.startswith("input."):
                    if var[6:] not in names:
                        errors.append(f"step '{s.id}' uses unknown input '{var[6:]}'")
                elif var.startswith("steps.") and var.endswith(".output"):
                    if var[6:-7] not in by_id:
                        errors.append(f"step '{s.id}' references unknown step '{var[6:-7]}'")
                else:
                    errors.append(f"step '{s.id}' uses unknown variable '{{{{{var}}}}}'")
    return errors


def validate_run_input(defn: WorkflowDefinition, data: dict[str, Any]) -> dict[str, Any]:
    """Validate/coerce user-supplied run input against the workflow's input schema."""
    clean: dict[str, Any] = {}
    problems: list[str] = []
    declared = {f.name: f for f in defn.input_schema}
    for key in data:
        if key not in declared:
            problems.append(f"unknown input '{key}'")
    for f in defn.input_schema:
        raw = data.get(f.name, f.default)
        if raw is None or raw == "":
            if f.required:
                problems.append(f"input '{f.name}' is required")
            continue
        try:
            if f.type == "number":
                clean[f.name] = float(raw) if not isinstance(raw, (int, float)) else raw
            elif f.type == "boolean":
                if isinstance(raw, str):
                    if raw.lower() not in ("true", "false"):
                        raise ValueError
                    raw = raw.lower() == "true"
                clean[f.name] = bool(raw)
            else:
                text = str(raw)
                if len(text) > 20_000:
                    raise ValueError("too long")
                clean[f.name] = text
        except (ValueError, TypeError):
            problems.append(f"input '{f.name}' must be a valid {f.type}")
    if problems:
        raise ValueError("; ".join(problems))
    return clean
