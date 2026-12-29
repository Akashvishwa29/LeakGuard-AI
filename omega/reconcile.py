"""Local Omega entry point. Run from the repo root on macOS or Linux."""
import argparse, fcntl, hashlib, json, os, secrets, sqlite3, sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))
parser = argparse.ArgumentParser()
parser.add_argument("files", nargs="*", type=Path)
parser.add_argument("--crash-test", action="store_true")
args = parser.parse_args()
os.umask(0o077)
if not args.files and not args.crash_test:
    parser.error("Supply one or more ledger files")
if args.crash_test and args.files:
    parser.error("Crash test uses synthetic data only")
items = []
for path in args.files:
    if not path.is_file() or path.stat().st_size > 15*1024**2:
        parser.error("Invalid input or file over 15 MB")
    items.append((path.name, path.read_bytes()))
manifest = [(name, hashlib.sha256(raw).hexdigest()) for name,raw in items]
job = hashlib.sha256(json.dumps(["v1",manifest]).encode()).hexdigest()
if args.crash_test:
    job = "test-" + secrets.token_hex(8)
work = root / "data" / "omega" / job
work.mkdir(parents=True, exist_ok=True)
lock = (work / "lock").open("a")
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
result = work / "report.json"
if (work / "complete").exists() and result.exists():
    print("Already complete",result)
    sys.exit(0)

db = work / "job.db"
snapshot = work / "ingested.db"
audit = work / "audit.json"
os.environ.update(DATABASE_URL=f"sqlite:///{db}", UPLOAD_DIR=str(work/"uploads"),
    SAMPLE_DOCS_DIR=str(work/"samples"), GEMINI_API_KEY="", FUTURE_AGI_ENABLED="false",
    FI_API_KEY="", FI_SECRET_KEY="", APP_SECRET_KEY=secrets.token_hex(48))
from fastapi.testclient import TestClient
from app.main import app
from app.db.session import engine, init_db

def save(path, data):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w") as f:
        json.dump(data,f,ensure_ascii=False,indent=2)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)

def backup(src, dst):
    engine.dispose()
    with sqlite3.connect(src) as a, sqlite3.connect(dst) as b:
        a.backup(b)
    a.close()
    b.close()

def checked(response):
    response.raise_for_status()
    return response.json()

password = work / "local-password"
if not password.exists():
    password.write_text(secrets.token_urlsafe(32))
account = dict(email="review@example.org", password=password.read_text())
client = TestClient(app)
def authenticate(create=False):
    if create:
        res = client.post("/api/auth/register",json=dict(account,full_name="Local Reviewer",
            business_name="Local ledger"))
    else:
        res = client.post("/api/auth/login",json=account)
    client.headers["Authorization"] = "Bearer " + checked(res)["access_token"]

def perform(name):
    if name == "ingest":
        if not snapshot.exists():
            engine.dispose()
            for ext in ("","-shm","-wal","-journal"):
                Path(str(db)+ext).unlink(missing_ok=True)
            init_db()
            authenticate(True)
            if args.crash_test and not items:
                from app.demo.sample_business import generate_sample_files
                master = Path(generate_sample_files()[0]["path"])
                items.append((master.name,master.read_bytes()))
            for filename,raw in items:
                response = client.post("/api/documents/upload",files={"files":(filename,raw)})
                row = checked(response)["uploaded"][0]
                if row["status"] != "duplicate_skipped" and not row.get("records_extracted"):
                    raise ValueError(f"Review required for {filename}")
            tmp = work / "ingest.pending"
            backup(db,tmp)
            tmp.replace(snapshot)
        return {"ready":True}
    if name == "investigate":
        if not snapshot.exists():
            raise RuntimeError("Missing input snapshot")
        if not audit.exists():
            backup(snapshot,db)
            authenticate()
            summary = checked(client.post("/api/investigations/run"))
            if summary["status"] not in ("awaiting_approval","completed"):
                raise RuntimeError(summary["status"])
            save(audit,summary)
        return {"count":json.loads(audit.read_text())["findings_count"]}
    if name != "report":
        raise ValueError(name)
    authenticate()
    cases = checked(client.get("/api/recovery"))["cases"]
    summary = json.loads(audit.read_text())
    if len({c["id"] for c in cases}) != len(cases) or len(cases) != summary["findings_count"]:
        raise RuntimeError("Finding count mismatch")
    save(result,dict(summary=summary,cases=cases))
    return {"file":"report.json","count":len(cases)}

from app.agent.omega_worker import supervise

calls = []
def dispatch(name):
    calls.append(name)
    return perform(name)

supervise(work, job, dispatch, print, "investigate" if args.crash_test else None)
summary = json.loads(result.read_text())["summary"]
if args.crash_test:
    assert calls == ["ingest","investigate","investigate","report"], calls
    assert summary["findings_count"] == 4 and summary["potential_exposure"] == 31100, summary
    print("PASS: SIGKILL, resumed, one ingestion, four findings, INR 31100")
save(work/"complete",True)
print("Review locally:", result)
