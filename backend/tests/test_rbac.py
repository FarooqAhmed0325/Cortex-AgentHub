from tests.helpers import make_agent, signup


def _add_member(client, h, email, roles):
    r = client.post("/api/v1/members", headers=h, json={"email": email, "roles": roles})
    assert r.status_code == 201, r.text
    return r.json()


def _login(make_client, email, workspace_id):
    c = make_client()
    r = c.post("/api/v1/auth/login", json={"email": email, "password": "Sup3rSecret!"})
    return c, {"Authorization": f"Bearer {r.json()['access_token']}", "X-Workspace-Id": workspace_id}


def test_role_permissions_are_enforced_server_side(client, make_client):
    admin = signup(client)
    ws = admin["X-Workspace-Id"]
    for email, roles in (("approver@example.com", ["approver"]), ("operator@example.com", ["operator"]),
                         ("designer@example.com", ["designer"])):
        signup(make_client(), email=email, name=email.split("@")[0])
        _add_member(client, admin, email, roles)

    _, approver = _login(make_client, "approver@example.com", ws)
    c_op, operator = _login(make_client, "operator@example.com", ws)
    c_de, designer = _login(make_client, "designer@example.com", ws)

    # Designer builds, but cannot manage members or decide approvals
    assert c_de.post("/api/v1/agents", headers=designer, json={}).status_code == 422  # allowed, body invalid
    make_agent(c_de, designer, "D-agent")
    assert c_de.post("/api/v1/members", headers=designer, json={"email": "x@example.com", "roles": ["operator"]}).status_code == 403
    assert c_de.get("/api/v1/approvals", headers=designer).status_code == 403

    # Operator monitors only
    assert c_op.get("/api/v1/task-queue", headers=operator).status_code == 200
    assert c_op.get("/api/v1/workflow-runs", headers=operator).status_code == 200
    assert c_op.get("/api/v1/audit-logs", headers=operator).status_code == 200
    assert c_op.post("/api/v1/agents", headers=operator, json={}).status_code == 403
    assert c_op.get("/api/v1/llm-providers", headers=operator).status_code == 403

    # Approver can review but not configure or see runs generally
    c_ap, approver = _login(make_client, "approver@example.com", ws)
    assert c_ap.get("/api/v1/approvals", headers=approver).status_code == 200
    assert c_ap.get("/api/v1/workflow-runs", headers=approver).status_code == 403
    assert c_ap.get("/api/v1/task-queue", headers=approver).status_code == 403
    assert c_ap.post("/api/v1/workflows", headers=approver, json={"name": "x"}).status_code == 403


def test_workspace_isolation(client, make_client):
    a = signup(client, "a@example.com", "A", "Tenant A")
    other = make_client()
    b = signup(other, "b@example.com", "B", "Tenant B")
    agent_a = make_agent(client, a, "Only-A")
    # B cannot read A's agent through B's workspace
    assert other.get(f"/api/v1/agents/{agent_a}", headers=b).status_code == 404
    assert agent_a not in [x["id"] for x in other.get("/api/v1/agents", headers=b).json()]
    # B cannot act inside A's workspace by swapping the header
    assert other.get("/api/v1/agents", headers={**b, "X-Workspace-Id": a["X-Workspace-Id"]}).status_code == 403
    # B cannot attach A's provider to B's agent
    prov_a = client.get("/api/v1/llm-providers", headers=a).json()[0]["id"]
    r = other.post("/api/v1/agents", headers=b, json={"name": "x", "system_instructions": "y", "provider_config_id": prov_a})
    assert r.status_code == 400


def test_last_admin_cannot_be_removed_or_demoted(client):
    admin = signup(client)
    members = client.get("/api/v1/members", headers=admin).json()
    assert len(members) == 1
    r = client.patch(f"/api/v1/members/{members[0]['id']}", headers=admin, json={"roles": ["designer"]})
    assert r.status_code == 400 and r.json()["error"]["code"] == "last_admin"
    assert client.delete(f"/api/v1/members/{members[0]['id']}", headers=admin).status_code == 400


def test_unknown_role_rejected(client):
    admin = signup(client)
    r = client.post("/api/v1/members", headers=admin, json={"email": "x@example.com", "roles": ["superuser"]})
    assert r.status_code == 422
