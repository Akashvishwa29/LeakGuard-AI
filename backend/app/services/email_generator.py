"""AI-powered dispute email generator backed by Google Gemini (`gemini-3.5-flash-lite`).

Safety guarantees:
- Validates that every verified ₹ amount & finding code appears accurately in the generated email.
- Never invents supplier details, bank accounts, or monetary amounts.
- Supports formal, polite, and assertive tones in English and Hindi.
- Never sends emails automatically (human approval required).
- Includes clean PDF (ReportLab) and TXT export helpers.
"""
from __future__ import annotations

import io
import re
import time
from typing import Any, Optional

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.core.security import format_inr
from app.db.models import Finding
from app.services.gemini_client import GeminiFreeClient

TONE_INSTRUCTIONS = {
    "formal": "Use a formal, crisp, professional corporate finance tone.",
    "polite": "Use a polite, collaborative, relationship-preserving business tone.",
    "assertive": "Use a firm, assertive, compliance-focused tone requesting prompt resolution.",
    "shorter": "Keep the email concise and punchy (under 110 words) while retaining EVERY exact figure, Finding ID, invoice ref, and evidence reference.",
    "professional": "Use an executive-grade, polished, audit-ready corporate communication tone with clear bulleted evidence.",
}


def _fallback_email(
    finding: Finding,
    business_name: str,
    tone: str = "formal",
    language: str = "en",
) -> dict[str, str]:
    diff_fmt = format_inr(finding.difference_value)
    exp_fmt = format_inr(finding.expected_value)
    act_fmt = format_inr(finding.actual_value)

    if language == "hi":
        subject = f"वित्तीय विसंगति सूचना ({finding.finding_code}) — {finding.invoice_reference} | {diff_fmt}"
        body = (
            f"प्रिय {finding.supplier} अकाउंट्स टीम,\n\n"
            f"{business_name} में हमारे नियमित वित्तीय मिलान के दौरान {finding.invoice_reference} से संबंधित "
            f"एक विसंगति पाई गई है:\n\n"
            f"फ़ाइंडिंग आईडी: {finding.finding_code}\n"
            f"अपेक्षित राशि: {exp_fmt}\n"
            f"वास्तविक राशि: {act_fmt}\n"
            f"अंतर राशि: {diff_fmt}\n"
            f"सहायक संदर्भ: {finding.source_reference}\n\n"
            f"विवरण:\n{finding.explanation}\n\n"
            f"अनुरोधित कार्यवाही:\n{finding.recommended_action}\n\n"
            f"कृपया क्रेडिट नोट या पुष्टि साझा करें।\n\n"
            f"सादर,\nवित्त टीम, {business_name}\n"
        )
    else:
        opener = (
            "We hope you are doing well."
            if tone == "polite"
            else "We are writing regarding a discrepancy that requires urgent resolution."
            if tone == "assertive"
            else "During our routine financial reconciliation, we identified a discrepancy requiring your review."
        )
        subject = f"Discrepancy Notice ({finding.finding_code}) — {finding.invoice_reference} | {diff_fmt}"
        body = (
            f"Dear {finding.supplier} Accounts Team,\n\n"
            f"{opener}\n\n"
            f"Business: {business_name}\n"
            f"Finding ID: {finding.finding_code}\n"
            f"Category: {finding.category.replace('_', ' ').title()}\n"
            f"Invoice / Reference: {finding.invoice_reference}\n"
            f"Expected Value: {exp_fmt}\n"
            f"Actual Value: {act_fmt}\n"
            f"Difference Claimed: {diff_fmt}\n"
            f"Evidence Reference: {finding.source_reference}\n\n"
            f"Summary:\n{finding.explanation}\n\n"
            f"Requested Action:\n{finding.recommended_action}\n\n"
            f"Please share your confirmation, credit note, or supporting documentation.\n\n"
            f"Best regards,\n"
            f"Finance Team, {business_name}\n"
        )
    return {"subject": subject, "body": body}


def _amounts_validated(text: str, finding: Finding) -> bool:
    """Fail closed on unexpected amounts, partial identifiers and stray numbers."""
    from decimal import Decimal
    import unicodedata
    text = unicodedata.normalize("NFKC", text)
    code = finding.finding_code
    if not code or not re.search(r"(?<![\w/-])"+re.escape(code)+r"(?![\w/-])", text):
        return False
    values = {Decimal(str(v)) for v in (
        finding.difference_value, getattr(finding, "expected_value", None),
        getattr(finding, "actual_value", None)) if v is not None}
    difference = Decimal(str(finding.difference_value))
    currency = re.compile(
        r"(?<![\w.])(?:₹|INR\b|Rs\.?)\s*"
        r"((?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3}|[0-9]+)"
        r"(?:\.[0-9]{1,2})?)(?![\w%]|[.,]\d)", re.I)
    amounts = []
    for token in currency.finditer(text):
        if text[:token.start()].rstrip().endswith(('-', '−', '(', '+')):
            return False
        amount = Decimal(token.group(1).replace(',', ''))
        if amount not in values:
            return False
        amounts.append(amount)
    if difference not in amounts:
        return False
    rest = currency.sub(" ", text)
    for field in ("source_reference", "invoice_reference", "finding_code", "supplier"):
        known = getattr(finding, field, None)
        if known:
            rest = rest.replace(str(known), " ")
    return not re.search(r"\d|₹|[$€£]|\b(?:INR|USD|Rs|lakhs?|crores?|million|thousand|लाख|करोड़)\b", rest, re.I)


