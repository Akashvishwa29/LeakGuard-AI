from pathlib import Path

from fastapi.testclient import TestClient
from app.main import app
from app.services import learning
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.db.models import TraceDelivery


def account(c):
    auth = c.post("/api/auth/demo-session").json()
    return {"Authorization": "Bearer " + auth["access_token"]}


def upload(c, auth):
    file = Path(__file__).resolve().parents[2] / "frontend/public/repeated-import.csv"
    c.post("/api/documents/upload", headers=auth, files={
        "files": (file.name, file.read_bytes(), "text/csv")}).raise_for_status()
    run = c.post("/api/investigations/run", headers=auth).raise_for_status().json()
    assert run["potential_exposure"] == 57000, run
    return {r["invoice_reference"]: r["recovery_case"]["id"]
            for r in c.get("/api/recovery", headers=auth).json()["cases"]}


def test_review_replay_and_scope(monkeypatch):
    with TestClient(app) as c:
        a,b = account(c),account(c)
        ids = upload(c,a)
        def history():
            return c.get("/api/learning", headers=a).json()
        def flag(invoice):
            c.patch("/api/recovery/" + str(ids[invoice]), headers=a, json={
                "stage":"false_positive", "correction_reason":"repeated_import",
                "evidence_note":"private owner note"}).raise_for_status()
            return history()["items"][0]
        rule = flag("LG-801")
        assert rule["state"] == "pending" and rule["evaluation"]["benchmark"] == 105
        path = "/api/learning/" + str(rule["id"])
        assert c.post(path + "/approve", headers=b).status_code == 404
        assert not c.get("/api/learning",headers=b).json()["items"]
        def run():
            return c.post("/api/investigations/run",headers=a).json()["potential_exposure"]
        assert run() == 57000
        with monkeypatch.context() as patch:
            patch.setattr(learning, "replay", lambda: {"safe":False})
            assert c.post(path + "/approve",headers=a).status_code == 409
        c.post(path + "/approve",headers=a).raise_for_status()
        assert c.post(path + "/approve",headers=a).status_code == 409
        assert run() == 7000
        assert c.patch("/api/recovery/" + str(ids["LG-801"]),headers=a,
                       json={"stage":"false_positive"}).status_code in (404,409)
        assert history()["exclusions"][0]["invoice"] == "LG-801"
        upload(c,b)
        c.post(path + "/revoke",headers=a).raise_for_status()
        assert run() == 57000
        other = flag("LG-802")
        assert other["state"] == "recorded" and other["similar"] == 1
        assert c.post("/api/learning/%d/approve" % other["id"],headers=a).status_code == 409
        with SessionLocal() as db:
            for row in db.query(TraceDelivery).all():
                assert not any(text in str(row.payload) for text in
                               ["private owner note","Demo Paper Supply","UTR10000841"])


def test_unavailable_archive(monkeypatch):
    with TestClient(app) as c:
        a = account(c)
        monkeypatch.setattr(get_settings(), "trajectdb_url", "http://127.0.0.1:1")
        upload(c,a)
        data = c.get("/api/learning",headers=a).json()
        assert data["pending"] == 1 and data["delivered"] == 0


def test_future_imports_and_rejection():
    with TestClient(app) as c:
        a = account(c)
        ids = upload(c,a)
        body = {"stage":"false_positive","correction_reason":"repeated_import"}
        endpoint = "/api/recovery/" + str(ids["LG-801"])
        c.patch(endpoint, headers=a, json=body).raise_for_status()
        assert c.patch(endpoint, headers=a, json=body).status_code == 409
        history = lambda: c.get("/api/learning",headers=a).json()["items"]
        rule = history()[0]
        c.post(f"/api/learning/{rule['id']}/approve",headers=a).raise_for_status()
        sample = (Path(__file__).resolve().parents[2]/"frontend/public/repeated-import.csv").read_text()
        for prefix,supplier in [("NEW","Demo Paper Supply"),("OTHER","Another Store")]:
            raw = sample.replace("LG-",prefix+"-").replace("Demo Paper Supply",supplier)
            raw = raw.replace("PMT-",prefix+"-P-").replace("UTR",prefix+"-UTR")
            c.post("/api/documents/upload",headers=a,files={"files":(prefix+".csv",raw,"text/csv")}).raise_for_status()
        c.post("/api/investigations/run",headers=a).raise_for_status()
        cases = {r["invoice_reference"]:r for r in c.get("/api/recovery",headers=a).json()["cases"]}
        assert "NEW-801" not in cases and "OTHER-801" in cases
        assert all(x in cases for x in ("LG-802","NEW-802","OTHER-802"))
        c.patch("/api/recovery/"+str(cases["OTHER-801"]["recovery_case"]["id"]),
                headers=a,json=body).raise_for_status()
        proposal = history()[0]
        c.post(f"/api/learning/{proposal['id']}/reject",headers=a).raise_for_status()
        assert history()[0]["state"] == "rejected"
