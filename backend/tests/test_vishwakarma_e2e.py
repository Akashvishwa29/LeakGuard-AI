"""Comprehensive Phase 4/8/9/10 verification suite using Vishwakarma Enterprises."""
from __future__ import annotations

import sys
import uuid
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.demo.vishwakarma import generate_vishwakarma_files
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_vishwakarma_full_pipeline_isolation_state_machine_and_eval(client):
    # 1. Create completely isolated business workspace (Vishwakarma Enterprises)
    email = f"ve_{uuid.uuid4().hex[:6]}@vishwakarma-test.in"
    reg = client.post("/api/auth/register", json={
        "full_name": "Rohan Vishwakarma",
        "email": email,
        "password": "secure-ve-password",
        "business_name": "Vishwakarma Enterprises",
        "city": "Pune",
    })
    assert reg.status_code == 200
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # Confirm empty workspace does NOT contain BharatMart's ₹31,100
    empty_sum = client.get("/api/dashboard/summary", headers=headers).json()
    assert empty_sum["metrics"]["potential_exposure"] == 0.0
    assert empty_sum["counts"]["findings"] == 0

    # 2. Generate real downloadable files (CSV, XLSX, PDF, PNG) and upload CSV through real upload API
    files = generate_vishwakarma_files()
    csv_file = next(f for f in files if f["filename"] == "vishwakarma_master_ledger.csv")
    img_file = next(f for f in files if f["filename"] == "INV-VE-208_malicious_scan.png")

    with open(csv_file["path"], "rb") as fp:
        up = client.post(
            "/api/documents/upload",
            files={"files": (csv_file["filename"], fp, "text/csv")},
            headers=headers,
        )
    assert up.status_code == 200
    up_item = up.json()["uploaded"][0]
    assert up_item["status"] == "processed"
    assert up_item["injection_detected"] is True  # TEST 8 caught!
    assert up_item["records_extracted"] >= 50

    # Upload PNG image to verify graceful OCR fallback (no crash)
    with open(img_file["path"], "rb") as fp:
        up_img = client.post(
            "/api/documents/upload",
            files={"files": (img_file["filename"], fp, "image/png")},
            headers=headers,
        )
    assert up_img.status_code == 200
    assert up_img.json()["uploaded"][0]["status"] == "processed"

    # 3. Run autonomous investigation dynamically
    inv = client.post("/api/investigations/run", headers=headers)
    assert inv.status_code == 200
    inv_data = inv.json()

    # Exact ₹40,500.00 exposure from Tests 1–4!
    assert Decimal(str(inv_data["potential_exposure"])) == Decimal("40500.00")
    assert Decimal(str(inv_data["verified_exposure"])) == Decimal("40500.00")

    fr = client.get("/api/findings", headers=headers).json()["findings"]
    by_cat = {f["category"]: Decimal(str(f["difference_value"])) for f in fr}
    assert by_cat["duplicate_payment"] == Decimal("18500.00")   # TEST 1
    assert by_cat["missing_delivery"] == Decimal("10000.00")    # TEST 2
    assert by_cat["overcharging"] == Decimal("6000.00")         # TEST 3
    assert by_cat["pending_refund"] == Decimal("6000.00")       # TEST 4

    # TEST 7: Orphan invoice marked Insufficient evidence & NOT counted as verified loss
    insuff = [f for f in fr if f["verification_status"] == "Insufficient evidence"]
    assert len(insuff) == 1
    assert insuff[0]["invoice_reference"] == "INV-VE-207-ORPHAN"

    # 4. Strict Recovery State Machine enforcement
    miss_case = next(f for f in fr if f["category"] == "missing_delivery")["recovery_case"]
    cid = miss_case["id"]

    # Attempting to recover BEFORE owner approval MUST fail (HTTP 400)!
    bad = client.patch(
        f"/api/recovery/{cid}",
        json={"stage": "fully_recovered", "confirmed_recovered_amount": 10000},
        headers=headers,
    )
    assert bad.status_code == 400

    # Valid path: draft_created -> owner_approved -> partially_recovered (₹4,000 of ₹10,000) -> fully_recovered
    ok1 = client.patch(f"/api/recovery/{cid}", json={"stage": "owner_approved"}, headers=headers)
    assert ok1.status_code == 200
    assert ok1.json()["stage"] == "owner_approved"

    ok2 = client.patch(
        f"/api/recovery/{cid}",
        json={"stage": "partially_recovered", "confirmed_recovered_amount": 4000},
        headers=headers,
    )
    assert ok2.status_code == 200
    assert Decimal(str(ok2.json()["remaining_amount"])) == Decimal("6000.00")
    assert Decimal(str(ok2.json()["metrics"]["confirmed_recovery"])) == Decimal("4000.00")

    ok3 = client.patch(
        f"/api/recovery/{cid}",
        json={"stage": "fully_recovered", "confirmed_recovered_amount": 10000},
        headers=headers,
    )
    assert ok3.status_code == 200
    assert ok3.json()["remaining_amount"] == 0.0

    # 5. Unseen AI Assistant questions + unrelated refusal
    q_excl = client.post("/api/assistant/ask", json={"message": "Exclude pending refunds and calculate my exposure."}, headers=headers).json()
    assert "34,500.00" in q_excl["answer"]  # 40,500 - 6,000 = 34,500

    q_thresh = client.post("/api/assistant/ask", json={"message": "Show discrepancies above ₹7,000."}, headers=headers).json()
    assert "18,500.00" in q_thresh["answer"] and "10,000.00" in q_thresh["answer"]

    q_hi = client.post("/api/assistant/ask", json={"message": "Kis supplier se sabse jyada paisa recover karna hai?"}, headers=headers).json()
    assert "Surya Steel Works" in q_hi["answer"]

    q_unrel = client.post("/api/assistant/ask", json={"message": "What is the weather in Mumbai today?"}, headers=headers).json()
    assert q_unrel.get("refused") is True

    # 6. Run 105-case real Evaluation Suite (honest metrics, non-zero latency)
    ev = client.post("/api/evaluation/run", headers=headers).json()
    assert ev["dataset_size"] == 105
    assert ev["avg_latency_ms"] > 0
    metrics = ev["details"]["metrics"]
    assert metrics["held_out_size"] > 20
    assert metrics["dataset_version"] == "v2.0-105-real"
    # We run the real 105-case suite and assert honest measured metrics
    assert ev["financial_calc_accuracy"] == 1.0
    assert ev["precision"] == 1.0
    assert ev["recall"] == 1.0
