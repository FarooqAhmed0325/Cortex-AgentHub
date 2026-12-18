"""End-to-end engine tests through the real API, Postgres, LangGraph checkpointer and (eager) Celery tasks."""

from datetime import date, timedelta

from sqlalchemy import select

from app.core.config import get_settings
from app.db.base import reset_engine, session_scope, utcnow
from app.llm.base import LLMResponse, ProviderError
from app.models import ApprovalRequest, AuditLog, RunEvent, Workflow, WorkflowRun, WorkflowSchedule
from app.orchestration.executor import process_run, reset_checkpointer
from app.services import run_service, schedule_service
from app.workers.tasks import dispatch_run, process_run_task, reconcile_runs
from tests.helpers import (
    agent_step, approval_step, decide, edge, make_agent, make_workflow, pending_approval, run_detail, signup, start_run,
)


def step_status(detail):
    return {(s["step_id"], s["iteration"]): s["status"] for s in detail["steps"]}


# ---- multi-agent collaboration, outputs passed between steps, tools --------------------------


def test_two_agents_collaborate_and_outputs_are_passed(client):
    h = signup(client)
    researcher = make_agent(client, h, "Researcher", "You research topics.")
    writer = make_agent(client, h, "Writer", "You write summaries.")
    wf = make_workflow(
        client, h, "Research then write",
        [agent_step("research", researcher, "Research: {{input.topic}}"),
         agent_step("write", writer, "Write a summary of:\n{{steps.research.output}}")],
        [edge("research", "write")], input_schema=[{"name": "topic", "type": "string"}])
    run = run_detail(client, h, start_run(client, h, wf, {"topic": "solar power"}))

    assert run["status"] == "completed" and run["uses_mock"] is True
    research, write = run["steps"]
    assert "Research: solar power" in research["output"]["text"]
    assert "MOCK" in research["output"]["text"]
    # step 2 genuinely received step 1's output as its input
    assert "solar power" in write["input"]["prompt"] and "MOCK" in write["input"]["prompt"]
    assert run["output"]["text"] == write["output"]["text"]
    assert all(a["is_mock"] and a["provider"] == "mock" for s in run["steps"] for a in s["attempts"])
    events = [e["type"] for e in client.get(f"/api/v1/workflow-runs/{run['id']}/events", headers=h).json()]
    assert events[0] == "run_created" and events[-1] == "run_completed" and events.count("step_succeeded") == 2


def test_agent_uses_assigned_tool(client):
    h = signup(client)
    calc = make_agent(client, h, "Analyst", "You do math.", tools=["calculator"])
    wf = make_workflow(client, h, "Math", [agent_step("calc", calc, "calculate: 2 + 3 * 4")], [])
    run = run_detail(client, h, start_run(client, h, wf))
    assert run["status"] == "completed"
    trace = run["steps"][0]["attempts"][0]["trace"]
    tool_call = next(t for t in trace if t["type"] == "tool")
    assert tool_call["name"] == "calculator" and tool_call["result"] == "14" and tool_call["ok"]
    assert "14" in run["output"]["text"]
    types = [e["type"] for e in client.get(f"/api/v1/workflow-runs/{run['id']}/events", headers=h).json()]
    assert "tool_invoked" in types


def test_agent_without_tool_cannot_use_it(client):
    h = signup(client)
    plain = make_agent(client, h, "NoTools", "No tools.")
    wf = make_workflow(client, h, "NoTool", [agent_step("a", plain, "calculate: 2+2")], [])
    run = run_detail(client, h, start_run(client, h, wf))
    assert run["status"] == "completed"
    assert not any(t["type"] == "tool" for t in run["steps"][0]["attempts"][0]["trace"])


# ---- human approval: genuine pause and resume ------------------------------------------------


