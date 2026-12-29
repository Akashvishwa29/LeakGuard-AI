"""Complete FastAPI router for LeakGuard AI (Phase 2–11 upgraded)."""
from __future__ import annotations

import csv
import io
import json
import queue
import threading
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agent import omega_worker
from app.services import learning
from app.observability import traject
from app.db.models import Correction, TraceDelivery
from app.agent.orchestrator import InvestigationOrchestrator
from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    enforce_rate_limit,
    format_inr,
    get_current_user_context,
    hash_password,
    sha256_bytes,
    to_decimal,
    validate_file_content,
    validate_upload,
    verify_password,
)
from app.db.models import (
    AuditLog,
    Business,
    ChatMessage,
    Document,
    EvaluationRun,
    ExtractedRecord,
    Finding,
    Investigation,
    InvestigationEvent,
    LedgerEntry,
    RecoveryCase,
    Supplier,
    User,
)
from app.db.session import SessionLocal, get_db
from app.demo.sample_business import generate_sample_files
from app.demo.vishwakarma import generate_vishwakarma_files
from app.evaluation.runner import run_evaluation_suite
from app.observability.adapter import get_observer
from app.services.assistant import answer_business_question
from app.services.document_processor import process_uploaded_document
from app.services.email_generator import generate_dispute_email, render_email_pdf
from app.services.gemini_client import GeminiFreeClient
from app.services.recovery_state import allowed_next_stages, can_transition, STAGE_LABELS

router = APIRouter(prefix="/api", tags=["leakguard"])


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------
class RegisterReq(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=200)
    password: str = Field(..., min_length=6, max_length=128)
    business_name: str = Field(..., min_length=2, max_length=180)
    gstin: Optional[str] = None
    industry: str = "Retail & Distribution"
    city: str = "Bengaluru"


class LoginReq(BaseModel):
    email: str
    password: str


class CorrectRecordReq(BaseModel):
    supplier_name: Optional[str] = None
    invoice_number: Optional[str] = None
    sku: Optional[str] = None
    billed_qty: Optional[float] = None
    delivered_qty: Optional[float] = None
    agreed_price: Optional[float] = None
    actual_billed_price: Optional[float] = None
    total_amount: Optional[float] = None
    payment_reference: Optional[str] = None
    payment_status: Optional[str] = None
    refund_amount: Optional[float] = None
    notes: Optional[str] = None


class RecoveryUpdateReq(BaseModel):
    stage: Optional[str] = None
    dispute_subject: Optional[str] = None
    dispute_body: Optional[str] = None
    supplier_response: Optional[str] = None
    confirmed_recovered_amount: Optional[float] = None
    prevented_loss_amount: Optional[float] = None
    evidence_note: Optional[str] = Field(None, max_length=500)
    correction_reason: str = "other"


