"""PostgreSQL-compatible SQLAlchemy models for LeakGuard AI."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Business(Base):
    __tablename__ = "businesses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    gstin: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    industry: Mapped[str] = mapped_column(String(120), default="Retail & Distribution")
    currency: Mapped[str] = mapped_column(String(10), default="INR")
    city: Mapped[str] = mapped_column(String(100), default="Bengaluru")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    users: Mapped[list["User"]] = relationship(back_populates="business", cascade="all, delete-orphan")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(40), default="owner")  # owner, accountant, viewer
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    business: Mapped["Business"] = relationship(back_populates="users")


class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = (UniqueConstraint("business_id", "normalized_name", name="uq_supplier_biz_norm"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    gstin: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    category: Mapped[str] = mapped_column(String(120), default="General Wholesale")
    payment_terms_days: Mapped[int] = mapped_column(Integer, default=30)
    risk_score: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), default="application/octet-stream")
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    doc_type: Mapped[str] = mapped_column(String(60), default="unknown", index=True)
    classification_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(40), default="processed")
    page_count: Mapped[int] = mapped_column(Integer, default=1)
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    raw_text_preview: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    injection_detected: Mapped[bool] = mapped_column(Boolean, default=False)
    injection_flags: Mapped[Optional[list]] = mapped_column(JSON, default=list)
    meta_json: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    extracted_records: Mapped[list["ExtractedRecord"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class ExtractedRecord(Base):
    __tablename__ = "extracted_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    record_type: Mapped[str] = mapped_column(String(60), index=True)
    supplier_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    supplier_gstin: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    invoice_number: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    invoice_date: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    po_number: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    product_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    sku: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    ordered_qty: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2), nullable=True)
    delivered_qty: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2), nullable=True)
    billed_qty: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2), nullable=True)
    agreed_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2), nullable=True)
    actual_billed_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2), nullable=True)
    discount_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    gst_rate: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2), default=Decimal("0.00"))
    gst_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    total_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2), nullable=True)
    payment_reference: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    payment_status: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    refund_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2), nullable=True)
    page_number: Mapped[int] = mapped_column(Integer, default=1)
    row_number: Mapped[int] = mapped_column(Integer, default=1)
    extraction_confidence: Mapped[float] = mapped_column(Float, default=0.9)
    human_corrected: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    extra_json: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    document: Mapped["Document"] = relationship(back_populates="extracted_records")


class LedgerEntry(Base):
    """Unified normalized transaction record for PO, GRN, Invoice, Payment, Refund, Inventory, Contract."""
    __tablename__ = "ledger_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[Optional[int]] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    supplier_id: Mapped[Optional[int]] = mapped_column(ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True)
    entry_type: Mapped[str] = mapped_column(String(50), index=True)
    # po, grn, invoice, payment, refund, inventory, contract, credit_note, receivable
    reference_id: Mapped[str] = mapped_column(String(120), index=True)
    related_invoice_no: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    related_po_no: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    supplier_name: Mapped[str] = mapped_column(String(200), nullable=False)
    entry_date: Mapped[str] = mapped_column(String(40), nullable=False)
    sku: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    product_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    gst_rate: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"))
    gst_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    status: Mapped[str] = mapped_column(String(60), default="recorded")
    payment_ref: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    source_page: Mapped[int] = mapped_column(Integer, default=1)
    source_row: Mapped[int] = mapped_column(Integer, default=1)
    source_doc_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_revised: Mapped[bool] = mapped_column(Boolean, default=False)
    is_partial: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    extra_json: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Investigation(Base):
    __tablename__ = "investigations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(40), default="pending", index=True)
    trigger_source: Mapped[str] = mapped_column(String(80), default="manual")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    checkpoint_json: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    tools_executed_count: Mapped[int] = mapped_column(Integer, default=0)
    findings_count: Mapped[int] = mapped_column(Integer, default=0)
    potential_exposure: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    verified_exposure: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    observer_backend: Mapped[str] = mapped_column(String(60), default="LocalObserver")
    trace_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    events: Mapped[list["InvestigationEvent"]] = relationship(
        back_populates="investigation", cascade="all, delete-orphan", order_by="InvestigationEvent.id"
    )
    findings: Mapped[list["Finding"]] = relationship(
        back_populates="investigation", cascade="all, delete-orphan"
    )


class InvestigationEvent(Base):
    __tablename__ = "investigation_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    investigation_id: Mapped[int] = mapped_column(ForeignKey("investigations.id", ondelete="CASCADE"), index=True)
    step_index: Mapped[int] = mapped_column(Integer, default=0)
    tool_name: Mapped[str] = mapped_column(String(100), nullable=False)
    phase: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="completed")  # running, completed, retried, skipped, error
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    output_preview_json: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    investigation: Mapped["Investigation"] = relationship(back_populates="events")


class Finding(Base):
    __tablename__ = "findings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    investigation_id: Mapped[int] = mapped_column(ForeignKey("investigations.id", ondelete="CASCADE"), index=True)
    finding_code: Mapped[str] = mapped_column(String(40), index=True)  # e.g. FND-001
    category: Mapped[str] = mapped_column(String(80), index=True)
    # duplicate_payment, duplicate_invoice, overcharging, missing_delivery, math_error,
    # unmatched_payment, pending_refund, inventory_discrepancy, overdue_receivable, contract_violation
    supplier: Mapped[str] = mapped_column(String(200), nullable=False)
    invoice_reference: Mapped[str] = mapped_column(String(120), nullable=False)
    expected_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    actual_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    difference_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    supporting_document: Mapped[str] = mapped_column(String(255), nullable=False)
    supporting_document_id: Mapped[Optional[int]] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    source_reference: Mapped[str] = mapped_column(String(255), nullable=False)  # Page X / Row Y
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(60), index=True)
    # "Verified discrepancy", "Potential discrepancy", "Requires human review", "Insufficient evidence"
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(30), default="medium")  # high, medium, low
    dedup_key: Mapped[str] = mapped_column(String(200), index=True)
    evidence_json: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    investigation: Mapped["Investigation"] = relationship(back_populates="findings")
    recovery_case: Mapped[Optional["RecoveryCase"]] = relationship(
        back_populates="finding", uselist=False, cascade="all, delete-orphan"
    )


class RecoveryCase(Base):
    __tablename__ = "recovery_cases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id", ondelete="CASCADE"), unique=True, index=True)
    stage: Mapped[str] = mapped_column(String(50), default="recommended", index=True)
    # detected, investigated, verified, recommended, dispute_drafted, approved, pending_supplier, recovered, rejected
    claimed_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    confirmed_recovered_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    prevented_loss_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    dispute_subject: Mapped[str] = mapped_column(String(255), default="")
    dispute_body: Mapped[str] = mapped_column(Text, default="")
    supplier_response: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    approved_by: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    finding: Mapped["Finding"] = relationship(back_populates="recovery_case")


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    business_id: Mapped[Optional[int]] = mapped_column(ForeignKey("businesses.id", ondelete="SET NULL"), nullable=True)
    evaluator_backend: Mapped[str] = mapped_column(String(80), default="LocalEvaluator")
    dataset_size: Mapped[int] = mapped_column(Integer, default=0)
    precision: Mapped[float] = mapped_column(Float, default=0.0)
    recall: Mapped[float] = mapped_column(Float, default=0.0)
    f1_score: Mapped[float] = mapped_column(Float, default=0.0)
    false_positive_rate: Mapped[float] = mapped_column(Float, default=0.0)
    financial_calc_accuracy: Mapped[float] = mapped_column(Float, default=0.0)
    evidence_citation_accuracy: Mapped[float] = mapped_column(Float, default=0.0)
    unsupported_claim_rate: Mapped[float] = mapped_column(Float, default=0.0)
    avg_latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    details_json: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[str] = mapped_column(String(100), default="default", index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user, assistant
    language: Mapped[str] = mapped_column(String(20), default="en")  # en, hi, hinglish
    content: Mapped[str] = mapped_column(Text, nullable=False)
    citations_json: Mapped[Optional[list]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    business_id: Mapped[Optional[int]] = mapped_column(ForeignKey("businesses.id", ondelete="SET NULL"), nullable=True, index=True)
    user_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    action: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    details_json: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Correction(Base):
    """Case snapshots survive re-investigation. Decisions apply to one business."""
    __tablename__ = "corrections"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    trace_id: Mapped[str] = mapped_column(String(120))
    supplier: Mapped[str] = mapped_column(String(200))
    invoice: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(60))
    reason: Mapped[str] = mapped_column(String(60))
    note: Mapped[str] = mapped_column(String(500))
    state: Mapped[str] = mapped_column(String(24))
    evaluation: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TraceDelivery(Base):
    __tablename__ = "trace_deliveries"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    delivered: Mapped[bool] = mapped_column(default=False)
