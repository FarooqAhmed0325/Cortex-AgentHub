import json

import pytest
from sqlalchemy import select

from app.core.security import decrypt_secret
from app.db.base import session_scope
from app.llm.base import ProviderError
from app.llm.groq_provider import GroqProvider
from app.models import AuditLog, LLMProviderConfig
from app.tools.netguard import UrlNotAllowed, validate_url
from app.tools.registry import ToolExecutor
from tests.helpers import signup

KEY = "gsk_test_1234567890abcdef"


def test_api_key_is_encrypted_masked_and_never_returned_or_logged(client):
    h = signup(client)
    r = client.post("/api/v1/llm-providers", headers=h, json={"name": "Groq prod", "provider": "groq", "api_key": KEY})
    assert r.status_code == 201
    body = r.json()
    assert KEY not in json.dumps(body) and body["key_hint"].endswith("cdef") and body["has_key"]
    assert KEY not in client.get("/api/v1/llm-providers", headers=h).text
    with session_scope() as db:
        row = db.scalar(select(LLMProviderConfig).where(LLMProviderConfig.provider == "groq"))
        assert row.encrypted_api_key != KEY and KEY not in row.encrypted_api_key
        assert decrypt_secret(row.encrypted_api_key) == KEY
        assert KEY not in json.dumps([a.data for a in db.scalars(select(AuditLog))], default=str)


def test_groq_requires_key_and_mock_test_endpoint(client):
    h = signup(client)
    assert client.post("/api/v1/llm-providers", headers=h, json={"name": "g", "provider": "groq"}).status_code == 400
    mock = next(p for p in client.get("/api/v1/llm-providers", headers=h).json() if p["provider"] == "mock")
    t = client.post(f"/api/v1/llm-providers/{mock['id']}/test", headers=h).json()
    assert t["ok"] and t["is_mock"] and "no external call" in t["message"]


def test_provider_in_use_cannot_be_deleted(client):
    from tests.helpers import make_agent, mock_provider_id

    h = signup(client)
    make_agent(client, h)
    assert client.delete(f"/api/v1/llm-providers/{mock_provider_id(client, h)}", headers=h).status_code == 409


def test_tool_config_validation(client):
    h = signup(client)
    tools = {t["name"]: t for t in client.get("/api/v1/tools", headers=h).json()}
    http = tools["http_get"]
    assert http["config"]["allowed_domains"] == []  # safe default: nothing allowed
    ok = client.patch(f"/api/v1/tools/{http['id']}", headers=h, json={"config": {"allowed_domains": ["API.Example.com"]}})
    assert ok.json()["config"]["allowed_domains"] == ["api.example.com"]
    for bad in (["localhost"], ["10.0.0.1"], ["http://x.com"]):
        r = client.patch(f"/api/v1/tools/{http['id']}", headers=h, json={"config": {"allowed_domains": bad}})
        assert r.status_code == 400
    r = client.patch(f"/api/v1/tools/{tools['calculator']['id']}", headers=h, json={"config": {"x": 1}})
    assert r.status_code == 400


def test_calculator_is_safe():
    ex = ToolExecutor({"calculator": {}})
    assert ex.call("calculator", '{"expression": "(2+3)*4"}').content == "20"
    for evil in ("__import__('os').system('id')", "2**100000", "open('/etc/passwd')", "[1,2]"):
        res = ex.call("calculator", json.dumps({"expression": evil}))
        assert not res.ok and res.content.startswith("Error")


def test_unassigned_tool_is_denied_and_bad_args_rejected():
    ex = ToolExecutor({"calculator": {}})
    denied = ex.call("current_time", "{}")
    assert denied.denied and not denied.ok
    assert not ex.call("calculator", "{not json").ok
    assert not ex.call("calculator", "{}").ok


def test_other_builtin_tools():
    ex = ToolExecutor({"json_extract": {}, "text_stats": {}, "current_time": {}})
    assert ex.call("json_extract", json.dumps({"json_text": '{"a":[{"b":5}]}', "path": "a[0].b"})).content == "5"
    assert not ex.call("json_extract", json.dumps({"json_text": '{"a":1}', "path": "z"})).ok
    assert json.loads(ex.call("text_stats", '{"text": "Hi there. Bye."}').content)["words"] == 3
    assert ex.call("current_time", '{"timezone": "Asia/Karachi"}').ok
    assert not ex.call("current_time", '{"timezone": "Mars/Base"}').ok


@pytest.mark.parametrize("url", [
    "http://example.com/x", "https://evil.com/x", "https://127.0.0.1/x", "https://example.com@evil.com/",
    "ftp://example.com", "https://localhost/",
])
def test_ssrf_guard_blocks(url):
    with pytest.raises(UrlNotAllowed):
        validate_url(url, ["example.com"])


def test_ssrf_guard_blocks_private_resolution(monkeypatch):
    import socket

    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("10.1.2.3", 443))])
    with pytest.raises(UrlNotAllowed):
        validate_url("https://api.example.com/", ["example.com"])


class _FakeCompletions:
    def __init__(self, handler):
        self.handler = handler

    def create(self, **kw):
        return self.handler(**kw)


class _NS:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def _fake_client(handler):
    return _NS(chat=_NS(completions=_FakeCompletions(handler)))


def test_groq_provider_parses_tool_calls_and_usage():
    seen = {}

    def handler(**kw):
        seen.update(kw)
        call = _NS(id="c1", function=_NS(name="calculator", arguments='{"expression": "1+1"}'))
        return _NS(model="llama-x", usage=_NS(prompt_tokens=11, completion_tokens=3),
                   choices=[_NS(message=_NS(content=None, tool_calls=[call]))])

    p = GroqProvider("k", client=_fake_client(handler))
    r = p.chat(model="m", messages=[{"role": "user", "content": "hi"}], tools=[{"type": "function"}],
               temperature=0.1, max_tokens=50, timeout=5)
    assert r.tool_calls[0].name == "calculator" and r.prompt_tokens == 11 and r.model == "llama-x"
    assert seen["tool_choice"] == "auto" and not p.is_mock


def test_groq_provider_error_classification():
    import groq
    import httpx

    def make(exc):
        def handler(**kw):
            raise exc
        return GroqProvider("k", client=_fake_client(handler))

    req = httpx.Request("POST", "https://api.groq.com")
    kw = dict(model="m", messages=[], tools=None, temperature=0, max_tokens=1, timeout=1)
    with pytest.raises(ProviderError) as e1:
        make(groq.APIConnectionError(request=req)).chat(**kw)
    assert e1.value.retryable
    with pytest.raises(ProviderError) as e2:
        make(groq.AuthenticationError("bad", response=httpx.Response(401, request=req), body=None)).chat(**kw)
    assert not e2.value.retryable and "authentication" in str(e2.value)
