"""Exercise the real HTTP collector and read the synthetic trace back from TrajectDB."""
from pathlib import Path
import os
from tempfile import TemporaryDirectory

import httpx
from fastapi.testclient import TestClient


def main():
    with TemporaryDirectory() as tmp:
        os.environ.update(DATABASE_URL="sqlite:///" + tmp + "/test.db",
                          UPLOAD_DIR=tmp + "/uploads", SAMPLE_DOCS_DIR=tmp + "/samples",
                          GEMINI_API_KEY="", FUTURE_AGI_ENABLED="false")
        from app.main import app
        from app.core.config import get_settings
        settings = get_settings()
        if not settings.trajectdb_url:
            raise SystemExit("Set TRAJECTDB_URL to your TrajectDB server.")
        sample = Path(__file__).resolve().parents[1] / "frontend/public/repeated-import.csv"
        with TestClient(app) as c:
            h = {"Authorization":"Bearer "+c.post("/api/auth/demo-session").json()["access_token"]}
            c.post("/api/documents/upload", headers=h, files={
                "files":(sample.name,sample.read_bytes(),"text/csv")}).raise_for_status()
            def run():
                return c.post("/api/investigations/run", headers=h).raise_for_status().json()
            original = run()
            cases = c.get("/api/recovery",headers=h).json()["cases"]
            case = next(r for r in cases if r["invoice_reference"] == "LG-801")
            c.patch("/api/recovery/"+str(case["recovery_case"]["id"]),headers=h,
                    json={"stage":"false_positive","correction_reason":"repeated_import"}).raise_for_status()
            item = c.get("/api/learning",headers=h).json()["items"][0]
            c.post(f"/api/learning/{item['id']}/approve",headers=h).raise_for_status()
            after = run()
            assert original["potential_exposure"] == 57000 and after["potential_exposure"] == 7000
            data = c.get("/api/learning",headers=h).json()
            assert data["delivered"] == 4 and data["pending"] == 0, "Check TrajectDB write access"
        key = settings.trajectdb_api_key
        headers = {"Authorization":"Bearer "+key} if key else {}
        with httpx.Client(trust_env=False, headers=headers) as client:
            for result in (original, after):
                trace = result["trace_id"]
                assert len(trace) == 32 and int(trace,16) >= 0
                rows = client.post(settings.trajectdb_url.rstrip("/") + "/api/v1/query",
                    json={"sql":f"SELECT name FROM spans WHERE trace_id = '{trace}'"}).raise_for_status().json()["rows"]
                names = {r["name"] for r in rows}
                assert "leakguard.investigation" in names and len(rows) >= 15, rows
                if result is original:
                    assert {"learning.pending","learning.active"} <= names
                print(trace, len(rows), "spans read back", result["potential_exposure"])


if __name__ == "__main__":
    main()