class ChatReq(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    session_id: str = "default"


class BusinessUpdateReq(BaseModel):
    name: str = Field(..., min_length=2, max_length=180)
    gstin: Optional[str] = None
    industry: str = "Retail & Distribution"
    city: str = "Bengaluru"


def _log_audit(db: Session, ctx: dict[str, Any], action: str, entity_type: str, entity_id: str = "", details: Optional[dict] = None) -> None:
    db.add(AuditLog(
        business_id=ctx["business_id"],
        user_email=ctx["email"],
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        details_json=details or {},
    ))


def _persist_ledger_from_records(
    db: Session, business_id: int, doc: Document, records: list[dict[str, Any]]
) -> int:
    count = 0
    for rec in records:
        qty = rec.get("billed_qty") or rec.get("delivered_qty") or rec.get("ordered_qty") or Decimal("0.00")
        price = rec.get("actual_billed_price") or rec.get("agreed_price") or Decimal("0.00")
        amt = rec.get("total_amount")
        if amt is None:
            amt = rec.get("refund_amount") if rec.get("refund_amount") is not None else (to_decimal(qty) * to_decimal(price))
        entry = LedgerEntry(
            business_id=business_id,
            document_id=doc.id,
            entry_type=str(rec.get("record_type") or "invoice").lower(),
            reference_id=str(rec.get("reference_id") or rec.get("invoice_number") or f"DOC{doc.id}-R{rec.get('row_number', 1)}"),
            related_invoice_no=rec.get("invoice_number"),
            related_po_no=rec.get("po_number"),
            supplier_name=str(rec.get("supplier_name") or "Unknown Supplier"),
            entry_date=str(rec.get("invoice_date") or "2026-12-01"),
            sku=rec.get("sku"),
            product_name=rec.get("product_name"),
            quantity=to_decimal(qty),
            unit_price=to_decimal(price),
            discount_amount=to_decimal(rec.get("discount_amount", 0)),
            gst_rate=to_decimal(rec.get("gst_rate", 0)),
            gst_amount=to_decimal(rec.get("gst_amount", 0)),
            amount=to_decimal(amt),
            status=str(rec.get("payment_status") or "recorded"),
            payment_ref=rec.get("payment_reference"),
            source_page=int(rec.get("page_number", 1)),
            source_row=int(rec.get("row_number", 1)),
            source_doc_name=doc.filename,
            is_revised=bool(rec.get("is_revised", False)),
            is_partial=bool(rec.get("is_partial", False)),
            notes=rec.get("notes") or "",
            extra_json=rec.get("extra_json") or {},
        )
        db.add(entry)
        er = ExtractedRecord(
            business_id=business_id,
            document_id=doc.id,
            record_type=entry.entry_type,
            supplier_name=entry.supplier_name,
            supplier_gstin=rec.get("supplier_gstin"),
            invoice_number=rec.get("invoice_number"),
            invoice_date=entry.entry_date,
            po_number=rec.get("po_number"),
            product_name=rec.get("product_name"),
            sku=rec.get("sku"),
            ordered_qty=rec.get("ordered_qty"),
            delivered_qty=rec.get("delivered_qty"),
            billed_qty=rec.get("billed_qty"),
            agreed_price=rec.get("agreed_price"),
            actual_billed_price=rec.get("actual_billed_price"),
            discount_amount=to_decimal(rec.get("discount_amount", 0)),
            gst_rate=to_decimal(rec.get("gst_rate", 0)),
            gst_amount=to_decimal(rec.get("gst_amount", 0)),
            total_amount=to_decimal(amt),
            payment_reference=rec.get("payment_reference"),
            payment_status=entry.status,
            refund_amount=rec.get("refund_amount"),
            page_number=entry.source_page,
            row_number=entry.source_row,
            extraction_confidence=float(rec.get("extraction_confidence", 0.9)),
            notes=entry.notes,
            extra_json=rec.get("extra_json") or {},
        )
        db.add(er)
        count += 1
    return count


def _serialize_finding(f: Finding) -> dict[str, Any]:
    rc = f.recovery_case
    return {
        "id": f.id,
        "finding_code": f.finding_code,
        "category": f.category,
        "supplier": f.supplier,
        "invoice_reference": f.invoice_reference,
        "expected_value": float(f.expected_value),
        "actual_value": float(f.actual_value),
        "difference_value": float(f.difference_value),
        "expected_formatted": format_inr(f.expected_value),
        "actual_formatted": format_inr(f.actual_value),
        "difference_formatted": format_inr(f.difference_value),
        "supporting_document": f.supporting_document,
        "supporting_document_id": f.supporting_document_id,
        "source_reference": f.source_reference,
        "explanation": f.explanation,
        "verification_status": f.verification_status,
        "recommended_action": f.recommended_action,
        "severity": f.severity,
        "evidence_json": f.evidence_json or {},
        "created_at": f.created_at.isoformat() if f.created_at else None,
        "recovery_case": {
            "id": rc.id,
            "stage": rc.stage,
            "stage_label": STAGE_LABELS.get(rc.stage, rc.stage),
            "allowed_next_stages": allowed_next_stages(rc.stage),
            "claimed_amount": float(rc.claimed_amount),
            "confirmed_recovered_amount": float(rc.confirmed_recovered_amount),
            "remaining_amount": float(max(Decimal("0.00"), to_decimal(rc.claimed_amount) - to_decimal(rc.confirmed_recovered_amount))),
            "prevented_loss_amount": float(rc.prevented_loss_amount),
            "dispute_subject": rc.dispute_subject,
            "dispute_body": rc.dispute_body,
            "supplier_response": rc.supplier_response or "",
            "approved_by": rc.approved_by,
            "approved_at": rc.approved_at.isoformat() if rc.approved_at else None,
            "resolved_at": rc.resolved_at.isoformat() if rc.resolved_at else None,
        } if rc else None,
    }


def _exposure_metrics(db: Session, business_id: int) -> dict[str, Any]:
    findings = db.query(Finding).filter(Finding.business_id == business_id).all()
    cases = db.query(RecoveryCase).filter(RecoveryCase.business_id == business_id).all()
    case_by_fid = {c.finding_id: c for c in cases}

    potential = Decimal("0.00")
    verified = Decimal("0.00")
    prevented = Decimal("0.00")
    pending_recovery = Decimal("0.00")
    confirmed_recovery = Decimal("0.00")
    human_review_count = 0

    for f in findings:
        rc = case_by_fid.get(f.id)
        if f.verification_status in ("Requires human review", "Insufficient evidence"):
            human_review_count += 1
        if rc and rc.stage in ("rejected", "false_positive", "cancelled"):
            continue
        if f.verification_status == "Insufficient evidence":
            continue
        diff = to_decimal(f.difference_value)
        potential += diff
        if f.verification_status == "Verified discrepancy":
            verified += diff
        if rc:
            prevented += to_decimal(rc.prevented_loss_amount)
            rec_amt = to_decimal(rc.confirmed_recovered_amount)
            confirmed_recovery += rec_amt
            if rc.stage not in ("fully_recovered", "closed", "recovered"):
                pending_recovery += max(Decimal("0.00"), diff - rec_amt)

    return {
        "potential_exposure": float(potential),
        "verified_exposure": float(verified),
        "prevented_losses": float(prevented),
        "pending_recovery": float(pending_recovery),
        "confirmed_recovery": float(confirmed_recovery),
        "human_review_count": human_review_count,
        "potential_formatted": format_inr(potential),
        "verified_formatted": format_inr(verified),
        "prevented_formatted": format_inr(prevented),
        "pending_formatted": format_inr(pending_recovery),
        "confirmed_formatted": format_inr(confirmed_recovery),
    }


# ---------------------------------------------------------------------------
# Health & AI Connection Status
# ---------------------------------------------------------------------------
@router.get("/health")
def health_check() -> dict[str, Any]:
    settings = get_settings()
    ai = GeminiFreeClient().get_status()
    obs = get_observer().health_status()
    ai = {"connection_status": ai["connection_status"]}
    obs = {k: obs[k] for k in ("future_agi_status", "verified_connection")}
    return {
        "status": "ok",
        "app": settings.app_name,
        "ai_status": ai,
        "observability": obs,
    }


@router.get("/ai/status")
def ai_status(ctx=Depends(get_current_user_context)) -> dict[str, Any]:
    return GeminiFreeClient().get_status()


@router.post("/ai/verify", dependencies=[Depends(enforce_rate_limit)])
def ai_verify(ctx=Depends(get_current_user_context)) -> dict[str, Any]:
    return GeminiFreeClient().verify_connectivity()


# ---------------------------------------------------------------------------
# Authentication & Business Onboarding
# ---------------------------------------------------------------------------
@router.post("/auth/register", dependencies=[Depends(enforce_rate_limit)])
def register(req: RegisterReq, db: Session = Depends(get_db)) -> dict[str, Any]:
    email = req.email.strip().lower()
    if email == "owner@bharatmart-demo.in" or email.endswith("@demo.invalid"):
        raise HTTPException(400, "Reserved demo address")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists")

    biz = Business(
        name=req.business_name.strip(),
        gstin=req.gstin,
        industry=req.industry,
        city=req.city,
    )
    db.add(biz)
    db.flush()

    user = User(
        business_id=biz.id,
        email=email,
        full_name=req.full_name.strip(),
        password_hash=hash_password(req.password),
        role="owner",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    db.refresh(biz)

    token = create_access_token(user.id, biz.id, user.email, user.role)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role},
        "business": {"id": biz.id, "name": biz.name, "gstin": biz.gstin, "industry": biz.industry, "city": biz.city},
    }


@router.post("/auth/login", dependencies=[Depends(enforce_rate_limit)])
def login(req: LoginReq, db: Session = Depends(get_db)) -> dict[str, Any]:
    email = req.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or email == "owner@bharatmart-demo.in" or email.endswith("@demo.invalid") or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    biz = db.query(Business).filter(Business.id == user.business_id).first()
    token = create_access_token(user.id, user.business_id, user.email, user.role)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role},
        "business": {
            "id": biz.id, "name": biz.name, "gstin": biz.gstin, "industry": biz.industry, "city": biz.city
        } if biz else None,
    }


@router.post("/auth/demo-session", dependencies=[Depends(enforce_rate_limit)])
def demo_session(db: Session = Depends(get_db)) -> dict[str, Any]:
    demo_email = f"{uuid.uuid4().hex}@demo.invalid"
    biz = Business(
        name="BharatMart Retail Pvt. Ltd.",
        gstin="29AABCB4321D1Z8",
        industry="Multi-Store Retail & FMCG",
        city="Bengaluru",
        is_demo=True,
    )
    db.add(biz)
    db.flush()
    user = User(
        business_id=biz.id,
        email=demo_email,
        full_name="Aarav Mehta (Owner)",
        password_hash=hash_password(uuid.uuid4().hex),
        role="owner",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    biz = db.query(Business).filter(Business.id == user.business_id).first()
    token = create_access_token(user.id, user.business_id, user.email, user.role)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role},
        "business": {"id": biz.id, "name": biz.name, "gstin": biz.gstin, "industry": biz.industry, "city": biz.city, "is_demo": True},
    }