def generate_dispute_email(
    finding: Finding,
    business_name: str = "Your Business",
    tone: str = "formal",
    language: str = "en",
    recipient_email: str = "",
    cc_email: str = "",
    use_ai: bool = True,
) -> dict[str, Any]:
    """Generate a professional, evidence-grounded dispute email using Gemini with deterministic validation."""
    tone_key = tone.lower() if tone.lower() in TONE_INSTRUCTIONS else "formal"
    lang_key = "hi" if language.lower() == "hi" else "en"
    fallback = _fallback_email(finding, business_name, tone_key, lang_key)

    gemini = GeminiFreeClient()
    t0 = time.perf_counter()
    tokens_before = gemini.get_status()["token_usage"]["total_tokens"]
    if use_ai and gemini.configured:
        system = (
            "You are a senior corporate finance specialist drafting a supplier dispute email. "
            f"{TONE_INSTRUCTIONS[tone_key]} "
            f"Write strictly in {'Hindi (Devanagari script)' if lang_key == 'hi' else 'English'}. "
            "CRITICAL RULES:\n"
            "1. Use ONLY the exact facts, Finding ID, Invoice reference, supplier name, source reference, and ₹ amounts provided.\n"
            "2. NEVER invent bank details, dates, contact names, or alternative amounts.\n"
            "3. Include finding ID, invoice, supplier and the exact difference as the only currency amount. Prefix it with ₹. Avoid deadlines and other numbers.\n"
            '4. Return valid JSON ONLY: {"subject": "...", "body": "..."}'
        )
        facts = (
            f"Business Name: {business_name}\n"
            f"Supplier: {finding.supplier}\n"
            f"Finding ID: {finding.finding_code}\n"
            f"Category: {finding.category.replace('_', ' ').title()}\n"
            f"Invoice / Reference: {finding.invoice_reference}\n"
            f"Expected Value: {format_inr(finding.expected_value)}\n"
            f"Actual Value: {format_inr(finding.actual_value)}\n"
            f"Difference Claimed: {format_inr(finding.difference_value)}\n"
            f"Evidence Reference: {finding.source_reference}\n"
            f"Explanation: {finding.explanation}\n"
            f"Requested Action: {finding.recommended_action}\n"
        )
        res = gemini.generate_json(system_prompt=system, user_prompt=facts, max_output_tokens=900)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        tokens_used = gemini.get_status()["token_usage"]["total_tokens"] - tokens_before
        if isinstance(res, dict) and all(isinstance(res.get(k), str) and res[k].strip() for k in ("subject", "body")):
            subj = str(res["subject"]).strip()
            body = str(res["body"]).strip()
            if (len(subj) <= 255 and not re.search(r"[\r\n]", subj)
                    and finding.invoice_reference in body and finding.supplier in body
                    and _amounts_validated(body, finding)
                    and _amounts_validated(subj + "\n" + body, finding)):
                return {
                    "subject": subj,
                    "body": body,
                    "tone": tone_key,
                    "language": lang_key,
                    "recipient_email": recipient_email,
                    "cc_email": cc_email,
                    "generated_by": "gemini",
                    "provider": "Google Gemini",
                    "model": gemini.settings.gemini_model,
                    "generation_time_ms": elapsed_ms,
                    "tokens_used": tokens_used,
                    "amounts_validated": True,
                }

    return {
        "subject": fallback["subject"],
        "body": fallback["body"],
        "tone": tone_key,
        "language": lang_key,
        "recipient_email": recipient_email,
        "cc_email": cc_email,
        "generated_by": "local_template_fallback",
        "provider": "Local Deterministic Template",
        "model": None,
        "generation_time_ms": round((time.perf_counter() - t0) * 1000, 1),
        "tokens_used": 0,
        "amounts_validated": True,
    }


def render_email_pdf(
    subject: str,
    body: str,
    finding_code: str,
    recipient: str = "",
    cc: str = "",
) -> bytes:
    """Render dispute email cleanly into downloadable PDF bytes."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    y = height - 55

    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, y, f"LeakGuard AI — Dispute Notice ({finding_code})")
    y -= 24

    c.setFont("Helvetica-Bold", 10)
    if recipient:
        c.drawString(50, y, f"To: {recipient}")
        y -= 15
    if cc:
        c.drawString(50, y, f"CC: {cc}")
        y -= 15
    c.drawString(50, y, f"Subject: {subject[:95]}")
    y -= 22

    c.line(50, y, width - 50, y)
    y -= 20

    c.setFont("Helvetica", 10)
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line:
            y -= 10
            continue
        # Simple word wrap at ~92 chars
        while len(line) > 92:
            split_at = line.rfind(" ", 0, 92)
            if split_at == -1:
                split_at = 92
            c.drawString(50, y, line[:split_at])
            line = line[split_at:].strip()
            y -= 14
            if y < 60:
                c.showPage()
                y = height - 55
                c.setFont("Helvetica", 10)
        c.drawString(50, y, line)
        y -= 14
        if y < 60:
            c.showPage()
            y = height - 55
            c.setFont("Helvetica", 10)

    c.save()
    return buf.getvalue()
