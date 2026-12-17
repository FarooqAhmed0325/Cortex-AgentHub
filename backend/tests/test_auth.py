from sqlalchemy import select

from app.db.base import session_scope
from app.models import AuditLog
from tests.helpers import PASSWORD, signup


def test_register_login_me(client):
    h = signup(client)
    me = client.get("/api/v1/auth/me", headers=h).json()
    assert me["user"]["email"] == "alice@example.com"
    ws = me["workspaces"][0]
    assert set(ws["roles"]) == {"admin", "designer", "approver", "operator"}
    assert "agents:write" in ws["permissions"]
    r = client.post("/api/v1/auth/login", json={"email": "ALICE@example.com", "password": PASSWORD})
    assert r.status_code == 200 and r.json()["access_token"]


def test_duplicate_email_and_weak_password(client):
    signup(client)
    dup = client.post("/api/v1/auth/register", json={"email": "alice@example.com", "password": PASSWORD, "full_name": "X"})
    assert dup.status_code == 409
    weak = client.post("/api/v1/auth/register", json={"email": "b@example.com", "password": "alllettersnodigit", "full_name": "B"})
    assert weak.status_code == 422


def test_wrong_password_is_rejected_and_audited(client):
    signup(client)
    r = client.post("/api/v1/auth/login", json={"email": "alice@example.com", "password": "Wrong-password1"})
    assert r.status_code == 401
    with session_scope() as db:
        assert db.scalar(select(AuditLog).where(AuditLog.action == "auth.login_failed")) is not None


def test_protected_routes_need_token_and_workspace(client):
    assert client.get("/api/v1/agents").status_code == 401
    h = signup(client)
    assert client.get("/api/v1/agents", headers={"Authorization": h["Authorization"]}).status_code == 400
    bad = {**h, "X-Workspace-Id": "00000000-0000-0000-0000-000000000000"}
    assert client.get("/api/v1/agents", headers=bad).status_code == 403
    assert client.get("/api/v1/agents", headers={**h, "X-Workspace-Id": "not-a-uuid"}).status_code == 400
    assert client.get("/api/v1/agents", headers={**h, "Authorization": "Bearer garbage"}).status_code == 401


def test_refresh_rotation_and_reuse_detection(client):
    signup(client)
    old = client.cookies.get("refresh_token")
    assert old
    r1 = client.post("/api/v1/auth/refresh")
    assert r1.status_code == 200
    new = client.cookies.get("refresh_token")
    assert new and new != old
    # replaying the already-used token revokes the whole family, including the new token
    client.cookies.clear()
    client.cookies.set("refresh_token", old, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401
    client.cookies.clear()
    client.cookies.set("refresh_token", new, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_logout_revokes_refresh_token(client):
    signup(client)
    token = client.cookies.get("refresh_token")
    assert client.post("/api/v1/auth/logout").status_code == 204
    client.cookies.clear()
    client.cookies.set("refresh_token", token, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_change_password(client):
    h = signup(client)
    bad = client.post("/api/v1/auth/change-password", headers=h, json={"current_password": "nope", "new_password": "NewPassw0rd!"})
    assert bad.status_code == 401
    ok = client.post("/api/v1/auth/change-password", headers=h, json={"current_password": PASSWORD, "new_password": "NewPassw0rd!"})
    assert ok.status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": "alice@example.com", "password": PASSWORD}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "alice@example.com", "password": "NewPassw0rd!"}).status_code == 200
