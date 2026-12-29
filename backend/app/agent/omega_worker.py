"""Run one local Omega workflow with a private pipe and a per-job journal."""
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess

RUNNER = Path(__file__).resolve().parents[3] / "omega" / "run.mjs"


def supervise(work, job, perform, notify, interrupt_at=None):
    journal = work / "journal"
    journal.mkdir(mode=0o700, exist_ok=True)
    env = {"PATH": os.environ["PATH"], "OMEGA_TOOL_JOURNAL_DIR": str(journal)}
    interrupted = False
    for attempt in range(3):
        with subprocess.Popen(
            ["node", str(RUNNER), job], cwd=work, env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        ) as worker, selectors.DefaultSelector() as ready:
            ready.register(worker.stdout, selectors.EVENT_READ)
            try:
                notify("resuming" if attempt else "started")
                while True:
                    if not ready.select(timeout=45):
                        raise TimeoutError("Omega worker timed out")
                    line = worker.stdout.readline()
                    if not line:
                        break
                    if not line.startswith("LG:"):
                        continue
                    request = json.loads(line[3:])
                    name = request["name"]
                    if request["job"] != job or name not in ("ingest", "investigate", "report"):
                        raise ValueError("Unexpected tool request")
                    reply = perform(name)
                    if name == interrupt_at and not interrupted:
                        if not (work / "checkpoint.json").exists():
                            raise RuntimeError("No checkpoint")
                        worker.kill()
                        interrupted = True
                        break
                    try:
                        worker.stdin.write(json.dumps(reply) + "\n")
                        worker.stdin.flush()
                    except BrokenPipeError:
                        break
                rc = worker.wait(timeout=5)
            except BaseException:
                worker.kill()
                raise
        if rc == 0:
            if interrupt_at and not interrupted:
                raise RuntimeError("Interruption did not run")
            return
        if rc not in (-signal.SIGKILL, -signal.SIGTERM, -signal.SIGINT):
            raise RuntimeError(f"Omega worker exited {rc}")
        notify("interrupted")
    raise RuntimeError("Restart budget exhausted")


def installed():
    return (RUNNER.parent / "node_modules/@future-agi/omega-core/package.json").is_file()


def run_web(ctx, execute, notify, simulate=False):
    """Only the Python supervisor owns the DB. Node receives opaque IDs and counts."""
    from uuid import uuid4
    from sqlalchemy.orm import Session
    from app.core.config import get_settings
    from app.db.session import engine, SessionLocal
    from app.db.models import AuditLog, LedgerEntry

    job = uuid4().hex
    bid = ctx["business_id"]
    work = get_settings().upload_path.parent / "omega-web" / job
    work.mkdir(parents=True, mode=0o700)
    result = None
    count = None

    def receipt(db):
        return db.query(AuditLog).filter_by(
            business_id=bid, entity_id=job, action="omega_investigation"
        ).one_or_none()

    def perform(name):
        nonlocal result, count
        if name == "ingest":
            if count is None:
                with SessionLocal() as db:
                    count = db.query(LedgerEntry).filter_by(business_id=bid).count()
            return {"records": count}
        if name == "investigate":
            # Inner commits flush to this transaction. The receipt and findings
            # become visible together, even if the worker dies before its reply.
            with engine.begin() as conn, Session(
                bind=conn, autoflush=False, join_transaction_mode="rollback_only"
            ) as db:
                row = receipt(db)
                if row is None:
                    summary = execute(db)
                    db.add(AuditLog(business_id=bid, user_email=ctx["email"],
                        entity_type="omega_job", entity_id=job,
                        action="omega_investigation", details_json=summary))
                    db.commit()
                else:
                    summary = row.details_json
            return {"count": summary["findings_count"]}
        with SessionLocal() as db:
            result = receipt(db).details_json
        return {"id": result["investigation_id"]}

    supervise(work, job, perform, notify, "investigate" if simulate else None)
    if result is None:
        raise RuntimeError("Missing report")
    return dict(result, omega_job=job)