def _approval_workflow(client, h, rejected_to=None):
    a, b = make_agent(client, h, "Drafter"), make_agent(client, h, "Publisher")
    edges = [edge("draft", "review"), edge("review", "publish", "approved")]
    if rejected_to:
        edges.append(edge("review", rejected_to, "rejected"))
    return make_workflow(client, h, "Approval flow", [
        agent_step("draft", a, "Draft about {{input.topic}}. {{feedback}}"),
        approval_step("review"),
        agent_step("publish", b, "Publish: {{last_output}}")], edges,
        input_schema=[{"name": "topic", "type": "string"}])


def test_approval_pauses_then_resumes_on_approve(client):
    h = signup(client)
    wf = _approval_workflow(client, h)
    run_id = start_run(client, h, wf, {"topic": "cats"})
    run = run_detail(client, h, run_id)

    assert run["status"] == "waiting_for_approval"  # execution genuinely stopped here
    assert step_status(run) == {("draft", 1): "succeeded", ("review", 1): "waiting_for_approval"}
    ap = pending_approval(client, h)
    assert ap["run_id"] == run_id and "cats" in ap["content"] and ap["workflow_name"] == "Approval flow"

    d = decide(client, h, ap["id"], "approve", "looks good")
    assert d.status_code == 200 and d.json()["status"] == "approved"
    run = run_detail(client, h, run_id)
    assert run["status"] == "completed"
    assert step_status(run)[("publish", 1)] == "succeeded"
    assert "Publish:" in run["steps"][-1]["input"]["prompt"]
    types = [e["type"] for e in client.get(f"/api/v1/workflow-runs/{run_id}/events", headers=h).json()]
    assert "approval_requested" in types and "approval_decided" in types and "run_resumed" in types


def test_pause_survives_a_full_restart(client):
    """Drop every in-process cache/pool (as a deploy would). The pause lives only in PostgreSQL."""
    h = signup(client)
    run_id = start_run(client, h, _approval_workflow(client, h), {"topic": "dogs"})
    assert run_detail(client, h, run_id)["status"] == "waiting_for_approval"
    reset_checkpointer()
    reset_engine()
    ap = pending_approval(client, h)
    assert decide(client, h, ap["id"], "approve").status_code == 200
    assert run_detail(client, h, run_id)["status"] == "completed"


def test_rejection_without_rejection_path_ends_run_as_rejected(client):
    h = signup(client)
    run_id = start_run(client, h, _approval_workflow(client, h), {"topic": "x"})
    ap = pending_approval(client, h)
    assert decide(client, h, ap["id"], "reject", "").status_code == 400  # feedback is required
    assert decide(client, h, ap["id"], "reject", "Not good enough").status_code == 200
    run = run_detail(client, h, run_id)
    assert run["status"] == "rejected"
    assert ("publish", 1) not in step_status(run)  # the downstream step never ran
    assert run["approvals"][0]["comment"] == "Not good enough"


def test_rejection_loops_back_with_feedback_then_completes(client):
    h = signup(client)
    run_id = start_run(client, h, _approval_workflow(client, h, rejected_to="draft"), {"topic": "birds"})
    ap1 = pending_approval(client, h)
    decide(client, h, ap1["id"], "reject", "Add more detail about wings")
    run = run_detail(client, h, run_id)
    assert run["status"] == "waiting_for_approval"  # paused again at the second review
    assert step_status(run)[("draft", 2)] == "succeeded"
    assert "Add more detail about wings" in next(s for s in run["steps"] if s["step_id"] == "draft" and s["iteration"] == 2)["input"]["prompt"]
    ap2 = pending_approval(client, h)
    assert ap2["id"] != ap1["id"]
    decide(client, h, ap2["id"], "approve")
    run = run_detail(client, h, run_id)
    assert run["status"] == "completed" and step_status(run)[("review", 2)] == "succeeded"


