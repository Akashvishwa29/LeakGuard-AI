"""Deterministic counterfactual replay. No model can write or approve a rule."""
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from app.db.models import Correction
from app.evaluation.dataset import get_evaluation_cases
from app.evaluation.runner import _evaluate_single_case

VERSION = "same-transfer-v1"


def same_transfer(invoice, payments):
    # Only count two identical imports of a *single full payment* as one.
    # A shared bank reference alone is not enough.
    if len(payments) != 2 or invoice.amount <= 0 or getattr(invoice, "is_revised", False):
        return False
    a, b = payments
    if not invoice.supplier_name or invoice.supplier_name.casefold() == "unknown supplier":
        return False
    for p in payments:
        raw = p.extra_json or {}
        if raw.get("reference_id", "").strip() != p.reference_id or not any(raw.get(k) == p.entry_date for k in
                ("date", "payment_date", "entry_date", "invoice_date", "order_date", "bill_date")):
            return False
        try:
            date.fromisoformat(p.entry_date)
        except (TypeError, ValueError):
            return False
        ref = (p.payment_ref or "").strip()
        if len(ref) < 6 or not any(i in "123456789" for i in ref) or not p.reference_id.strip():
            return False
        if not p.related_invoice_no or p.reference_id in (p.related_invoice_no, ref) or p.amount != invoice.amount:
            return False
        if p.supplier_name != invoice.supplier_name or p.is_partial or p.is_revised:
            return False
    return all(getattr(a, key) == getattr(b, key) for key in
               ("payment_ref", "reference_id", "entry_date", "related_invoice_no", "status"))


def active_rules(db, bid):
    return {row.supplier: row.id for row in db.query(Correction).filter_by(
        business_id=bid, state="active").all() if row.evaluation.get("version") == VERSION}


def replay():
    """Run the existing benchmark plus paired controls through the proposed filter."""
    suite = [_evaluate_single_case(case) for case in get_evaluation_cases()]
    inv = SimpleNamespace(amount=Decimal("100"), supplier_name="Control")
    values = dict(reference_id="P-100", payment_ref="UTR124500", supplier_name="Control",
                  related_invoice_no="INV-1", entry_date="2026-12-21", status="paid",
                  extra_json={"reference_id": "P-100", "date": "2026-12-21"},
                  is_partial=False, is_revised=False, amount=inv.amount)
    controls = [
        ("Repeated import", {}, True),
        ("Different UTR", {"payment_ref": "UTR124501"}, False),
        ("Different receipt", {"reference_id": "P-200"}, False),
        ("Different date", {"entry_date": "2026-12-22"}, False),
        ("Partial amount", {"amount": Decimal("70")}, False),
        ("Missing reference", {"payment_ref": None}, False),
        ("Different supplier", {"supplier_name": "Other"}, False),
        ("Unverified source", {"extra_json": {}}, False),
        ("Revised payment", {"is_revised": True}, False),
    ]
    tests = []
    for label, change, expected in controls:
        pair = [SimpleNamespace(**values), SimpleNamespace(**(values | change))]
        suppressed = same_transfer(inv, pair)
        tests.append({"label": label, "passed": suppressed == expected})
    failures = sum(not r["passed"] or not r["tool_ok"] for r in suite)
    return dict(version=VERSION, benchmark=len(suite), failures=failures, controls=tests,
                safe=len(suite) >= 105 and not failures and all(t["passed"] for t in tests))


def record(db, finding, reason, note):
    evidence = finding.evidence_json or {}
    eligible = (finding.category == "duplicate_payment" and reason == "repeated_import"
                and evidence.get("identical_transfer") is True)
    evaluation = replay() if eligible else {}
    evaluation.update(baseline=str(finding.difference_value),
                      alternative="0.00" if eligible else None)
    row = Correction(business_id=finding.business_id, supplier=finding.supplier,
                     invoice=finding.invoice_reference or "", category=finding.category,
                     trace_id=finding.investigation.trace_id or "", note=note, reason=reason,
                     evaluation=evaluation, state="pending" if evaluation.get("safe") else "recorded")
    db.add(row)
    db.flush()
    return row
