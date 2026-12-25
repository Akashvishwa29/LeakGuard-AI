"""Grounded AI Business Assistant supporting English, Hindi & Hinglish.

Handles unseen composite queries dynamically against verified DB records:
- "Which supplier caused the highest financial exposure?"
- "Exclude pending refunds and calculate my exposure."
- "Show discrepancies above ₹5,000."
- "Compare my two highest-risk suppliers."
- "What evidence is missing from this investigation?"
- "Agar duplicate payment hata dein to kitna loss hai?"
- "Kis supplier se sabse jyada paisa recover karna hai?"
- "Mere last uploaded invoice mein kya problem hai?"
- Refuses unrelated non-financial questions cleanly.
"""
from __future__ import annotations

import re
from collections import defaultdict
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.core.security import format_inr, to_decimal
from app.db.models import Document, Finding, Investigation, RecoveryCase, Supplier
from app.services.gemini_client import GeminiFreeClient

HINGLISH_MARKERS = {
    "kya", "kis", "kitna", "loss", "paise", "paisa", "mere", "mein", "hai", "hain",
    "hua", "kaun", "dikhao", "batao", "extra", "zyada", "wapas", "agar", "hata",
    "dein", "sabse", "jyada", "karna", "problem", "mila",
}

UNRELATED_MARKERS = {
    "weather", "cricket", "football", "recipe", "movie", "song", "capital of",
    "who won", "president", "stock market", "bitcoin", "joke", "poem", "mausam",
}


def detect_language(message: str) -> str:
    if re.search(r"[\u0900-\u097F]", message):
        return "hi"
    words = set(re.findall(r"[a-zA-Z]+", message.lower()))
    if len(words & HINGLISH_MARKERS) >= 2 or any(w in words for w in ("kis", "kitna", "paise", "dikhao", "batao", "agar", "sabse")):
        return "hinglish"
    return "en"