@router.get("/auth/me")
def get_me(ctx: dict[str, Any] = Depends(get_current_user_context), db: Session = Depends(get_db)) -> dict[str, Any]:
    biz = db.query(Business).filter(Business.id == ctx["business_id"]).first()
    return {
        "user": ctx,
        "business": {"id": biz.id, "name": biz.name, "gstin": biz.gstin, "industry": biz.industry, "city": biz.city, "is_demo": biz.is_demo} if biz else None,
    }


# ---------------------------------------------------------------------------
# Sample Business Loaders (BharatMart & Vishwakarma Test Pack)
# ---------------------------------------------------------------------------
@router.post("/demo/load", dependencies=[Depends(enforce_rate_limit)])
def load_sample_business(ctx: dict[str, Any] = Depends(get_current_user_context), db: Session = Depends(get_db)) -> dict[str, Any]:
    bid = ctx["business_id"]
    biz = db.query(Business).filter(Business.id == bid).first()

    if not biz or not biz.is_demo:
        raise HTTPException(403, "Load sample data in a demo workspace only")
    db.query(Correction).filter_by(business_id=bid).delete()
    db.query(Finding).filter(Finding.business_id == bid).delete()
    db.query(RecoveryCase).filter(RecoveryCase.business_id == bid).delete()
    db.query(Investigation).filter(Investigation.business_id == bid).delete()
    db.query(LedgerEntry).filter(LedgerEntry.business_id == bid).delete()
    db.query(ExtractedRecord).filter(ExtractedRecord.business_id == bid).delete()
    db.query(Document).filter(Document.business_id == bid).delete()
    db.query(Supplier).filter(Supplier.business_id == bid).delete()
    db.commit()

    generated = generate_sample_files()
    master = next(g for g in generated if g["filename"] == "bharatmart_master_ledger.csv")
    master_bytes = Path(master["path"]).read_bytes()
    parsed = process_uploaded_document(Path(master["path"]), master["filename"], master_bytes)

    doc = Document(
        business_id=bid,
        filename=master["filename"],
        storage_path=master["path"],
        sha256_hash=sha256_bytes(master_bytes),
        mime_type="text/csv",
        file_size_bytes=len(master_bytes),
        doc_type="master_ledger",
        classification_confidence=0.99,
        status="processed",
        page_count=1,
        row_count=parsed["row_count"],
        raw_text_preview=parsed["raw_text_preview"],
        injection_detected=parsed["injection_detected"],
        injection_flags=parsed["injection_flags"],
        meta_json={"source": "demo_generator", "records_count": len(parsed["records"])},
    )
    db.add(doc)
    db.flush()
    _persist_ledger_from_records(db, bid, doc, parsed["records"])
    _log_audit(db, ctx, "load_sample_business", "document", str(doc.id), {"rows": parsed["row_count"]})
    db.commit()

    orchestrator = InvestigationOrchestrator(db, bid, biz.name if biz else "BharatMart Retail Pvt. Ltd.")
    inv = orchestrator.run(trigger_source="load_sample_business")

    return {
        "message": "BharatMart Retail Pvt. Ltd. loaded and investigated dynamically.",
        "rows_ingested": parsed["row_count"],
        "sample_files": [{"filename": g["filename"], "doc_type": g["doc_type"]} for g in generated],
        "investigation_id": inv.id,
        "findings_count": inv.findings_count,
        "potential_exposure": float(inv.potential_exposure),
        "verified_exposure": float(inv.verified_exposure),
        "potential_formatted": format_inr(inv.potential_exposure),
    }


@router.get("/demo/files")
def list_sample_files() -> dict[str, Any]:
    settings = get_settings()
    files = [f for f in settings.sample_docs_path.glob("*") if f.is_file()]
    if not files:
        generate_sample_files()
        files = [f for f in settings.sample_docs_path.glob("*") if f.is_file()]
    return {
        "files": [
            {"filename": f.name, "size_bytes": f.stat().st_size, "download_url": f"/api/demo/files/{f.name}"}
            for f in sorted(files)
        ]
    }


@router.get("/demo/files/{filename}")
def download_sample_file(filename: str) -> FileResponse:
    safe_name = Path(filename).name
    path = get_settings().sample_docs_path / safe_name
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="Sample file not found")
    return FileResponse(path=str(path), filename=safe_name)


@router.get("/demo/vishwakarma/files")
def list_vishwakarma_files() -> dict[str, Any]:
    vdir = get_settings().sample_docs_path / "vishwakarma"
    if not vdir.exists() or not any(vdir.iterdir()):
        generate_vishwakarma_files()
    return {
        "company": "Vishwakarma Enterprises",
        "files": [
            {"filename": f.name, "size_bytes": f.stat().st_size, "download_url": f"/api/demo/vishwakarma/files/{f.name}"}
            for f in sorted(vdir.iterdir()) if f.is_file()
        ],
    }


@router.get("/demo/vishwakarma/files/{filename}")
def download_vishwakarma_file(filename: str) -> FileResponse:
    safe_name = Path(filename).name
    path = get_settings().sample_docs_path / "vishwakarma" / safe_name
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="Vishwakarma sample file not found")
    return FileResponse(path=str(path), filename=safe_name)


