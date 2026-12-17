"""Small helpers that drive the real HTTP API (so tests exercise auth, RBAC, validation and the engine)."""

PASSWORD = "Sup3rSecret!"


def signup(client, email="alice@example.com", name="Alice", workspace="Acme"):
    r = client.post("/api/v1/auth/register", json={
        "email": email, "password": PASSWORD, "full_name": name, "workspace_name": workspace})
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).json()
    return {"Authorization": f"Bearer {token}", "X-Workspace-Id": me["workspaces"][0]["workspace_id"]}


def mock_provider_id(client, h):
    providers = client.get("/api/v1/llm-providers", headers=h).json()
    return next(p["id"] for p in providers if p["provider"] == "mock")


def tool_ids(client, h, *names):
    tools = {t["name"]: t["id"] for t in client.get("/api/v1/tools", headers=h).json()}
    return [tools[n] for n in names]


def make_agent(client, h, name="Researcher", instructions="You are a careful assistant.", tools=(), **extra):
    body = {"name": name, "system_instructions": instructions, "provider_config_id": mock_provider_id(client, h),
            "tool_ids": tool_ids(client, h, *tools), **extra}
    r = client.post("/api/v1/agents", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def agent_step(step_id, agent_id, prompt="", attempts=1, backoff=0):
    return {"id": step_id, "name": step_id.replace("_", " ").title(), "type": "agent", "agent_id": agent_id,
            "prompt": prompt, "retry": {"max_attempts": attempts, "backoff_seconds": backoff}}


def approval_step(step_id, instructions="Please review"):
    return {"id": step_id, "name": step_id.replace("_", " ").title(), "type": "approval",
            "instructions": instructions}


def edge(source, target, condition="always"):
    return {"source": source, "target": target, "condition": condition}


def make_workflow(client, h, name, steps, edges, input_schema=None, publish=True):
    definition = {"input_schema": input_schema or [], "steps": steps, "edges": edges, "start": steps[0]["id"],
                  "limits": {}}
    r = client.post("/api/v1/workflows", headers=h, json={"name": name, "definition": definition})
    assert r.status_code == 201, r.text
    wf_id = r.json()["id"]
    if publish:
        p = client.post(f"/api/v1/workflows/{wf_id}/publish", headers=h)
        assert p.status_code == 200, p.text
    return wf_id


def start_run(client, h, wf_id, data=None):
    r = client.post(f"/api/v1/workflows/{wf_id}/run", headers=h, json={"input": data or {}})
    assert r.status_code == 202, r.text
    return r.json()["id"]


def run_detail(client, h, run_id):
    r = client.get(f"/api/v1/workflow-runs/{run_id}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def pending_approval(client, h):
    r = client.get("/api/v1/approvals?status=pending", headers=h).json()
    return r["items"][0] if r["items"] else None


def decide(client, h, approval_id, decision, comment=""):
    return client.post(f"/api/v1/approvals/{approval_id}/decision", headers=h,
                       json={"decision": decision, "comment": comment})