def test_duplicate_and_late_decisions_are_rejected(client):
    h = signup(client)
    run_id = start_run(client, h, _approval_workflow(client, h), {"topic": "x"})
    ap = pending_approval(client, h)
    assert decide(client, h, ap["id"], "approve").status_code == 200
    again = decide(client, h, ap["id"], "reject", "changed my mind")
    assert again.status_code == 409 and again.json()["error"]["code"] == "already_decided"
    with session_scope() as db:
        assert db.scalar(select(ApprovalRequest.status)) == "approved"
    assert run_detail(client, h, run_id)["status"] == "completed"


def test_cancel_while_waiting_for_approval(client):
    h = signup(client)
    run_id = start_run(client, h, _approval_workflow(client, h), {"topic": "x"})
    ap = pending_approval(client, h)
    assert client.post(f"/api/v1/workflow-runs/{run_id}/cancel", headers=h).json()["status"] == "cancelled"
    assert decide(client, h, ap["id"], "approve").status_code == 409
    assert client.post(f"/api/v1/workflow-runs/{run_id}/cancel", headers=h).status_code == 409


# ---- failures, retries, idempotency, limits --------------------------------------------------


class FlakyProvider:
    name, is_mock = "flaky", False

    def __init__(self, fail_times, retryable=True):
        self.calls, self.fail_times, self.retryable = 0, fail_times, retryable

    def chat(self, **kw):
        self.calls += 1
        if self.calls <= self.fail_times:
            raise ProviderError("simulated outage", retryable=self.retryable)
        return LLMResponse(content="recovered output", prompt_tokens=5, completion_tokens=2, model="flaky-1")


def test_step_retries_with_bounded_attempts_then_succeeds(client, monkeypatch):
    h = signup(client)
    provider = FlakyProvider(fail_times=2)
    monkeypatch.setattr("app.orchestration.nodes.build_provider", lambda cfg: provider)
    wf = make_workflow(client, h, "Retry", [agent_step("a", make_agent(client, h), "go", attempts=3)], [])
    run = run_detail(client, h, start_run(client, h, wf))
    assert run["status"] == "completed" and run["uses_mock"] is False
    attempts = run["steps"][0]["attempts"]
    assert [a["status"] for a in attempts] == ["failed", "failed", "succeeded"]
    assert attempts[0]["error"] == "simulated outage" and attempts[2]["model"] == "flaky-1"
    assert sum(e["type"] == "step_retry" for e in client.get(f"/api/v1/workflow-runs/{run['id']}/events", headers=h).json()) == 2


def test_retries_are_bounded_and_nonretryable_errors_fail_fast(client, monkeypatch):
    h = signup(client)
    always = FlakyProvider(fail_times=99)
    monkeypatch.setattr("app.orchestration.nodes.build_provider", lambda cfg: always)
    wf = make_workflow(client, h, "Bounded", [agent_step("a", make_agent(client, h), "go", attempts=3)], [])
    run = run_detail(client, h, start_run(client, h, wf))
    assert run["status"] == "failed" and always.calls == 3 and "simulated outage" in run["error"]

    fatal = FlakyProvider(fail_times=99, retryable=False)
    monkeypatch.setattr("app.orchestration.nodes.build_provider", lambda cfg: fatal)
    run2 = run_detail(client, h, start_run(client, h, wf))
    assert run2["status"] == "failed" and fatal.calls == 1  # no pointless retries


