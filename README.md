# LeakGuard AI

**Financial reconciliation for small businesses** · Future AGI Hacks · Real business problems

LeakGuard compares invoices with purchase orders, delivery receipts, contracts and payments. It shows the records behind each discrepancy and prepares supplier correspondence for owner review. The app does not send emails or move money.

## Try the demo

Open **Launch Live BharatMart Demo**, then visit **Evidence Comparison**. Invoice INV-2026-101 was paid twice. Compare the two payment references with the original invoice, then inspect the draft in **Recovery Centre**.

| Sample finding | Exposure |
| --- | ---: |
| Duplicate payment | ₹12,500 |
| Short delivery | ₹8,400 |
| Pending refund | ₹6,000 |
| Supplier overcharge | ₹4,200 |
| **Total potential exposure** | **₹31,100** |

These are synthetic transactions. Potential exposure is separate from confirmed recovery.

## Run locally

Use Python 3.12 and Node.js 22.18+ or 24 with npm on macOS or Linux. Install Tesseract for scanned images and image-only PDFs. On macOS, run `brew install tesseract`.

From the repository root, start the FastAPI backend.

```bash
npm ci --prefix omega --ignore-scripts --no-audit
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
backend/.venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

In another terminal, start the Next.js frontend.

```bash
cd frontend
npm ci
npm run dev
```

Open [localhost:3000](http://localhost:3000). The default SQLite database and uploaded documents stay in the ignored data directory. Each new demo session starts in a separate workspace. Only demo workspaces can reload sample records. Use synthetic data only.

## Test Omega recovery in the browser

Launch the BharatMart demo, then select **Run Investigation** on the dashboard.
Select **Simulate Interruption** to start a separate demo run. FastAPI kills
its own Node worker after the investigation commits and before Omega receives
the reply. Look for **started → interrupted → resuming → completed** and check
that the four cases still total ₹31,100. The same test is available in Workspace.

Omega coordinates ledger intake, the existing 14-tool investigation and result
delivery. Each web job has its own checkpoint and file journal under
`data/omega-web` by default. An audit receipt saved in the same transaction
as the findings prevents repeated analysis on a replayed tool call.
The supervisor retries a killed worker twice while FastAPI remains running.
Restarting FastAPI itself or closing the browser does not reattach the stream.
Run a persistent backend with Node installed. Without the Omega package,
normal investigations use the original Python path and simulation returns 503.
The initial demo seed uses the original Python path.

## How investigations work

1. Upload CSV, Excel, PDF or image files. Inspect extracted fields and correct uncertain values.
2. Run an investigation. The backend matches records and calculates differences using Python Decimal. The workspace streams tool events.
3. Inspect evidence and decide whether to approve a dispute. Track partial and full recoveries separately.

## Integrations

Local reconciliation works without credentials. To configure integrations, copy `.env.example` to `.env` in the project root and restart the backend. Never commit credentials.

- **Gemini** can prioritize applicable checks, assist with extraction and draft emails. Required checks still run independently. External requests can consume quota and may include business details. Use test data and review provider terms before enabling.
- **Future AGI Observe** uses [OTLP/HTTP](https://docs.futureagi.com/docs/integrations/opentelemetry/) via httpx. No additional tracing SDK is needed. The 105-case benchmark runs locally.

### Verify Future AGI

1. Get both credentials from [Keys](https://app.futureagi.com/dashboard/keys) in the hackathon workspace. Set `FI_API_KEY`, `FI_SECRET_KEY` and `FUTURE_AGI_ENABLED=true` in your ignored root `.env`. Check your free allowance before enabling exports.
2. Restart FastAPI. Run one demo investigation, open Agent Reliability and find the trace ID under Future AGI Observe. Look up the ID under project `leakguard-ai` in Observe. An accepted response indicates collector receipt only.
3. Each completed investigation exports one batch of tool names, timings, random IDs and statuses. No invoice text, amounts or model messages are exported to Future AGI. Set `FUTURE_AGI_ENABLED=false` and restart to stop exports. Failures retain local events.

For networks requiring a trusted HTTP proxy, set the optional server variable `FI_HTTPS_PROXY` to that proxy URL. Direct connections are the default.

For an isolated synthetic run without Gemini, run `backend/.venv/bin/python backend/check_observe.py --live` from the project root. This sends one trace when enabled. Without the flag the check stays offline. Never add a key to a command line or the example file.

Keep the frontend and backend on loopback. Demo sessions and registration are local convenience features. Do not expose this prototype publicly or use real business documents.

- **Sessions** use a random signing secret by default. Restarting the backend invalidates sessions unless you configure your own stable APP_SECRET_KEY.

## Verify

```bash
backend/.venv/bin/python -m pytest backend/tests -q
cd frontend
npm run build
```

Tests use isolated local data and disable external providers. They cover the two demo ledgers, recovery transitions, repeat investigations and email amount validation. The 105 synthetic evaluation cases exercise local checks. They do not measure live model performance.

This is a local hackathon prototype. Review all findings against the original records before acting.

## Omega crash recovery (local CLI)

Use macOS or Linux, Python 3.12, Node 22.18+ and the backend environment above.
From the repo root run:

    npm ci --prefix omega --ignore-scripts --no-audit
    backend/.venv/bin/python omega/reconcile.py --crash-test
    backend/.venv/bin/python omega/reconcile.py path/to/ledger.csv

Pass related files together. Omega runs import, investigation and reporting
through the FastAPI handlers in an isolated local workspace. The supervisor
restarts a killed Node worker up to twice. If the supervisor exits too, repeat
the same command with unchanged inputs in the original order. Completed runs
reuse their report. The crash test always creates a fresh synthetic job.

Recovery is stage-level. Interrupted analysis can restart from the imported
SQLite snapshot. A committed audit is reused before the report is generated.
No emails or payments are sent. Gemini and cloud tracing are disabled in this
CLI. The browser workflow is separate. Only use synthetic data. Checkpoints,
local credentials, documents and reports remain under ignored data/omega/.
Do not publish that directory. Follow the main README for Future AGI Observe.

## Financial Learning Engine

Choose **Try the learning demo in a fresh workspace** on the landing page.
This opens a new demo session, uploads the synthetic CSV and runs the real
investigation. It replaces the current browser session. Use synthetic data only.

1. Inspect the two payment receipts for LG-801. Mark it **False Positive**,
   choose **Same transfer imported twice** and record the correction.
2. Compare the original ₹50,000 flag with the proposed ₹0 flag. Review the
   105-case baseline benchmark and nine specific payment checks. A correction
   closes that case immediately. It cannot change future investigations on its own.
3. Choose **Approve rule** and **Re-run investigation**. LG-801 is counted once.
   LG-802 still shows a ₹7,000 excess because its two transfers have different
   references. Revoke the rule and run again to restore the original detector.

The first rule is deterministic and limited to a business and exact supplier.
It checks two settled full payments against the invoice, matching receipt ID,
bank reference, date, invoice and status. Missing evidence, different transfers,
partial amounts and revised transactions do not qualify. It never changes the
ledger or sends payment instructions. Identical identifiers can still reflect
bad upstream data. Owners should verify bank records before approval.
The history counts similar corrections by supplier, category and reason in
the workspace database. Other reasons, including ordinary split payments,
are recorded without enabling new rules. No LLM is trained or called by this feature.

### Local TrajectDB

Use the [TrajectDB v1.14.2 release](https://github.com/future-agi/trajectdb/releases/tag/v1.14.2)
for your platform. Verify the published SHA-256 checksum, then extract the
executable into `data/bin/trajectdb`. After installing Python, frontend and Omega
dependencies as described above, the macOS shortcut `./Start-Learning.command`
starts an isolated synthetic workspace at http://127.0.0.1:3001 with Gemini
and cloud Observe disabled. Keep Terminal open. Ctrl+C stops the processes
started by the shortcut. The database remains under the ignored data directory.

Alternatively, run the server yourself in a separate terminal.

```bash
data/bin/trajectdb serve --data data/traject --bind 127.0.0.1:18777 --health-bind 127.0.0.1:18778 --workers 2
```

Set `TRAJECTDB_URL=http://127.0.0.1:18777` on the backend. Use a private
authenticated HTTPS endpoint and server-side `TRAJECTDB_API_KEY` for remote
use. Only use the unauthenticated loopback example on a trusted personal machine.
To test storage and SQL readback on a fresh synthetic ledger, run:

```bash
TRAJECTDB_URL=http://127.0.0.1:18777 backend/.venv/bin/python backend/check_learning.py
```

The test reads 17 spans from the first trace (root, 14 tools, proposal and
approval) and 15 from the second. Redacted OTLP batches contain timings,
categories and states. Owner notes, counterparties, bank references and
amounts stay in the app database. Unconfirmed deliveries remain queued for
retry in Recovery Centre. Delivery is at least once. If no URL is configured,
the dashboard reports offline and retains the local queue.

## Production demo deployment

The public demo uses a separate serverless build with temporary storage and external AI credentials disabled. Deploy it manually. Automatic Vercel builds from main are disabled because the development frontend expects a local API.
