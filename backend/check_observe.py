"""Run one synthetic investigation without accessing the user's ledger or Gemini."""
import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="send one batch to Future AGI")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="leakguard-check-") as tmp:
        root = Path(tmp)
        os.environ.update(DATABASE_URL=f"sqlite:///{root / 'test.db'}",
                          UPLOAD_DIR=str(root / "uploads"), SAMPLE_DOCS_DIR=str(root / "samples"),
                          GEMINI_API_KEY="")
        if not args.live:
            os.environ["FUTURE_AGI_ENABLED"] = "false"
        from fastapi.testclient import TestClient
        from app.main import app
        from app.observability.adapter import get_observer

        config = get_observer().health_status()
        if args.live and not (config["credentials_present"] and config["future_agi_enabled"]):
            raise SystemExit("Set both Future AGI keys and FUTURE_AGI_ENABLED=true in the root .env")
        with TestClient(app) as c:
            token = c.post("/api/auth/demo-session").raise_for_status().json()["access_token"]
            auth = {"Authorization": "Bearer " + token}
            run = c.post("/api/demo/load", headers=auth).raise_for_status().json()
            result = c.get("/api/observability/status", headers=auth).raise_for_status().json()
            if run["potential_exposure"] != 31100 or len(result["recent_traces"]) != 14:
                raise SystemExit("Unexpected demo result")
            print("Synthetic investigation OK. 14 tool events. Gemini disabled.")
            if args.live:
                state = result["observer"]
                print(state["future_agi_status"])
                if not state["verified_connection"]:
                    raise SystemExit(1)
                print("Find this trace in Observe:", state["project"], state["last_trace_id"])
            else:
                print("Offline check only. Nothing exported.")


if __name__ == "__main__":
    main()