def test_failed_run_can_be_retried_and_resumes_from_failed_step(client, monkeypatch):
    h = signup(client)
    ok_agent, bad_agent = make_agent(client, h, "OK"), make_agent(client, h, "Flaky")
    wf = make_workflow(client, h, "Resume", [agent_step("first", ok_agent, "one"), agent_step("second", bad_agent, "two")],
                       [edge("first", "second")])
    provider = FlakyProvider(fail_times=0)
    real_build = __import__("app.llm.factory", fromlist=["build_provider"]).build_provider
    broken = {"on": True}

    def build(cfg):
        return FlakyProvider(fail_times=99, retryable=False) if broken["on"] and cfg.provider == "mock" and broken.get("armed") else real_build(cfg)

    monkeypatch.setattr("app.orchestration.nodes.build_provider", build)
    # let step 1 pass with the real mock provider, break provider only when step 2 starts
    from app.orchestration import nodes
    original = nodes._load_agent_config

    def load(ctx, step):
        broken["armed"] = step["id"] == "second"
        return original(ctx, step)

    monkeypatch.setattr(nodes, "_load_agent_config", load)
    run_id = start_run(client, h, wf)
    run = run_detail(client, h, run_id)
    assert run["status"] == "failed" and step_status(run) == {("first", 1): "succeeded", ("second", 1): "failed"}

    broken["on"] = False  # "fix" the outage, then retry through the API
    r = client.post(f"/api/v1/workflow-runs/{run_id}/retry", headers=h)
    assert r.status_code == 202
    run = run_detail(client, h, run_id)
    assert run["status"] == "completed" and run["retry_count"] == 1
    first = next(s for s in run["steps"] if s["step_id"] == "first")
    second = next(s for s in run["steps"] if s["step_id"] == "second")
    assert len(first["attempts"]) == 1  # completed work was NOT re-executed
    assert [a["status"] for a in second["attempts"]] == ["failed", "succeeded"]
    assert client.post(f"/api/v1/workflow-runs/{run_id}/retry", headers=h).status_code == 409  # only failed runs


def test_mock_failure_directive_marks_run_failed(client):
    h = signup(client)
    wf = make_workflow(client, h, "Fail", [agent_step("a", make_agent(client, h), "[[mock:fail]]", attempts=2)], [])
    run = run_detail(client, h, start_run(client, h, wf))
    assert run["status"] == "failed" and len(run["steps"][0]["attempts"]) == 2


def test_duplicate_delivery_is_idempotent(client):
    h = signup(client)
    wf = make_workflow(client, h, "Once", [agent_step("a", make_agent(client, h), "go")], [])
    run_id = start_run(client, h, wf)
    assert process_run(run_id) == "skipped"  # a second delivery of the same message does nothing
    assert process_run_task.apply(args=[run_id]).get() == "skipped"
    run = run_detail(client, h, run_id)
    assert run["status"] == "completed" and len(run["steps"]) == 1 and len(run["steps"][0]["attempts"]) == 1


def test_run_timeout(client):
    h = signup(client)
    wf_id = make_workflow(client, h, "Slow", [agent_step("a", make_agent(client, h), "go")], [])
    with session_scope() as db:
        from app.models import Workflow as W
        from app.services import workflow_service as ws
        wf = db.scalar(select(W).where(W.id == wf_id))
        version = max(wf.versions, key=lambda v: v.version)
        run = run_service.create_run(db, workflow=wf, version=version, input_data={})
        run.timeout_seconds = -5  # deadline is already in the past when the run is claimed
        run_id = run.id
    assert process_run(run_id) == "failed"
    detail = run_detail(client, h, run_id)
    assert detail["status"] == "failed" and "time limit" in detail["error"]


def test_step_execution_limit(client, monkeypatch):
    h = signup(client)
    monkeypatch.setattr(get_settings(), "max_step_executions_per_run", 3)
    run_id = start_run(client, h, _approval_workflow(client, h, rejected_to="draft"), {"topic": "x"})
    for _ in range(4):  # keep rejecting: draft, review, draft, review -> exceeds 3
        ap = pending_approval(client, h)
        if not ap:
            break
        decide(client, h, ap["id"], "reject", "again")
    run = run_detail(client, h, run_id)
    assert run["status"] == "failed" and "limit" in run["error"]


# ---- publishing, versions ------------------------------------------------------------------


