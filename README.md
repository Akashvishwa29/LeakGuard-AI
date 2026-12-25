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

Use Python 3.12 and Node.js 22 with npm. Install Tesseract for scanned images and image-only PDFs. On macOS, run `brew install tesseract`.

From the repository root, start the FastAPI backend.

```bash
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

Open [localhost:3000](http://localhost:3000). The default SQLite database and uploaded documents stay in the ignored data directory. The demo workspace is shared locally. Use synthetic data only.

## How investigations work

1. Upload CSV, Excel, PDF or image files. Inspect extracted fields and correct uncertain values.
2. Run an investigation. The backend matches records and calculates differences using Python Decimal. The workspace streams tool events.
3. Inspect evidence and decide whether to approve a dispute. Track partial and full recoveries separately.

## Optional integrations

Local reconciliation works without credentials. To configure integrations, copy `.env.example` to `.env` in the project root and restart the backend. Never commit credentials.

- **Gemini** can prioritize applicable checks, assist with extraction and draft emails. Required checks still run independently. External requests can consume quota and may include business details. Use test data and review provider terms before enabling.
- **Future AGI** tracing and evaluation adapters are included. The default is local mode. Live Future AGI verification is pending and requires platform access and the corresponding SDKs. Local evaluation scores do not establish hosted integration.
- **Sessions** use a random signing secret by default. Restarting the backend invalidates sessions unless you configure your own stable APP_SECRET_KEY.

## Verify

```bash
backend/.venv/bin/python -m pytest backend/tests -q
cd frontend
npm run build
```

Tests use isolated local data and disable external providers. They cover the two demo ledgers, recovery transitions, repeat investigations and email amount validation. The 105 synthetic evaluation cases exercise local checks. They do not measure live model performance.

This is a local hackathon prototype. Review all findings against the original records before acting.