# ---------------------------------------------------------------------------
# Dashboard Summary
# ---------------------------------------------------------------------------
@router.get("/dashboard/summary")
def dashboard_summary(
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bid = ctx["business_id"]
    metrics = _exposure_metrics(db, bid)
    findings = db.query(Finding).filter(Finding.business_id == bid).order_by(Finding.difference_value.desc()).all()
    countable = [f for f in findings if f.verification_status != "Insufficient evidence"]
    docs_count = db.query(Document).filter(Document.business_id == bid).count()
    tx_count = db.query(LedgerEntry).filter(LedgerEntry.business_id == bid).count()
    supplier_count = db.query(Supplier).filter(Supplier.business_id == bid).count()
    inv_count = db.query(Investigation).filter(Investigation.business_id == bid).count()
    latest_inv = db.query(Investigation).filter(Investigation.business_id == bid).order_by(Investigation.id.desc()).first()
    latest_eval = db.query(EvaluationRun).filter(EvaluationRun.business_id == ctx["business_id"]).order_by(EvaluationRun.id.desc()).first()

    cat_map: dict[str, Decimal] = {}
    sup_map: dict[str, Decimal] = {}
    status_counts: dict[str, int] = {}
    for f in findings:
        status_counts[f.verification_status] = status_counts.get(f.verification_status, 0) + 1
    for f in countable:
        cat_map[f.category] = cat_map.get(f.category, Decimal("0.00")) + to_decimal(f.difference_value)
        sup_map[f.supplier] = sup_map.get(f.supplier, Decimal("0.00")) + to_decimal(f.difference_value)

    return {
        "metrics": metrics,
        "counts": {
            "documents": docs_count,
            "transactions": tx_count,
            "suppliers": supplier_count,
            "investigations": inv_count,
            "findings": len(countable),
            "total_findings_all": len(findings),
            "verified_findings": status_counts.get("Verified discrepancy", 0),
            "human_review_count": metrics["human_review_count"],
        },
        "category_breakdown": [
            {"category": k.replace("_", " ").title(), "key": k, "amount": float(v)}
            for k, v in sorted(cat_map.items(), key=lambda x: x[1], reverse=True)
        ],
        "supplier_exposure": [
            {"supplier": k, "amount": float(v)}
            for k, v in sorted(sup_map.items(), key=lambda x: x[1], reverse=True)
        ],
        "status_distribution": [{"status": k, "count": v} for k, v in status_counts.items()],
        "recent_findings": [_serialize_finding(f) for f in findings[:8]],
        "latest_investigation": {
            "id": latest_inv.id,
            "status": latest_inv.status,
            "duration_ms": latest_inv.duration_ms,
            "tools_executed_count": latest_inv.tools_executed_count,
            "missing_documents": (latest_inv.checkpoint_json or {}).get("missing_documents", []),
            "observer_backend": latest_inv.observer_backend,
            "completed_at": latest_inv.completed_at.isoformat() if latest_inv.completed_at else None,
        } if latest_inv else None,
        "latest_eval": {
            "precision": latest_eval.precision,
            "recall": latest_eval.recall,
            "f1_score": latest_eval.f1_score,
            "false_positive_rate": latest_eval.false_positive_rate,
            "financial_calc_accuracy": latest_eval.financial_calc_accuracy,
            "dataset_size": latest_eval.dataset_size,
            "avg_latency_ms": latest_eval.avg_latency_ms,
        } if latest_eval else None,
        "ai_status": GeminiFreeClient().get_status(),
        "observability": get_observer().health_status(latest_inv),
    }


# ---------------------------------------------------------------------------
# Document Upload Centre
# ---------------------------------------------------------------------------
@router.post("/documents/upload", dependencies=[Depends(enforce_rate_limit)])
async def upload_documents(
    files: list[UploadFile] = File(...),
    allow_external_ai: bool = Query(default=False),
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bid = ctx["business_id"]
    settings = get_settings()
    results = []

    limit = settings.max_upload_mb * 1024 * 1024
    if len(files) > 10 or sum(f.size or 0 for f in files) > 2 * limit:
        raise HTTPException(413, "Upload at most 10 files and 30 MB per request")
    for f in files:
        raw = await f.read(limit + 1)
        safe_name = validate_upload(f.filename or "document.csv", len(raw))
        validate_file_content(safe_name, raw)
        digest = sha256_bytes(raw)
        dup = db.query(Document).filter(Document.business_id == bid, Document.sha256_hash == digest).first()
        if dup:
            results.append({
                "filename": safe_name,
                "status": "duplicate_skipped",
                "message": f"Identical file already uploaded as '{dup.filename}' (SHA-256 match).",
                "document_id": dup.id,
            })
            continue

        stored_name = f"{bid}_{uuid.uuid4().hex[:8]}_{safe_name}"
        dest = settings.upload_path / stored_name
        dest.write_bytes(raw)

        parsed = process_uploaded_document(dest, safe_name, raw, allow_external_ai=allow_external_ai)
        # Strict truthfulness: zero extracted records cannot be marked as successfully processed!
        doc_status = "processed" if len(parsed["records"]) > 0 else "needs_review"
        doc = Document(
            business_id=bid,
            filename=safe_name,
            storage_path=str(dest),
            sha256_hash=digest,
            mime_type=f.content_type or "application/octet-stream",
            file_size_bytes=len(raw),
            doc_type=parsed["doc_type"],
            classification_confidence=parsed["classification_confidence"],
            status=doc_status,
            page_count=parsed["page_count"],
            row_count=parsed["row_count"],
            raw_text_preview=parsed["raw_text_preview"],
            injection_detected=parsed["injection_detected"],
            injection_flags=parsed["injection_flags"],
            meta_json=parsed["meta_json"],
        )
        db.add(doc)
        db.flush()
        ingested = _persist_ledger_from_records(db, bid, doc, parsed["records"])
        _log_audit(db, ctx, "upload_document", "document", str(doc.id), {"filename": safe_name, "ingested_records": ingested, "status": doc_status})
        db.commit()

        results.append({
            "document_id": doc.id,
            "filename": safe_name,
            "status": doc_status,
            "doc_type": doc.doc_type,
            "confidence": doc.classification_confidence,
            "records_extracted": ingested,
            "injection_detected": doc.injection_detected,
            "ocr_engine": (doc.meta_json or {}).get("ocr_engine"),
            "extraction_engine": (doc.meta_json or {}).get("extraction_engine"),
        })

    return {"uploaded": results}


@router.get("/documents")
def list_documents(
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    docs = db.query(Document).filter(Document.business_id == ctx["business_id"]).order_by(Document.id.desc()).all()
    return {
        "documents": [
            {
                "id": d.id,
                "filename": d.filename,
                "doc_type": d.doc_type,
                "classification_confidence": d.classification_confidence,
                "status": d.status,
                "file_size_bytes": d.file_size_bytes,
                "page_count": d.page_count,
                "row_count": d.row_count,
                "injection_detected": d.injection_detected,
                "injection_flags": d.injection_flags or [],
                "created_at": d.created_at.isoformat() if d.created_at else None,
                "file_url": f"/api/documents/{d.id}/file",
            }
            for d in docs
        ]
    }


@router.get("/documents/{doc_id}/file")
def download_uploaded_document(
    doc_id: int,
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> FileResponse:
    doc = db.query(Document).filter(Document.id == doc_id, Document.business_id == ctx["business_id"]).first()
    if not doc or not Path(doc.storage_path).exists():
        raise HTTPException(status_code=404, detail="Document file not found")
    return FileResponse(path=doc.storage_path, filename=doc.filename)


@router.get("/documents/{doc_id}")
def get_document_detail(
    doc_id: int,
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    doc = db.query(Document).filter(Document.id == doc_id, Document.business_id == ctx["business_id"]).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    recs = db.query(ExtractedRecord).filter(ExtractedRecord.document_id == doc.id).order_by(ExtractedRecord.row_number).all()
    return {
        "document": {
            "id": doc.id,
            "filename": doc.filename,
            "doc_type": doc.doc_type,
            "classification_confidence": doc.classification_confidence,
            "page_count": doc.page_count,
            "row_count": doc.row_count,
            "raw_text_preview": doc.raw_text_preview,
            "injection_detected": doc.injection_detected,
            "injection_flags": doc.injection_flags or [],
            "meta_json": doc.meta_json or {},
        },
        "extracted_records": [
            {
                "id": r.id,
                "record_type": r.record_type,
                "supplier_name": r.supplier_name,
                "invoice_number": r.invoice_number,
                "invoice_date": r.invoice_date,
                "po_number": r.po_number,
                "sku": r.sku,
                "product_name": r.product_name,
                "ordered_qty": float(r.ordered_qty) if r.ordered_qty is not None else None,
                "delivered_qty": float(r.delivered_qty) if r.delivered_qty is not None else None,
                "billed_qty": float(r.billed_qty) if r.billed_qty is not None else None,
                "agreed_price": float(r.agreed_price) if r.agreed_price is not None else None,
                "actual_billed_price": float(r.actual_billed_price) if r.actual_billed_price is not None else None,
                "total_amount": float(r.total_amount) if r.total_amount is not None else None,
                "payment_reference": r.payment_reference,
                "payment_status": r.payment_status,
                "refund_amount": float(r.refund_amount) if r.refund_amount is not None else None,
                "page_number": r.page_number,
                "row_number": r.row_number,
                "extraction_confidence": r.extraction_confidence,
                "human_corrected": r.human_corrected,
                "notes": r.notes or "",
            }
            for r in recs
        ],
    }


@router.patch("/records/{record_id}")
def correct_extracted_record(
    record_id: int,
    req: CorrectRecordReq,
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rec = db.query(ExtractedRecord).filter(
        ExtractedRecord.id == record_id, ExtractedRecord.business_id == ctx["business_id"]
    ).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Extracted record not found")
    updates = req.model_dump(exclude_none=True)
    for k, v in updates.items():
        if k in ("billed_qty", "delivered_qty", "agreed_price", "actual_billed_price", "total_amount", "refund_amount"):
            setattr(rec, k, to_decimal(v))
        else:
            setattr(rec, k, v)
    rec.human_corrected = True

    ledger = db.query(LedgerEntry).filter(
        LedgerEntry.document_id == rec.document_id,
        LedgerEntry.source_row == rec.row_number,
        LedgerEntry.business_id == ctx["business_id"],
    ).first()
    if ledger:
        if "supplier_name" in updates:
            ledger.supplier_name = updates["supplier_name"]
        if "total_amount" in updates:
            ledger.amount = to_decimal(updates["total_amount"])
        if "actual_billed_price" in updates:
            ledger.unit_price = to_decimal(updates["actual_billed_price"])
        if "billed_qty" in updates:
            ledger.quantity = to_decimal(updates["billed_qty"])
        if "payment_status" in updates:
            ledger.status = updates["payment_status"]
        if "notes" in updates:
            ledger.notes = updates["notes"]

    _log_audit(db, ctx, "human_correction", "extracted_record", str(rec.id), updates)
    db.commit()
    return {"message": "Record updated. Re-run investigation to recalculate exposure.", "record_id": rec.id}


@router.delete("/documents/{doc_id}")
def delete_document(
    doc_id: int,
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    doc = db.query(Document).filter(Document.id == doc_id, Document.business_id == ctx["business_id"]).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    db.query(LedgerEntry).filter(LedgerEntry.document_id == doc.id).delete()
    db.delete(doc)
    _log_audit(db, ctx, "delete_document", "document", str(doc_id))
    db.commit()
    return {"deleted": True, "document_id": doc_id}


# ---------------------------------------------------------------------------
# Autonomous Investigation & Live SSE Streaming
# ---------------------------------------------------------------------------
@router.post("/investigations/run", dependencies=[Depends(enforce_rate_limit)])
def run_investigation(
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if omega_worker.installed():
        db.rollback()
        return omega_worker.run_web(ctx, lambda session: _investigate(ctx, session), lambda _: None)
    return _investigate(ctx, db)


def _investigate(ctx, db, on_event=None):
    biz = db.query(Business).filter(Business.id == ctx["business_id"]).first()
    orch = InvestigationOrchestrator(db, ctx["business_id"], biz.name if biz else "Your Business")
    inv = orch.run(trigger_source="sse_live" if on_event else "manual", on_event=on_event)
    _log_audit(db, ctx, "run_investigation", "investigation", str(inv.id), {"findings": inv.findings_count})
    db.commit()
    return {
        "investigation_id": inv.id,
        "status": inv.status,
        "duration_ms": inv.duration_ms,
        "tools_executed_count": inv.tools_executed_count,
        "findings_count": inv.findings_count,
        "potential_exposure": float(inv.potential_exposure),
        "verified_exposure": float(inv.verified_exposure),
        "missing_documents": (inv.checkpoint_json or {}).get("missing_documents", []),
        "observer_backend": inv.observer_backend,
        "trace_id": inv.trace_id,
    }


@router.post("/investigations/stream", dependencies=[Depends(enforce_rate_limit)])
def stream_investigation(
    simulate: bool = False,
    ctx=Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    bid = ctx["business_id"]
    biz = db.query(Business).filter(Business.id == bid).first()
    if simulate and (not biz or not biz.is_demo):
        raise HTTPException(403, "Interruption tests require a demo workspace")
    if simulate and not omega_worker.installed():
        raise HTTPException(503, "Omega is not installed")
    db.rollback()
    q = queue.Queue()

    def notify(state):
        q.put({"type": "omega", "data": {"state": state}})

    def execute(session):
        return _investigate(ctx, session, lambda evt: q.put({"type": "tool_event", "data": evt}))

    def _worker() -> None:
        try:
            if omega_worker.installed():
                result = omega_worker.run_web(ctx, execute, notify, simulate)
                notify("completed")
            else:
                with SessionLocal() as session:
                    result = execute(session)
            result["potential_formatted"] = format_inr(result["potential_exposure"])
            q.put({"type": "done", "data": result})
        except Exception:
            q.put({"type": "error", "data": {"message": "Investigation failed. Check the server log."}})
            import logging
            logging.getLogger(__name__).exception("Investigation failed")
        finally:
            q.put(None)

    threading.Thread(target=_worker, daemon=True).start()

    def _gen():
        while True:
            item = q.get()
            if item is None:
                break
            yield f"event: {item['type']}\ndata: {json.dumps(item['data'])}\n\n"

    return StreamingResponse(_gen(), media_type="text/event-stream")


@router.get("/investigations/latest")
def get_latest_investigation(
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    inv = db.query(Investigation).filter(Investigation.business_id == ctx["business_id"]).order_by(Investigation.id.desc()).first()
    if not inv:
        return {"investigation": None, "events": []}
    events = db.query(InvestigationEvent).filter(InvestigationEvent.investigation_id == inv.id).order_by(InvestigationEvent.step_index).all()
    return {
        "investigation": {
            "id": inv.id,
            "status": inv.status,
            "duration_ms": inv.duration_ms,
            "tools_executed_count": inv.tools_executed_count,
            "findings_count": inv.findings_count,
            "potential_exposure": float(inv.potential_exposure),
            "verified_exposure": float(inv.verified_exposure),
            "missing_documents": (inv.checkpoint_json or {}).get("missing_documents", []),
            "ai_provider": (inv.checkpoint_json or {}).get("ai_provider"),
            "ai_model": (inv.checkpoint_json or {}).get("ai_model"),
            "ai_objective": (inv.checkpoint_json or {}).get("ai_objective"),
            "ai_selected_tools": (inv.checkpoint_json or {}).get("ai_selected_tools", []),
            "ai_rationale": (inv.checkpoint_json or {}).get("ai_rationale"),
            "observer_backend": inv.observer_backend,
            "trace_id": inv.trace_id,
            "started_at": inv.started_at.isoformat() if inv.started_at else None,
            "completed_at": inv.completed_at.isoformat() if inv.completed_at else None,
        },
        "events": [
            {
                "id": e.id,
                "step_index": e.step_index,
                "tool_name": e.tool_name,
                "phase": e.phase,
                "status": e.status,
                "summary": e.summary,
                "duration_ms": e.duration_ms,
                "output_preview": e.output_preview_json or {},
                "timestamp": e.timestamp.isoformat() if e.timestamp else None,
            }
            for e in events
        ],
    }


# ---------------------------------------------------------------------------
# Findings & Evidence Comparison
# ---------------------------------------------------------------------------
@router.get("/findings")
def list_findings(
    category: Optional[str] = None,
    status: Optional[str] = None,
    supplier: Optional[str] = None,
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    q = db.query(Finding).filter(Finding.business_id == ctx["business_id"])
    if category:
        q = q.filter(Finding.category == category)
    if status:
        q = q.filter(Finding.verification_status == status)
    if supplier:
        q = q.filter(Finding.supplier.ilike(f"%{supplier}%"))
    items = q.order_by(Finding.difference_value.desc()).all()
    return {"findings": [_serialize_finding(f) for f in items], "metrics": _exposure_metrics(db, ctx["business_id"])}


@router.get("/findings/{finding_id}")
def get_finding_detail(
    finding_id: int,
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    f = db.query(Finding).filter(Finding.id == finding_id, Finding.business_id == ctx["business_id"]).first()
    if not f:
        raise HTTPException(status_code=404, detail="Finding not found")
    related_entries = db.query(LedgerEntry).filter(
        LedgerEntry.business_id == ctx["business_id"],
        (LedgerEntry.related_invoice_no == f.invoice_reference) | (LedgerEntry.reference_id == f.invoice_reference),
    ).all()
    return {
        "finding": _serialize_finding(f),
        "related_records": [
            {
                "id": e.id,
                "entry_type": e.entry_type,
                "reference_id": e.reference_id,
                "supplier_name": e.supplier_name,
                "entry_date": e.entry_date,
                "quantity": float(e.quantity),
                "unit_price": float(e.unit_price),
                "amount": float(e.amount),
                "status": e.status,
                "payment_ref": e.payment_ref,
                "source_doc_name": e.source_doc_name,
                "source_page": e.source_page,
                "source_row": e.source_row,
                "notes": e.notes,
            }
            for e in related_entries
        ],
    }


# ---------------------------------------------------------------------------
# Recovery Centre (Strict State Machine Enforced)
# ---------------------------------------------------------------------------
@router.get("/recovery")
def list_recovery_cases(
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    findings = db.query(Finding).filter(Finding.business_id == ctx["business_id"]).order_by(Finding.difference_value.desc()).all()
    return {
        "metrics": _exposure_metrics(db, ctx["business_id"]),
        "cases": [_serialize_finding(f) for f in findings],
    }


@router.patch("/recovery/{case_id}")
def update_recovery_case(
    case_id: int,
    req: RecoveryUpdateReq,
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rc = db.query(RecoveryCase).filter(
        RecoveryCase.id == case_id, RecoveryCase.business_id == ctx["business_id"]
    ).first()
    if not rc:
        raise HTTPException(status_code=404, detail="Recovery case not found")

    if req.confirmed_recovered_amount is not None and (req.stage or "").strip().lower() not in (
        "partially_recovered", "fully_recovered", "recovered"
    ):
        raise HTTPException(status_code=400, detail="Specify a recovery stage with the cumulative amount.")
    if req.stage is not None:
        target = req.stage.strip().lower()
        # Normalize legacy alias cleanly
        if target == "recovered":
            target = "fully_recovered"
        if target == "approved":
            target = "owner_approved"

        if not can_transition(rc.stage, target):
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Invalid transition from '{rc.stage}' to '{target}'. "
                    f"Allowed next stages: {', '.join(allowed_next_stages(rc.stage)) or 'none'}."
                ),
            )

        if target in ("partially_recovered", "fully_recovered"):
            claimed = to_decimal(rc.claimed_amount)
            rec_amt = to_decimal(req.confirmed_recovered_amount) if req.confirmed_recovered_amount is not None else claimed
            if rec_amt <= 0 or rec_amt < to_decimal(rc.confirmed_recovered_amount):
                raise HTTPException(status_code=400, detail="Cumulative recovery must be positive and cannot decrease.")
            if target == "fully_recovered" and rec_amt != claimed:
                raise HTTPException(status_code=400, detail="Full recovery must equal the claim.")
            if target == "partially_recovered" and (rec_amt <= Decimal("0.00") or rec_amt >= claimed):
                raise HTTPException(
                    status_code=400,
                    detail="Partial recovery amount must be greater than ₹0 and less than claimed amount.",
                )
            if rec_amt > claimed:
                raise HTTPException(
                    status_code=400,
                    detail="Recovered amount cannot exceed claimed exposure.",
                )
            rc.confirmed_recovered_amount = rec_amt
            if target == "fully_recovered":
                rc.resolved_at = datetime.now(timezone.utc)

        if target == "owner_approved":
            rc.approved_by = ctx["email"]
            rc.approved_at = datetime.now(timezone.utc)

        if target == "false_positive":
            require_owner(ctx)
            if rc.stage == target:
                raise HTTPException(409, "Correction already recorded")
            if req.correction_reason not in {"repeated_import", "split_payment", "other"}:
                raise HTTPException(422, "Unknown correction reason")
            correction = learning.record(db, rc.finding, req.correction_reason, (req.evidence_note or "").strip())
            traject.feedback(db, correction)
        rc.stage = target

    if req.dispute_subject is not None:
        rc.dispute_subject = req.dispute_subject
    if req.dispute_body is not None:
        rc.dispute_body = req.dispute_body
    if req.supplier_response is not None:
        rc.supplier_response = req.supplier_response
    if req.prevented_loss_amount is not None:
        rc.prevented_loss_amount = to_decimal(req.prevented_loss_amount)

    _log_audit(db, ctx, "update_recovery_case", "recovery_case", str(rc.id), req.model_dump(exclude_none=True))
    db.commit()
    db.refresh(rc)
    return {
        "case_id": rc.id,
        "stage": rc.stage,
        "allowed_next_stages": allowed_next_stages(rc.stage),
        "confirmed_recovered_amount": float(rc.confirmed_recovered_amount),
        "remaining_amount": float(max(Decimal("0.00"), to_decimal(rc.claimed_amount) - to_decimal(rc.confirmed_recovered_amount))),
        "metrics": _exposure_metrics(db, ctx["business_id"]),
    }


class GenerateEmailReq(BaseModel):
    tone: str = "formal"  # formal, polite, assertive
    language: str = "en"  # en, hi
    recipient_email: str = ""
    cc_email: str = ""
    use_ai: bool = True


@router.post("/recovery/{case_id}/generate-email", dependencies=[Depends(enforce_rate_limit)])
def generate_case_email(
    case_id: int,
    req: GenerateEmailReq,
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rc = db.query(RecoveryCase).filter(
        RecoveryCase.id == case_id, RecoveryCase.business_id == ctx["business_id"]
    ).first()
    if not rc:
        raise HTTPException(status_code=404, detail="Recovery case not found")
    finding = db.query(Finding).filter(Finding.id == rc.finding_id).first()
    biz = db.query(Business).filter(Business.id == ctx["business_id"]).first()
    res = generate_dispute_email(
        finding=finding,
        business_name=biz.name if biz else "Your Business",
        tone=req.tone,
        language=req.language,
        recipient_email=req.recipient_email,
        cc_email=req.cc_email,
        use_ai=req.use_ai,
    )
    # Preview only. The editor persists drafts through explicit Save.
    _log_audit(db, ctx, "generate_ai_email", "recovery_case", str(rc.id), {
        "tone": res["tone"], "language": res["language"], "generated_by": res["generated_by"]
    })
    db.commit()
    return res


@router.post("/recovery/{case_id}/download-pdf", dependencies=[Depends(enforce_rate_limit)])
def download_case_pdf(
    case_id: int,
    recipient: str = Body(default="", max_length=320),
    cc: str = Body(default="", max_length=320),
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    rc = db.query(RecoveryCase).filter(
        RecoveryCase.id == case_id, RecoveryCase.business_id == ctx["business_id"]
    ).first()
    if not rc:
        raise HTTPException(status_code=404, detail="Recovery case not found")
    finding = db.query(Finding).filter(Finding.id == rc.finding_id).first()
    pdf_bytes = render_email_pdf(rc.dispute_subject, rc.dispute_body, finding.finding_code, recipient=recipient, cc=cc)
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={finding.finding_code}_dispute_notice.pdf"},
    )


# ---------------------------------------------------------------------------
# Supplier Intelligence
# ---------------------------------------------------------------------------
@router.get("/suppliers")
def list_suppliers(
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bid = ctx["business_id"]
    suppliers = db.query(Supplier).filter(Supplier.business_id == bid).order_by(Supplier.risk_score.desc()).all()
    entries = db.query(LedgerEntry).filter(LedgerEntry.business_id == bid, LedgerEntry.entry_type == "invoice").all()
    findings = db.query(Finding).filter(Finding.business_id == bid, Finding.verification_status != "Insufficient evidence").all()

    out = []
    for s in suppliers:
        s_invs = [e for e in entries if e.supplier_id == s.id and e.status.lower() != "cancelled"]
        s_findings = [f for f in findings if f.supplier.lower().strip() == s.name.lower().strip()]
        total_spend = sum((to_decimal(e.amount) for e in s_invs), Decimal("0.00"))
        total_leak = sum((to_decimal(f.difference_value) for f in s_findings), Decimal("0.00"))
        out.append({
            "id": s.id,
            "name": s.name,
            "category": s.category,
            "payment_terms_days": s.payment_terms_days,
            "risk_score": round(s.risk_score, 1),
            "invoice_count": len(s_invs),
            "total_spend": float(total_spend),
            "total_spend_formatted": format_inr(total_spend),
            "discrepancy_count": len(s_findings),
            "total_leakage": float(total_leak),
            "total_leakage_formatted": format_inr(total_leak),
        })
    return {"suppliers": out}


# ---------------------------------------------------------------------------
# AI Business Assistant
# ---------------------------------------------------------------------------
@router.get("/assistant/history")
def get_chat_history(
    session_id: str = "default",
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    msgs = db.query(ChatMessage).filter(ChatMessage.business_id == ctx["business_id"], ChatMessage.session_id == session_id).order_by(ChatMessage.id).all()
    return {
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "language": m.language,
                "content": m.content,
                "citations": m.citations_json or [],
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in msgs
        ]
    }


@router.post("/assistant/ask", dependencies=[Depends(enforce_rate_limit)])
def ask_assistant(
    req: ChatReq,
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bid = ctx["business_id"]
    res = answer_business_question(db, bid, req.message)
    db.add(ChatMessage(business_id=bid, session_id=req.session_id, role="user", language=res["language"], content=req.message))
    db.add(ChatMessage(
        business_id=bid, session_id=req.session_id, role="assistant",
        language=res["language"], content=res["answer"], citations_json=res["citations"],
    ))
    db.commit()
    return res


# ---------------------------------------------------------------------------
# Agent Activity, Future AGI Observability & Evaluation
# ---------------------------------------------------------------------------
@router.get("/observability/status")
def observability_status(ctx=Depends(get_current_user_context), db: Session = Depends(get_db)):
    runs = db.query(Investigation).filter(Investigation.business_id == ctx["business_id"])
    latest = runs.order_by(Investigation.id.desc()).first()
    events = (db.query(InvestigationEvent, Investigation.trace_id)
              .join(Investigation, Investigation.id == InvestigationEvent.investigation_id)
              .filter(Investigation.business_id == ctx["business_id"])
              .order_by(InvestigationEvent.id.desc()).limit(40).all())
    return {
        "observer": get_observer().health_status(latest),
        "ai_status": GeminiFreeClient().get_status(),
        "recent_traces": [dict(trace_id=tid, tool_name=e.tool_name, duration_ms=e.duration_ms,
                              status=e.status) for e, tid in events],
    }


@router.post("/evaluation/run", dependencies=[Depends(enforce_rate_limit)])
def run_eval(
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    run = run_evaluation_suite(db, business_id=ctx["business_id"])
    return {
        "id": run.id,
        "evaluator_backend": run.evaluator_backend,
        "dataset_size": run.dataset_size,
        "precision": run.precision,
        "recall": run.recall,
        "f1_score": run.f1_score,
        "false_positive_rate": run.false_positive_rate,
        "financial_calc_accuracy": run.financial_calc_accuracy,
        "evidence_citation_accuracy": run.evidence_citation_accuracy,
        "unsupported_claim_rate": run.unsupported_claim_rate,
        "avg_latency_ms": run.avg_latency_ms,
        "details": run.details_json,
    }


@router.get("/evaluation/history")
def eval_history(ctx=Depends(get_current_user_context), db: Session = Depends(get_db)) -> dict[str, Any]:
    runs = db.query(EvaluationRun).filter(EvaluationRun.business_id == ctx["business_id"]).order_by(EvaluationRun.id.desc()).limit(10).all()
    return {
        "runs": [
            {
                "id": r.id,
                "evaluator_backend": r.evaluator_backend,
                "dataset_size": r.dataset_size,
                "precision": r.precision,
                "recall": r.recall,
                "f1_score": r.f1_score,
                "false_positive_rate": r.false_positive_rate,
                "financial_calc_accuracy": r.financial_calc_accuracy,
                "evidence_citation_accuracy": r.evidence_citation_accuracy,
                "unsupported_claim_rate": r.unsupported_claim_rate,
                "avg_latency_ms": r.avg_latency_ms,
                "metrics": (r.details_json or {}).get("metrics", {}),
                "failed_cases": (r.details_json or {}).get("failed_cases", []),
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in runs
        ]
    }


# ---------------------------------------------------------------------------
# Reports & Settings
# ---------------------------------------------------------------------------
def safe_csv_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


@router.get("/reports/export-csv")
def export_findings_csv(
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    findings = db.query(Finding).filter(Finding.business_id == ctx["business_id"]).order_by(Finding.id).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Finding ID", "Category", "Supplier", "Invoice Ref", "Expected (INR)", "Actual (INR)", "Difference (INR)", "Status", "Document", "Reference", "Recommended Action"])
    for f in findings:
        writer.writerow([safe_csv_cell(v) for v in (
            f.finding_code, f.category, f.supplier, f.invoice_reference,
            str(f.expected_value), str(f.actual_value), str(f.difference_value),
            f.verification_status, f.supporting_document, f.source_reference, f.recommended_action,
        )])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=leakguard_findings_report.csv"},
    )


@router.get("/audit-logs")
def get_audit_logs(
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    logs = db.query(AuditLog).filter(AuditLog.business_id == ctx["business_id"]).order_by(AuditLog.id.desc()).limit(100).all()
    return {
        "logs": [
            {
                "id": l.id,
                "user_email": l.user_email,
                "action": l.action,
                "entity_type": l.entity_type,
                "entity_id": l.entity_id,
                "details": l.details_json or {},
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
            for l in logs
        ]
    }


@router.patch("/settings/business")
def update_business(
    req: BusinessUpdateReq,
    ctx: dict[str, Any] = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    biz = db.query(Business).filter(Business.id == ctx["business_id"]).first()
    if not biz:
        raise HTTPException(status_code=404, detail="Business not found")
    biz.name = req.name.strip()
    biz.gstin = req.gstin
    biz.industry = req.industry
    biz.city = req.city
    _log_audit(db, ctx, "update_business", "business", str(biz.id))
    db.commit()
    return {"id": biz.id, "name": biz.name, "gstin": biz.gstin, "industry": biz.industry, "city": biz.city}


def require_owner(ctx):
    if ctx["role"] != "owner":
        raise HTTPException(403, "Owner access required")


@router.get("/learning")
def correction_history(ctx=Depends(get_current_user_context), db: Session = Depends(get_db)):
    require_owner(ctx)
    bid = ctx["business_id"]
    items = db.query(Correction).filter_by(business_id=bid).order_by(Correction.id.desc()).all()
    from collections import Counter
    counts = Counter((r.category, r.supplier, r.reason) for r in items)
    deliveries = db.query(TraceDelivery).filter_by(business_id=bid)
    recent = db.query(Investigation).filter_by(business_id=bid).order_by(Investigation.id.desc()).first()
    exclusions = [entry for e in recent.events for entry in
                  (e.output_preview_json or {}).get("approved_exclusions", [])] if recent else []
    return {"configured": bool(get_settings().trajectdb_url),
            "delivered": deliveries.filter_by(delivered=True).count(),
            "pending": deliveries.filter_by(delivered=False).count(), "exclusions": exclusions,
            "items": [dict(id=r.id, supplier=r.supplier, invoice=r.invoice, category=r.category,
                           reason=r.reason, state=r.state, note=r.note, evaluation=r.evaluation,
                           similar=counts[(r.category, r.supplier, r.reason)] - 1)
                      for r in items]}


@router.post("/learning/sync", dependencies=[Depends(enforce_rate_limit)])
def sync_history(ctx=Depends(get_current_user_context), db: Session = Depends(get_db)):
    require_owner(ctx)
    traject.sync(db, ctx["business_id"])
    db.commit()
    return {"ok": True}


@router.post("/learning/{item_id}/{decision}", dependencies=[Depends(enforce_rate_limit)])
def decide_rule(item_id: int, decision: str, ctx=Depends(get_current_user_context),
                db: Session = Depends(get_db)):
    require_owner(ctx)
    bid = ctx["business_id"]
    row = db.query(Correction).filter_by(id=item_id, business_id=bid).one_or_none()
    if not row:
        raise HTTPException(404, "Correction not found")
    changes = {("pending", "approve"): "active", ("pending", "reject"): "rejected",
               ("active", "revoke"): "revoked"}
    state = changes.get((row.state, decision))
    if not state:
        raise HTTPException(409, "Decision no longer available")
    if state == "active":
        if row.supplier in learning.active_rules(db, bid):
            raise HTTPException(409, "This supplier already has an active rule")
        evaluation = learning.replay()
        if not evaluation["safe"] or evaluation["version"] != row.evaluation.get("version"):
            raise HTTPException(409, "Regression checks failed or rule changed")
    updated = db.query(Correction).filter_by(id=item_id, business_id=bid, state=row.state).update(
        {"state": state}, synchronize_session=False)
    if not updated:
        raise HTTPException(409, "Decision already recorded")
    db.refresh(row)
    _log_audit(db, ctx, "learning_" + decision, "correction", str(row.id))
    traject.feedback(db, row)
    db.commit()
    return {"state": state}