def test_publish_validates_and_pins_versions_and_runs_are_immutable(client):
    h = signup(client)
    agent = make_agent(client, h, "Pinned", "v1 instructions")
    wf = make_workflow(client, h, "Pin", [agent_step("a", agent, "go")], [])
    published = client.get(f"/api/v1/workflows/{wf}", headers=h).json()["published"]
    assert published["steps"][0]["agent_version"] == 1

    run_id = start_run(client, h, wf)
    # editing the agent creates v2 but the published workflow stays pinned to v1
    r = client.patch(f"/api/v1/agents/{agent}", headers=h, json={"system_instructions": "v2 instructions"})
    assert r.json()["current_version"] == 2
    run2 = run_detail(client, h, start_run(client, h, wf))
    assert "v1 instructions" in run2["steps"][0]["output"]["text"]
    assert run_detail(client, h, run_id)["workflow_version"] == 1

    # editing the workflow makes a new draft; the published version is untouched until republished
    d = client.put(f"/api/v1/workflows/{wf}/draft", headers=h, json={"definition": {**published, "steps": [
        {**published["steps"][0], "prompt": "changed"}]}}).json()
    assert d["has_draft"] and d["latest_published_version"] == 1
    assert client.post(f"/api/v1/workflows/{wf}/publish", headers=h).json()["latest_published_version"] == 2
    run3 = run_detail(client, h, start_run(client, h, wf))
    assert run3["workflow_version"] == 2 and "agent_version" in run3["definition"]["steps"][0]
    assert "v2 instructions" in run3["steps"][0]["output"]["text"]


def test_cannot_run_unpublished_or_publish_invalid_workflow(client):
    h = signup(client)
    agent = make_agent(client, h)
    wf = make_workflow(client, h, "Draft only", [agent_step("a", agent, "x")], [], publish=False)
    assert client.post(f"/api/v1/workflows/{wf}/run", headers=h, json={"input": {}}).status_code == 400
    client.put(f"/api/v1/workflows/{wf}/draft", headers=h, json={"definition": {"steps": [], "edges": [], "start": ""}})
    r = client.post(f"/api/v1/workflows/{wf}/publish", headers=h)
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_workflow"
    v = client.post("/api/v1/workflows/validate", headers=h, json={"definition": {"steps": [], "start": "a"}}).json()
    assert not v["valid"] and v["errors"]


def test_invalid_run_input_rejected(client):
    h = signup(client)
    wf = make_workflow(client, h, "Needs input", [agent_step("a", make_agent(client, h), "{{input.topic}}")], [],
                       input_schema=[{"name": "topic", "type": "string"}])
    r = client.post(f"/api/v1/workflows/{wf}/run", headers=h, json={"input": {}})
    assert r.status_code == 422 and "topic" in r.json()["error"]["message"]


# ---- schedules, reconciler, monitoring, audit ---------------------------------------------------


def test_schedule_dispatch_creates_one_run_per_slot(client):
    h = signup(client)
    wf = make_workflow(client, h, "Cron", [agent_step("a", make_agent(client, h), "tick")], [])
    r = client.post("/api/v1/schedules", headers=h, json={"workflow_id": wf, "name": "every minute", "cron": "* * * * *", "timezone": "Asia/Karachi"})
    assert r.status_code == 201 and r.json()["next_run_at"]
    assert client.post("/api/v1/schedules", headers=h, json={"workflow_id": wf, "name": "x", "cron": "99 99 99 99 99"}).status_code == 400
    assert client.post("/api/v1/schedules", headers=h, json={"workflow_id": wf, "name": "x", "cron": "* * * * *", "timezone": "Mars/Base"}).status_code == 400
    sid = r.json()["id"]
    slot = utcnow() - timedelta(minutes=1)
    with session_scope() as db:
        db.get(WorkflowSchedule, sid).next_run_at = slot
    assert schedule_service.dispatch_due_schedules() == 1
    assert schedule_service.dispatch_due_schedules() == 0  # next slot is in the future
    # beat firing twice for the SAME slot must not duplicate (unique constraint)
    with session_scope() as db:
        db.get(WorkflowSchedule, sid).next_run_at = slot
    assert schedule_service.dispatch_due_schedules() == 0
    runs = client.get("/api/v1/workflow-runs", headers=h).json()
    assert runs["total"] == 1 and runs["items"][0]["trigger"] == "schedule" and runs["items"][0]["status"] == "completed"


