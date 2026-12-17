import pytest
from pydantic import ValidationError

from app.orchestration.definition import WorkflowDefinition, validate_run_input

A = "11111111-1111-1111-1111-111111111111"


def step(i, t="agent", **kw):
    base = {"id": i, "name": i, "type": t}
    if t == "agent":
        base["agent_id"] = A
    return {**base, **kw}


def defn(steps, edges, start=None, **kw):
    return {"steps": steps, "edges": edges, "start": start or steps[0]["id"], **kw}


def e(s, t, c="always"):
    return {"source": s, "target": t, "condition": c}


def test_valid_linear_and_rejection_loop():
    WorkflowDefinition.model_validate(defn([step("a"), step("b")], [e("a", "b")]))
    WorkflowDefinition.model_validate(defn(
        [step("a"), step("rev", "approval")], [e("a", "rev"), e("rev", "a", "rejected")]))


@pytest.mark.parametrize("bad,why", [
    (defn([step("a"), step("a")], []), "unique"),
    (defn([step("a")], [], start="zzz"), "start step"),
    (defn([step("a"), step("b")], []), "not reachable"),
    (defn([step("a"), step("b")], [e("a", "nope")]), "unknown step"),
    (defn([step("a"), step("b"), step("c")], [e("a", "b"), e("a", "c")]), "more than one"),
    (defn([step("a"), step("b")], [e("a", "b"), e("b", "a")]), "cycles"),
    (defn([step("a"), step("r", "approval")], [e("a", "r"), e("r", "a", "always")]), "cannot have"),
    (defn([step("a", prompt="{{steps.ghost.output}}")], []), "unknown step"),
    (defn([step("a", prompt="{{input.q}}")], []), "unknown input"),
    (defn([step("a", prompt="{{weird}}")], []), "unknown variable"),
    (defn([step("Bad-Id")], []), "pattern"),
    (defn([{"id": "a", "name": "a", "type": "agent"}], []), "needs an agent"),
])
def test_invalid_definitions(bad, why):
    with pytest.raises(ValidationError) as exc:
        WorkflowDefinition.model_validate(bad)
    assert why in str(exc.value)


def test_input_validation_and_coercion():
    d = WorkflowDefinition.model_validate(defn(
        [step("a", prompt="{{input.topic}}")], [],
        input_schema=[{"name": "topic", "type": "string"}, {"name": "n", "type": "number", "required": False},
                      {"name": "flag", "type": "boolean", "required": False}]))
    assert validate_run_input(d, {"topic": "x", "n": "3", "flag": "true"}) == {"topic": "x", "n": 3.0, "flag": True}
    for bad in ({}, {"topic": "x", "extra": 1}, {"topic": "x", "n": "abc"}, {"topic": "x", "flag": "maybe"}):
        with pytest.raises(ValueError):
            validate_run_input(d, bad)
