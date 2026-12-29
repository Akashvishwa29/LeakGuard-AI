"""No test in this file sends external traffic."""
import json
import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import get_settings
from app.observability import adapter
from app.api.routes import safe_csv_cell


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def demo(c):
    token = c.post("/api/auth/demo-session").json()["access_token"]
    return {"Authorization": "Bearer " + token}


def test_offline_otlp_and_scoping(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "fi_api_key", "test-only")
    monkeypatch.setattr(s, "fi_secret_key", "test-only")
    monkeypatch.setattr(s, "future_agi_enabled", True)
    monkeypatch.setattr(s, "fi_https_proxy", "http://proxy.invalid:8080")
    calls = []

    def record(url, **kwargs):
        assert url == adapter.ENDPOINT and not kwargs["follow_redirects"]
        assert kwargs["headers"] == {"X-Api-Key": "test-only", "X-Secret-Key": "test-only"}
        assert kwargs["proxy"] == s.fi_https_proxy and not kwargs["trust_env"]
        calls.append(kwargs["json"])
        return httpx.Response(200, json={})

    monkeypatch.setattr(adapter.httpx, "post", record)
    a, b = demo(client), demo(client)
    def observe(h):
        return client.get("/api/observability/status", headers=h).json()
    assert not observe(a)["observer"]["verified_connection"]
    assert client.post("/api/demo/load", headers=a).json()["potential_exposure"] == 31100
    result = observe(a)
    assert result["observer"]["verified_connection"]
    assert len(calls) == 1
    resource = calls[0]["resourceSpans"][0]
    assert resource["resource"]["attributes"][0]["key"] == "project_name"
    spans = resource["scopeSpans"][0]["spans"]
    assert len(spans) == 15
    assert len({span["spanId"] for span in spans}) == 15
    assert {span["traceId"] for span in spans} == {result["observer"]["last_trace_id"]}
    assert all(span["parentSpanId"] == spans[0]["spanId"] for span in spans[1:])
    for word in ["BharatMart", "INV-", "supplier_name", "test-only", "summary", "amount", "business_id"]:
        assert word not in json.dumps(resource)
    assert len(result["recent_traces"]) == 14
    assert not observe(b)["recent_traces"]
    assert not observe(b)["observer"]["verified_connection"]
    score = client.post("/api/evaluation/run", headers=a).json()
    assert score["dataset_size"] == 105 and score["evaluator_backend"] == "LocalEvaluator"
    assert client.get("/api/evaluation/history", headers=b).json()["runs"] == []
    assert client.get("/api/dashboard/summary", headers=b).json()["latest_eval"] is None
    assert len(calls) == 1
    for response in [httpx.Response(401), httpx.Response(429), httpx.Response(200, text="bad"),
                     httpx.Response(200, json={"partialSuccess": {"rejectedSpans": "1"}})]:
        monkeypatch.setattr(adapter.httpx, "post", lambda *args, **kw: response)
        assert client.post("/api/investigations/run", headers=a).status_code == 200
        assert not observe(a)["observer"]["verified_connection"]


def test_access_and_stream(client):
    for path in ("observability/status", "evaluation/history", "ai/status"):
        assert client.get("/api/" + path).status_code == 401
    for path in ("ai/verify", "investigations/stream"):
        assert client.post("/api/" + path).status_code == 401
    assert client.get("/api/investigations/stream").status_code == 405
    h = demo(client)
    client.post("/api/demo/load", headers=h)
    stream = client.post("/api/investigations/stream", headers=h)
    assert "event: done" in stream.text and "event: tool_event" in stream.text
    assert stream.headers["cache-control"] == "no-store"
    assert "access-control-allow-origin" not in client.get("/api/health", headers={"Origin":"https://other.invalid"}).headers
    assert safe_csv_cell("  =SUM(1,2)").startswith("'")
    for ext in ("xlsx", "pdf", "jpg", "png"):
        assert client.post("/api/documents/upload", headers=h,
                           files={"files": ("test."+ext, b"wrong format")}).status_code == 400


def test_non_demo_protected(client):
    data = dict(email="local@example.invalid", full_name="Test Owner",
                password="only-a-test", business_name="Test Store")
    res = client.post("/api/auth/register", json=data).json()
    h = {"Authorization": "Bearer " + res["access_token"]}
    assert client.post("/api/demo/load", headers=h).status_code == 403