def test_reconciler_recovers_unqueued_and_dead_runs(client):
    h = signup(client)
    wf_id = make_workflow(client, h, "Heal", [agent_step("a", make_agent(client, h), "go")], [])
    with session_scope() as db:
        wf = db.scalar(select(Workflow).where(Workflow.id == wf_id))
        version = max(wf.versions, key=lambda v: v.version)
        stuck = run_service.create_run(db, workflow=wf, version=version, input_data={})  # never enqueued (broker down)
        dead = run_service.create_run(db, workflow=wf, version=version, input_data={})
        stuck_id, dead_id = stuck.id, dead.id
        stuck.created_at = utcnow() - timedelta(minutes=10)
        dead.status, dead.heartbeat_at = "running", utcnow() - timedelta(minutes=30)  # worker died mid-run
    assert reconcile_runs() == 2
    assert run_detail(client, h, stuck_id)["status"] == "completed"
    d = run_detail(client, h, dead_id)
    assert d["status"] == "completed"
    with session_scope() as db:
        assert "run_recovered" in [e.type for e in db.scalars(select(RunEvent).where(RunEvent.run_id == dead_id))]


def test_dashboard_queue_and_audit_trail(client):
    h = signup(client)
    wf = _approval_workflow(client, h)
    start_run(client, h, wf, {"topic": "a"})
    start_run(client, h, wf, {"topic": "b"})
    ap = pending_approval(client, h)
    decide(client, h, ap["id"], "approve")

    dash = client.get("/api/v1/dashboard", headers=h).json()
    assert dash["counts"]["completed"] == 1 and dash["counts"]["waiting_for_approval"] == 1
    assert dash["pending_approvals"] == 1 and dash["agents"] == 2 and dash["workflows"] == 1
    days = dash["runs_by_day"]
    assert len(days) == 7 and all(day["total"] == day["completed"] + day["failed"] + day["other"] for day in days)
    first_day = date.fromisoformat(days[0]["date"])
    assert [day["date"] for day in days] == [(first_day + timedelta(days=index)).isoformat() for index in range(7)]
    assert sum(day["total"] for day in days) == 2 and sum(day["completed"] for day in days) == 1
    assert sum(day["other"] for day in days) == 1 and len(dash["recent_runs"]) == 2

    q = client.get("/api/v1/task-queue", headers=h).json()
    assert q["counts"]["waiting_for_approval"] == 1 and [i["status"] for i in q["items"]] == ["waiting_for_approval"]
    assert q["broker_ok"] is True

    actions = [a["action"] for a in client.get("/api/v1/audit-logs?limit=200", headers=h).json()["items"]]
    for expected in ("auth.register", "agent.create", "workflow.create", "workflow.publish", "run.trigger", "approval.approved"):
        assert expected in actions, expected
    filtered = client.get("/api/v1/audit-logs?action=approval", headers=h).json()
    assert filtered["total"] == 1 and filtered["items"][0]["actor_email"] == "alice@example.com"


def test_run_listing_filters_and_pagination(client):
    h = signup(client)
    wf = make_workflow(client, h, "List", [agent_step("a", make_agent(client, h), "x")], [])
    for _ in range(3):
        start_run(client, h, wf)
    page = client.get("/api/v1/workflow-runs?limit=2&offset=0&status=completed", headers=h).json()
    assert page["total"] == 3 and len(page["items"]) == 2
    assert client.get("/api/v1/workflow-runs?status=failed", headers=h).json()["total"] == 0
    assert client.get("/api/v1/workflow-runs?limit=0", headers=h).status_code == 422
