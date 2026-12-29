import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.agent import omega_worker
from app.core.config import get_settings


def test_restrict_simulation():
    with TestClient(app) as c:
        reg = c.post("/api/auth/register", json=dict(full_name="Test Owner",
            email=f"{uuid4().hex}@example.com", password="LocalTest1234", business_name="Test Store"))
        auth = {"Authorization": "Bearer " + reg.json()["access_token"]}
        assert c.post("/api/investigations/stream?simulate=true", headers=auth).status_code == 403


@pytest.mark.skipif(not omega_worker.installed(), reason="npm ci --prefix omega")
def test_omega_interrupt_after_commit():
    with TestClient(app) as c:
        auth = {"Authorization": "Bearer " + c.post("/api/auth/demo-session").json()["access_token"]}
        assert c.post("/api/demo/load", headers=auth).status_code == 200
        stream = c.post("/api/investigations/stream?simulate=true", headers=auth)
        events = [(block.splitlines()[0][7:], json.loads(block.splitlines()[1][6:]))
                  for block in stream.text.strip().split("\n\n")]
        assert [data["state"] for kind,data in events if kind == "omega"] == [
            "started", "interrupted", "resuming", "completed"]
        assert sum(kind == "tool_event" for kind,_ in events) == 14
        kind, report = events[-1]
        assert kind == "done" and report["potential_exposure"] == 31100
        folder = get_settings().upload_path.parent / "omega-web" / report["omega_job"]
        assert (folder / "checkpoint.json").exists()
        assert any((folder / "journal").glob("*.json"))
        cases = c.get("/api/recovery", headers=auth).json()["cases"]
        assert len(cases) == len({row["id"] for row in cases}) == 4