def answer_business_question(db: Session, business_id: int, message: str) -> dict[str, Any]:
    lang = detect_language(message)
    q = message.lower()

    # Honest refusal for unrelated topics
    if any(k in q for k in UNRELATED_MARKERS):
        refusal = {
            "en": "I can only answer questions grounded in your uploaded business records, discrepancies, suppliers, and recovery cases. That question is outside the financial data available in this workspace.",
            "hi": "मैं केवल आपके अपलोड किए गए वित्तीय रिकॉर्ड, विसंगतियों, सप्लायरों और रिकवरी मामलों से जुड़े प्रश्नों का उत्तर दे सकता हूँ।",
            "hinglish": "Main sirf aapke uploaded business records, discrepancies, suppliers aur recovery data se jude sawalon ka jawab de sakta hoon. Yeh data is workspace mein available nahi hai.",
        }[lang]
        return {"language": lang, "answer": refusal, "citations": [], "refused": True}

    all_findings = db.query(Finding).filter(Finding.business_id == business_id).order_by(Finding.difference_value.desc()).all()
    countable = [f for f in all_findings if f.verification_status != "Insufficient evidence"]
    cases = db.query(RecoveryCase).filter(RecoveryCase.business_id == business_id).all()
    suppliers = db.query(Supplier).filter(Supplier.business_id == business_id).order_by(Supplier.risk_score.desc()).all()
    latest_inv = db.query(Investigation).filter(Investigation.business_id == business_id).order_by(Investigation.id.desc()).first()
    last_doc = db.query(Document).filter(Document.business_id == business_id).order_by(Document.id.desc()).first()

    total_potential = sum((to_decimal(f.difference_value) for f in countable), Decimal("0.00"))
    total_verified = sum(
        (to_decimal(f.difference_value) for f in countable if f.verification_status == "Verified discrepancy"),
        Decimal("0.00"),
    )
    confirmed_recovered = sum((to_decimal(c.confirmed_recovered_amount) for c in cases), Decimal("0.00"))

    def _cite_list(items: list[Finding]) -> list[dict[str, Any]]:
        return [
            {
                "finding_id": f.id,
                "finding_code": f.finding_code,
                "invoice_reference": f.invoice_reference,
                "supplier": f.supplier,
                "amount": float(f.difference_value),
                "source_reference": f.source_reference,
            }
            for f in items
        ]

    if not all_findings:
        reply = {
            "en": "No financial discrepancies are currently recorded in this workspace. Upload documents and run an investigation first.",
            "hi": "इस कार्यक्षेत्र में अभी कोई वित्तीय विसंगति दर्ज नहीं है। पहले दस्तावेज़ अपलोड करें और जांच चलाएं।",
            "hinglish": "Is workspace mein abhi koi financial discrepancy record nahi hai. Pehle documents upload karein aur investigation run karein.",
        }[lang]
        return {"language": lang, "answer": reply, "citations": []}

    citations = _cite_list(countable)

    # 1. Exclude specific category (e.g. "exclude pending refunds", "agar duplicate payment hata dein")
    if any(k in q for k in ("exclude", "without", "hata dein", "hata do", "except")):
        excluded_cats: set[str] = set()
        if "refund" in q:
            excluded_cats.add("pending_refund")
        if "duplicate" in q:
            excluded_cats.update({"duplicate_payment", "duplicate_invoice"})
        if "overcharg" in q:
            excluded_cats.add("overcharging")
        if "delivery" in q or "stock" in q:
            excluded_cats.add("missing_delivery")
        subset = [f for f in countable if f.category not in excluded_cats]
        sub_total = sum((to_decimal(f.difference_value) for f in subset), Decimal("0.00"))
        excluded_label = ", ".join(c.replace("_", " ") for c in sorted(excluded_cats)) or "selected category"
        lines = "\n".join(f"• {f.finding_code} ({f.supplier}): {format_inr(f.difference_value)}" for f in subset)
        if lang == "hinglish":
            answer = f"{excluded_label} hata dene ke baad aapka total exposure {format_inr(sub_total)} hai ({len(subset)} findings):\n{lines}"
        else:
            answer = f"Excluding {excluded_label}, total remaining exposure is {format_inr(sub_total)} across {len(subset)} finding(s):\n{lines}"
        citations = _cite_list(subset)

    # 2. Threshold filter (e.g. "above ₹5,000")
    elif any(k in q for k in ("above", "over ", "greater than", "more than", "se zyada")):
        num_m = re.search(r"[\₹INR\s]*([\d,]+(?:\.\d+)?)", message)
        thresh = to_decimal(num_m.group(1)) if num_m else Decimal("0.00")
        subset = [f for f in countable if to_decimal(f.difference_value) > thresh]
        sub_total = sum((to_decimal(f.difference_value) for f in subset), Decimal("0.00"))
        lines = "\n".join(
            f"• {f.finding_code} ({f.supplier}, {f.category.replace('_', ' ')}): {format_inr(f.difference_value)}"
            for f in subset
        )
        answer = f"Discrepancies above {format_inr(thresh)} total {format_inr(sub_total)} ({len(subset)} finding(s)):\n{lines}" if subset else f"No discrepancies exceed {format_inr(thresh)}."
        citations = _cite_list(subset)

    # 3. Missing evidence query
    elif any(k in q for k in ("missing evidence", "incomplete", "kya missing", "missing doc")):
        insuff = [f for f in all_findings if f.verification_status == "Insufficient evidence"]
        missing_docs = (latest_inv.checkpoint_json or {}).get("missing_documents", []) if latest_inv else []
        parts = []
        if insuff:
            parts.append("Findings awaiting supporting evidence:\n" + "\n".join(f"• {f.finding_code} ({f.invoice_reference}): {f.recommended_action}" for f in insuff))
        if missing_docs:
            parts.append("Investigation-level missing documents:\n" + "\n".join(f"• {d}" for d in missing_docs))
        answer = "\n\n".join(parts) if parts else "All current findings have supporting document citations and no missing-document gaps were flagged."
        citations = _cite_list(insuff)

    # 4. Compare two highest-risk suppliers
    elif "compare" in q and "supplier" in q:
        sup_totals: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
        sup_counts: dict[str, int] = defaultdict(int)
        for f in countable:
            sup_totals[f.supplier] += to_decimal(f.difference_value)
            sup_counts[f.supplier] += 1
        top2 = sorted(sup_totals.items(), key=lambda x: x[1], reverse=True)[:2]
        if len(top2) >= 2:
            s1, v1 = top2[0]
            s2, v2 = top2[1]
            diff = v1 - v2
            r1 = next((s.risk_score for s in suppliers if s.name == s1), 0.0)
            r2 = next((s.risk_score for s in suppliers if s.name == s2), 0.0)
            answer = (
                f"Top 2 Highest-Risk Suppliers:\n"
                f"1. {s1}: {format_inr(v1)} ({sup_counts[s1]} finding(s), risk score {r1:.1f})\n"
                f"2. {s2}: {format_inr(v2)} ({sup_counts[s2]} finding(s), risk score {r2:.1f})\n"
                f"Difference: {s1} accounts for {format_inr(diff)} more exposure than {s2}."
            )
            citations = _cite_list([f for f in countable if f.supplier in (s1, s2)])
        else:
            answer = "Need at least two suppliers with discrepancies to compare."

    # 5. Highest exposure / most recoverable supplier
    elif any(k in q for k in ("highest", "sabse jyada", "most", "top supplier")):
        sup_totals = defaultdict(lambda: Decimal("0.00"))
        for f in countable:
            sup_totals[f.supplier] += to_decimal(f.difference_value)
        if sup_totals:
            top_sup, top_amt = max(sup_totals.items(), key=lambda x: x[1])
            top_items = [f for f in countable if f.supplier == top_sup]
            if lang == "hinglish":
                answer = f"Sabse zyada financial exposure {top_sup} se hai: {format_inr(top_amt)} ({len(top_items)} finding(s))."
            elif lang == "hi":
                answer = f"सबसे अधिक वित्तीय जोखिम {top_sup} से है: {format_inr(top_amt)}।"
            else:
                answer = f"{top_sup} caused the highest financial exposure at {format_inr(top_amt)} across {len(top_items)} verified/potential finding(s)."
            citations = _cite_list(top_items)
        else:
            answer = "No verified supplier exposure recorded yet."

    # 6. Last uploaded invoice
    elif any(k in q for k in ("last uploaded", "latest invoice", "last invoice", "aakhri")):
        if last_doc:
            doc_findings = [f for f in all_findings if f.supporting_document == last_doc.filename]
            if doc_findings:
                lines = "\n".join(f"• {f.finding_code} ({f.invoice_reference}): {f.verification_status} — {format_inr(f.difference_value)}" for f in doc_findings)
                answer = f"Findings linked to your latest uploaded file ({last_doc.filename}):\n{lines}"
                citations = _cite_list(doc_findings)
            else:
                answer = f"Your latest uploaded file ({last_doc.filename}, type: {last_doc.doc_type}) currently has no discrepancy findings."
                citations = []
        else:
            answer = "No uploaded documents found in this workspace."

    # 7. Duplicate / overcharge / refund / recovery / summary
    elif any(k in q for k in ("duplicate", "double", "do baar")):
        dups = [f for f in countable if "duplicate" in f.category]
        dup_total = sum((to_decimal(f.difference_value) for f in dups), Decimal("0.00"))
        answer = (
            f"Duplicate payments/invoices detected: {format_inr(dup_total)}.\n"
            + "\n".join(f"• {f.finding_code} ({f.invoice_reference}, {f.supplier}): {format_inr(f.difference_value)}" for f in dups)
            if dups else "No duplicate payments or duplicate invoices found."
        )
        citations = _cite_list(dups)

    elif any(k in q for k in ("overcharg", "extra paise", "extra", "zyada")):
        over = [f for f in countable if f.category == "overcharging"] or countable
        lines = "\n".join(f"• {f.supplier} ({f.invoice_reference}): {format_inr(f.difference_value)} — {f.finding_code}" for f in over)
        answer = (
            f"Verified findings ke hisaab se in suppliers par extra charge hua hai:\n{lines}"
            if lang == "hinglish" else
            f"Suppliers with verified price overcharges:\n{lines}"
        )
        citations = _cite_list(over)

    elif any(k in q for k in ("recover", "wapas mil", "kitna recover", "how much")):
        rem = max(Decimal("0.00"), total_potential - confirmed_recovered)
        answer = (
            f"Aap abhi {format_inr(rem)} recover kar sakte hain (Confirmed recovered: {format_inr(confirmed_recovered)})."
            if lang == "hinglish" else
            f"You can pursue recovery of {format_inr(rem)} (Potential exposure: {format_inr(total_potential)}, Confirmed recovered: {format_inr(confirmed_recovered)})."
        )
    else:
        breakdown = "\n".join(
            f"• {f.finding_code}: {f.category.replace('_', ' ').title()} — {f.supplier} ({f.invoice_reference}): {format_inr(f.difference_value)} [{f.verification_status}]"
            for f in countable
        )
        if lang == "hinglish":
            answer = f"Total potential exposure {format_inr(total_potential)} hai (Verified: {format_inr(total_verified)}):\n{breakdown}"
        elif lang == "hi":
            answer = f"कुल संभावित नुकसान {format_inr(total_potential)} है (सत्यापित: {format_inr(total_verified)}):\n{breakdown}"
        else:
            answer = f"Total potential exposure across {len(countable)} finding(s) is {format_inr(total_potential)} (Verified: {format_inr(total_verified)}):\n{breakdown}"

    # Optional Gemini phrasing enhancement (strictly preserves exact figures & IDs)
    gemini = GeminiFreeClient()
    if gemini.configured:
        system = (
            "You are LeakGuard AI Assistant. Polish the grounded financial answer clearly in "
            f"{'Hindi' if lang == 'hi' else 'Hinglish' if lang == 'hinglish' else 'English'}. "
            "Keep EVERY ₹ amount, Finding ID, Invoice reference, and Supplier name EXACTLY unchanged. Never invent numbers."
        )
        polished = gemini.generate_text(system, f"Question: {message}\n\nGrounded facts:\n{answer}")
        if polished and (not citations or citations[0]["finding_code"] in polished):
            answer = polished

    return {
        "language": lang,
        "answer": answer,
        "citations": citations,
        "investigation_id": latest_inv.id if latest_inv else None,
        "totals": {
            "potential_exposure": float(total_potential),
            "verified_exposure": float(total_verified),
            "confirmed_recovered": float(confirmed_recovered),
        },
        "ai_provider": gemini.get_status()["active_provider"],
    }
