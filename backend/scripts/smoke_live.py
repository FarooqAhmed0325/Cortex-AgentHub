"""End-to-end smoke test against a RUNNING stack (API + Celery worker + Redis + Postgres).

Usage:  python scripts/smoke_live.py [http://localhost:8000]
Uses the Mock provider (no API key needed), so it proves orchestration, queueing, pause/resume and
persistence -- not real LLM output.
"""
import sys
import time
import uuid

import httpx

sys.path.insert(0, ".")
from tests.helpers import (agent_step, approval_step, decide, edge, make_agent, make_workflow,  # noqa: E402
                           pending_approval, run_detail, signup, start_run)

base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
client = httpx.Client(base_url=base, timeout=30)


def wait(run_id, h, want, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        d = run_detail(client, h, run_id)
        if d["status"] in want:
            return d
        time.sleep(0.5)
    raise SystemExit(f"timeout waiting for {want}; last status {d['status']}")


tag = uuid.uuid4().hex[:6]
h = signup(client, email=f"smoke-{tag}@example.com", name="Smoke", workspace=f"Smoke {tag}")
writer = make_agent(client, h, "Writer", "Write concisely.", tools=("calculator",))
reviewer = make_agent(client, h, "Editor", "Polish the draft.")
steps = [agent_step("draft", writer, "calculate: 6*7 then write about {{input.topic}}", attempts=2),
         agent_step("polish", reviewer, "Polish: {{steps.draft.output}}"),
         approval_step("signoff")]
wf = make_workflow(client, h, "Smoke flow", steps,
                   [edge("draft", "polish"), edge("polish", "signoff"), edge("signoff", "draft", "rejected")],
                   input_schema=[{"name": "topic", "type": "string", "required": True}])

# 1) run -> real Celery worker executes -> pauses at the approval and releases the worker
run = start_run(client, h, wf, {"topic": "queues"})
d = wait(run, h, {"waiting_for_approval", "failed"})
assert d["status"] == "waiting_for_approval", d
assert d["uses_mock"] is True
print("paused at approval; steps:", [(s["step_id"], s["status"]) for s in d["steps"]])

# 2) reject with feedback -> loops back to draft, pauses again
ap = pending_approval(client, h)
assert decide(client, h, ap["id"], "reject", "shorter please").status_code == 200
time.sleep(1)
d = wait(run, h, {"waiting_for_approval", "failed"})
assert d["status"] == "waiting_for_approval" and len(d["steps"]) >= 4, d
# 3) duplicate decision on the old approval must be refused
assert decide(client, h, ap["id"], "approve").status_code == 409

# 4) approve -> worker resumes -> completes
ap2 = pending_approval(client, h)
assert ap2 and ap2["id"] != ap["id"]
assert decide(client, h, ap2["id"], "approve", "ok").status_code == 200
d = wait(run, h, {"completed", "failed"})
assert d["status"] == "completed", d
print("completed; output starts:", (d["output"] or {}).get("text", "")[:80])
q = client.get("/api/v1/task-queue", headers=h).json()
print("queue: broker_ok=%s workers=%s" % (q["broker_ok"], q["workers"]))
assert q["broker_ok"] and q["workers"], q
print("SMOKE OK")
