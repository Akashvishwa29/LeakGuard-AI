"""Document ingestion, classification, Apple Silicon Tesseract OCR, preprocessing & extraction.

Features:
- Explicit Apple Silicon path detection (`/opt/homebrew/bin/tesseract`)
- Image preprocessing (grayscale, autocontrast, sharpening, upscale) for accurate OCR
- Scanned PDF fallback (renders image-only pages to PNG and runs Tesseract OCR)
- Consent-gated Gemini Vision fallback when local OCR returns 0 records
- Strict extraction status: 0 extracted records -> 'needs_review' (never faked as processed)
"""
from __future__ import annotations

import io
import json
import re
import shutil
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

import pandas as pd
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from app.core.security import sanitize_untrusted_text, to_decimal
from app.services.gemini_client import GeminiFreeClient

DOC_TYPE_KEYWORDS: dict[str, list[str]] = {
    "purchase_order": ["purchase order", "po number", "po_no", "po-", "ordered_qty", "qty_ordered", "order date"],
    "grn": ["goods received", "grn", "delivery note", "delivered_qty", "received_qty", "qty_received", "challan"],
    "payment_statement": ["payment", "utr", "neft", "rtgs", "upi", "payment_ref", "paid_amount", "bank statement", "txn_ref"],
    "refund_record": ["refund", "return", "rma", "refund_amount", "refund_status", "reversal", "refund_received"],
    "credit_note": ["credit note", "cn-", "credit memo", "adjustment note"],
    "inventory_report": ["inventory", "stock", "warehouse", "physical_qty", "system_qty", "closing_stock"],
    "contract": ["agreement", "contract", "rate card", "agreed_price", "contract_rate", "valid_until", "price list"],
    "invoice": ["tax invoice", "invoice", "gstin", "billed_qty", "invoice_no", "inv-", "subtotal", "cgst", "sgst", "igst"],
}


def find_tesseract_binary() -> Optional[str]:
    for candidate in (
        "/opt/homebrew/bin/tesseract",
        "/usr/local/bin/tesseract",
        shutil.which("tesseract"),
    ):
        if candidate and Path(candidate).exists():
            return str(candidate)
    return None


def _preprocess_for_ocr(img: Image.Image) -> Image.Image:
    """Enhance image contrast, scale small text, and sharpen for Tesseract accuracy."""
    gray = img.convert("L")
    w, h = gray.size
    if w < 1400:
        scale = min(2.5, 1600.0 / max(1, w))
        gray = gray.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
    gray = ImageOps.autocontrast(gray, cutoff=1)
    gray = ImageEnhance.Contrast(gray).enhance(1.6)
    gray = gray.filter(ImageFilter.SHARPEN)
    return gray


def _run_tesseract(img: Image.Image) -> tuple[str, bool, str]:
    binary = find_tesseract_binary()
    if not binary:
        return (
            f"[OCR unavailable: Tesseract binary not found. Checked /opt/homebrew/bin/tesseract & PATH.]",
            False,
            "tesseract_not_installed",
        )
    try:
        import pytesseract

        pytesseract.pytesseract.tesseract_cmd = binary
        prepped = _preprocess_for_ocr(img)
        text = pytesseract.image_to_string(prepped, config="--psm 6")
        return text.strip(), True, f"tesseract ({binary})"
    except Exception as exc:
        return f"[OCR failed: {exc}]", False, "ocr_error"


def classify_document_text(filename: str, text: str) -> tuple[str, float]:
    """Deterministically classify a business document with confidence score."""
    haystack = f"{filename} {text[:4000]}".lower()
    fname = filename.lower()
    scores: dict[str, int] = {}
    for dtype, keywords in DOC_TYPE_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in haystack)
        if dtype == "grn" and ("grn" in fname or "delivery" in fname or "receipt" in fname):
            score += 3
        elif dtype == "purchase_order" and ("po" in fname or "purchase" in fname):
            score += 3
        elif dtype == "payment_statement" and ("pay" in fname or "bank" in fname or "utr" in fname):
            score += 3
        elif dtype == "refund_record" and ("refund" in fname or "return" in fname):
            score += 3
        elif dtype == "inventory_report" and ("inventory" in fname or "stock" in fname):
            score += 3
        elif dtype == "contract" and ("contract" in fname or "agreement" in fname or "rate" in fname):
            score += 3
        elif dtype == "credit_note" and "credit" in fname:
            score += 3
        elif dtype == "invoice" and ("invoice" in fname or "inv-" in fname or "bill" in fname):
            score += 3
        scores[dtype] = score

    best_type = max(scores, key=lambda k: scores[k])
    best_score = scores[best_type]
    if best_score == 0:
        return "unknown", 0.35
    conf = min(0.99, 0.58 + 0.08 * best_score)
    return best_type, round(conf, 2)


def _extract_pdf_text(file_path: Path) -> tuple[list[str], int, bool]:
    """Extract per-page text from PDF via PyMuPDF; automatically OCR image-only scanned pages."""
    import fitz  # pymupdf

    pages: list[str] = []
    used_ocr = False
    with fitz.open(str(file_path)) as doc:
        for page in doc:
            txt = (page.get_text("text") or "").strip()
            if len(txt) < 25:
                pix = page.get_pixmap(dpi=220)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                ocr_txt, ok, _ = _run_tesseract(img)
                if ok and ocr_txt:
                    txt = ocr_txt
                    used_ocr = True
            pages.append(txt)
        return pages, len(doc), used_ocr


def _normalize_col(col: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(col).strip().lower()).strip("_")


def _pick(row: dict[str, Any], *keys: str, default: Any = None) -> Any:
    for k in keys:
        if k in row and row[k] not in (None, "", "nan", "NaN"):
            val = row[k]
            if isinstance(val, float) and pd.isna(val):
                continue
            return val
    return default


def _parse_tabular_rows(df: pd.DataFrame, doc_type: str) -> list[dict[str, Any]]:
    df = df.copy()
    df.columns = [_normalize_col(c) for c in df.columns]
    records: list[dict[str, Any]] = []
    map_type = {
        "purchase_order": "po",
        "grn": "grn",
        "payment_statement": "payment",
        "refund_record": "refund",
        "credit_note": "credit_note",
        "inventory_report": "inventory",
        "contract": "contract",
        "invoice": "invoice",
    }

    for idx, raw_row in enumerate(df.to_dict(orient="records"), start=2):
        entry_type = _pick(raw_row, "entry_type", "record_type", "type", "doc_type")
        if not entry_type:
            entry_type = map_type.get(doc_type, "invoice")
        entry_type = str(entry_type).strip().lower()

        supplier = str(
            _pick(raw_row, "supplier", "supplier_name", "vendor", "vendor_name", "party_name", "party", default="Unknown Supplier")
        ).strip()
        invoice_no = _pick(raw_row, "invoice_number", "invoice_no", "related_invoice_no", "inv_no", "bill_no", "bill_number")
        po_no = _pick(raw_row, "po_number", "po_no", "related_po_no", "order_no", "purchase_order_no")
        sku = _pick(raw_row, "sku", "item_code", "product_code", "material_code")
        product = _pick(raw_row, "product_name", "product", "item_name", "item", "description")
        date_val = str(
            _pick(raw_row, "date", "invoice_date", "entry_date", "payment_date", "order_date", "bill_date", default="2026-12-01")
        ).strip()

        ordered_qty = _pick(raw_row, "ordered_qty", "po_qty", "qty_ordered")
        delivered_qty = _pick(raw_row, "delivered_qty", "received_qty", "qty_received", "physical_qty", "grn_qty", "final_received_qty")
        billed_qty = _pick(raw_row, "billed_qty", "quantity", "qty", "qty_billed", "system_qty")
        agreed_price = _pick(raw_row, "agreed_price", "contract_price", "contract_rate", "rate_card_price")
        actual_price = _pick(raw_row, "actual_billed_price", "unit_price", "billed_price", "billed_rate", "rate", "price")
        discount_amt = _pick(raw_row, "discount_amount", "discount", default=0)
        gst_rate = _pick(raw_row, "gst_rate", "tax_rate", default=0)
        gst_amt = _pick(raw_row, "gst_amount", "tax_amount", "tax", default=0)
        total_amt = _pick(raw_row, "total_amount", "amount", "invoice_amount", "paid_amount", "grand_total", "net_amount")
        payment_ref = _pick(raw_row, "payment_reference", "payment_ref", "utr", "utr_no", "txn_ref", "transaction_ref")
        payment_status = str(_pick(raw_row, "payment_status", "status", default="recorded")).strip()
        refund_amt = _pick(raw_row, "refund_amount", "approved_refund", default=None)
        refund_received = _pick(raw_row, "refund_received", "received_refund", "amount_received", default=None)

        if entry_type == "refund" and refund_amt is not None and refund_received is not None:
            pending = max(Decimal("0.00"), to_decimal(refund_amt) - to_decimal(refund_received))
            total_amt = pending
            refund_amt = pending

        ref_id = str(
            _pick(
                raw_row, "reference_id", "invoice_number", "invoice_no", "bill_no",
                "po_number", "po_no", "grn_no", "payment_ref", "utr",
                default=f"ROW-{idx}",
            )
        ).strip()
        if not invoice_no and entry_type in ("invoice", "refund", "credit_note"):
            invoice_no = ref_id

        notes = str(_pick(raw_row, "notes", "remarks", "comment", "narration", default="")).strip()
        is_revised = str(_pick(raw_row, "is_revised", default="false")).lower() in ("true", "1", "yes")
        is_partial = str(_pick(raw_row, "is_partial", default="false")).lower() in ("true", "1", "yes")
        gstin = _pick(raw_row, "supplier_gstin", "gstin")

        extra: dict[str, Any] = {}
        for k, v in raw_row.items():
            if isinstance(v, float) and pd.isna(v):
                continue
            extra[k] = str(v)
        if refund_received is not None:
            extra["refund_received"] = str(to_decimal(refund_received))
        if refund_amt is not None and entry_type == "refund":
            extra["approved_refund"] = str(to_decimal(_pick(raw_row, "approved_refund", "refund_amount")))

        records.append({
            "record_type": entry_type,
            "reference_id": ref_id,
            "supplier_name": supplier,
            "supplier_gstin": str(gstin) if gstin else None,
            "invoice_number": str(invoice_no) if invoice_no else None,
            "invoice_date": date_val,
            "po_number": str(po_no) if po_no else None,
            "product_name": str(product) if product else None,
            "sku": str(sku) if sku else None,
            "ordered_qty": to_decimal(ordered_qty) if ordered_qty is not None else None,
            "delivered_qty": to_decimal(delivered_qty) if delivered_qty is not None else None,
            "billed_qty": to_decimal(billed_qty) if billed_qty is not None else None,
            "agreed_price": to_decimal(agreed_price) if agreed_price is not None else None,
            "actual_billed_price": to_decimal(actual_price) if actual_price is not None else None,
            "discount_amount": to_decimal(discount_amt),
            "gst_rate": to_decimal(gst_rate),
            "gst_amount": to_decimal(gst_amt),
            "total_amount": to_decimal(total_amt) if total_amt is not None else None,
            "payment_reference": str(payment_ref) if payment_ref else None,
            "payment_status": payment_status,
            "refund_amount": to_decimal(refund_amt) if refund_amt is not None else None,
            "page_number": 1,
            "row_number": idx,
            "extraction_confidence": 0.96,
            "is_revised": is_revised,
            "is_partial": is_partial,
            "notes": notes,
            "extra_json": extra,
        })
    return records


def _extract_invoice_fields_from_text(text: str, page_number: int = 1, source_tag: str = "text_regex") -> list[dict[str, Any]]:
    """Extract structured invoice fields from PDF/OCR/TXT text supporting Indian currency."""
    inv_match = re.search(r"(?:invoice\s*(?:no|number|#)?[:\s]+)([A-Z0-9\-\/]+)", text, re.I)
    po_match = re.search(r"(?:po\s*(?:no|number|#)?[:\s]+)([A-Z0-9\-\/]+)", text, re.I)
    gstin_match = re.search(r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1})\b", text)
    date_match = re.search(r"(?:date[:\s]+)(\d{4}-\d{2}-\d{2}|\d{2}[\/\-]\d{2}[\/\-]\d{4})", text, re.I)
    # Match explicit Supplier/Vendor OR header "TAX INVOICE ... - <Name>"
    supplier_match = re.search(r"(?:supplier|vendor|from)[:\s]+([^\n]{3,80})", text, re.I)
    if not supplier_match:
        supplier_match = re.search(r"TAX\s+INVOICE[^-\n]*-\s*([^\n]{3,80})", text, re.I)
    total_match = re.search(
        r"(?:grand\s*total|total\s*amount|invoice\s*total|net\s*payable)[:\s₹INR]*([\d,]+\.?\d{0,2})",
        text, re.I,
    )
    gst_match = re.search(r"(?:gst|tax\s*amount)[:\s₹INR]*([\d,]+\.?\d{0,2})", text, re.I)
    pay_ref_match = re.search(r"(?:utr|payment\s*ref|ref\s*no)[:\s]+([A-Z0-9\-]+)", text, re.I)
    sku_match = re.search(r"(?:sku|item\s*code)[:\s]+([A-Z0-9\-]+)", text, re.I)
    item_match = re.search(r"(?:item|product|description)[:\s]+([^\n]{3,60})", text, re.I)
    qty_match = re.search(r"(?:qty|billed\s*qty|quantity)[:\.\s]+(\d+(?:\.\d+)?)", text, re.I)
    rate_match = re.search(r"(?:unit\s*price|rate)[:\s₹INR]*([\d,]+\.?\d{0,2})", text, re.I)

    if not (inv_match or total_match):
        return []

    inv_no = inv_match.group(1).strip() if inv_match else f"DOC-P{page_number}"
    total_val = to_decimal(total_match.group(1)) if total_match else Decimal("0.00")
    gst_val = to_decimal(gst_match.group(1)) if gst_match else Decimal("0.00")
    qty_val = to_decimal(qty_match.group(1)) if qty_match else Decimal("1.00")
    rate_val = to_decimal(rate_match.group(1)) if rate_match else total_val

    return [{
        "record_type": "invoice",
        "reference_id": inv_no,
        "supplier_name": supplier_match.group(1).strip() if supplier_match else "Parsed Supplier",
        "supplier_gstin": gstin_match.group(1) if gstin_match else None,
        "invoice_number": inv_no,
        "invoice_date": date_match.group(1) if date_match else "2026-12-01",
        "po_number": po_match.group(1).strip() if po_match else None,
        "product_name": item_match.group(1).strip() if item_match else None,
        "sku": sku_match.group(1).strip() if sku_match else None,
        "ordered_qty": None,
        "delivered_qty": None,
        "billed_qty": qty_val,
        "agreed_price": None,
        "actual_billed_price": rate_val,
        "discount_amount": Decimal("0.00"),
        "gst_rate": Decimal("0.00"),
        "gst_amount": gst_val,
        "total_amount": total_val,
        "payment_reference": pay_ref_match.group(1).strip() if pay_ref_match else None,
        "payment_status": "recorded",
        "refund_amount": None,
        "page_number": page_number,
        "row_number": 1,
        "extraction_confidence": 0.88 if (inv_match and total_match and supplier_match) else 0.58,
        "is_revised": "revised" in text.lower(),
        "is_partial": "partial" in text.lower(),
        "notes": "",
        "extra_json": {"source": source_tag},
    }]


def process_uploaded_document(
    file_path: Path,
    filename: str,
    raw_bytes: bytes,
    allow_external_ai: bool = False,
) -> dict[str, Any]:
    """Process any supported file with real OCR, preprocessing & optional Gemini Vision fallback."""
    ext = Path(filename).suffix.lower()
    page_count = 1
    row_count = 0
    raw_text = ""
    records: list[dict[str, Any]] = []
    meta: dict[str, Any] = {"extension": ext, "extraction_engine": "local_deterministic"}

    if ext == ".csv":
        df = pd.read_csv(io.BytesIO(raw_bytes))
        row_count = len(df)
        raw_text = df.head(40).to_csv(index=False)
        doc_type, conf = classify_document_text(filename, raw_text)
        records = _parse_tabular_rows(df, doc_type)
    elif ext in (".xlsx", ".xls"):
        xls = pd.ExcelFile(io.BytesIO(raw_bytes))
        meta["sheets"] = xls.sheet_names
        all_rows: list[dict[str, Any]] = []
        preview_parts: list[str] = []
        for s_idx, sheet in enumerate(xls.sheet_names, start=1):
            df = xls.parse(sheet)
            sheet_csv = df.head(20).to_csv(index=False)
            preview_parts.append(f"--- Sheet: {sheet} ---\n" + sheet_csv)
            row_count += len(df)
            sheet_type, _ = classify_document_text(f"{filename} {sheet}", sheet_csv)
            parsed = _parse_tabular_rows(df, sheet_type)
            for p in parsed:
                p["page_number"] = s_idx
            all_rows.extend(parsed)
        raw_text = "\n".join(preview_parts)
        page_count = len(xls.sheet_names)
        doc_type, conf = classify_document_text(filename, raw_text)
        records = all_rows
    elif ext == ".pdf":
        pages, page_count, used_ocr = _extract_pdf_text(file_path)
        meta["used_ocr"] = used_ocr
        if used_ocr:
            meta["extraction_engine"] = "pymupdf_plus_tesseract_ocr"
        raw_text = "\n\n".join(f"[Page {i}]\n{p}" for i, p in enumerate(pages, start=1))
        doc_type, conf = classify_document_text(filename, raw_text)
        for i, ptext in enumerate(pages, start=1):
            clean_page, _ = sanitize_untrusted_text(ptext)
            records.extend(_extract_invoice_fields_from_text(clean_page, page_number=i, source_tag="pdf_ocr" if used_ocr else "pdf_text"))
    elif ext in (".png", ".jpg", ".jpeg"):
        img = Image.open(file_path)
        ocr_text, ocr_ok, ocr_engine = _run_tesseract(img)
        raw_text = ocr_text
        meta["ocr_ok"] = ocr_ok
        meta["ocr_engine"] = ocr_engine
        meta["extraction_engine"] = "tesseract_ocr" if ocr_ok else "ocr_unavailable"
        doc_type, conf = classify_document_text(filename, raw_text)
        if ocr_ok:
            clean_text, _ = sanitize_untrusted_text(raw_text)
            records = _extract_invoice_fields_from_text(clean_text, page_number=1, source_tag="tesseract_ocr")

        # Consent-gated Gemini Vision fallback if local OCR fails or extracts 0 records
        if allow_external_ai and not records:
            gemini = GeminiFreeClient()
            if gemini.configured:
                mime = "image/jpeg" if ext in (".jpg", ".jpeg") else "image/png"
                vis = gemini.extract_from_image(raw_bytes, mime_type=mime)
                if vis and (vis.get("invoice_number") or vis.get("total_amount")):
                    qty_d = to_decimal(vis.get("billed_qty"), default="1.00")
                    rate_d = to_decimal(vis.get("actual_billed_price"), default="0.00")
                    tot_d = to_decimal(vis.get("total_amount"), default="0.00")
                    clean_note, note_flags = sanitize_untrusted_text(str(vis.get("notes") or ""))
                    records = [{
                        "record_type": "invoice",
                        "reference_id": str(vis.get("invoice_number") or "VISION-01"),
                        "supplier_name": str(vis.get("supplier_name") or "Vision Extracted Supplier"),
                        "supplier_gstin": None,
                        "invoice_number": str(vis.get("invoice_number") or "VISION-01"),
                        "invoice_date": str(vis.get("invoice_date") or "2026-12-01"),
                        "po_number": str(vis["po_number"]) if vis.get("po_number") else None,
                        "product_name": str(vis["product_name"]) if vis.get("product_name") else None,
                        "sku": str(vis["sku"]) if vis.get("sku") else None,
                        "ordered_qty": None,
                        "delivered_qty": None,
                        "billed_qty": qty_d,
                        "agreed_price": None,
                        "actual_billed_price": rate_d,
                        "discount_amount": Decimal("0.00"),
                        "gst_rate": Decimal("0.00"),
                        "gst_amount": to_decimal(vis.get("gst_amount"), default="0.00"),
                        "total_amount": tot_d,
                        "payment_reference": str(vis["payment_reference"]) if vis.get("payment_reference") else None,
                        "payment_status": "recorded",
                        "refund_amount": None,
                        "page_number": 1,
                        "row_number": 1,
                        "extraction_confidence": 0.9,
                        "is_revised": False,
                        "is_partial": False,
                        "notes": clean_note,
                        "extra_json": {"source": "gemini_vision_fallback", "injection_flags": note_flags},
                    }]
                    doc_type = "invoice"
                    conf = 0.9
                    meta["extraction_engine"] = "gemini_vision_fallback"
    elif ext == ".json":
        parsed_json = json.loads(raw_bytes.decode("utf-8", errors="ignore"))
        raw_text = json.dumps(parsed_json, indent=2)[:8000]
        doc_type, conf = classify_document_text(filename, raw_text)
        if isinstance(parsed_json, list):
            df = pd.DataFrame(parsed_json)
            row_count = len(df)
            records = _parse_tabular_rows(df, doc_type)
        elif isinstance(parsed_json, dict):
            df = pd.DataFrame([parsed_json])
            row_count = 1
            records = _parse_tabular_rows(df, doc_type)
    else:  # .txt
        raw_text = raw_bytes.decode("utf-8", errors="ignore")
        doc_type, conf = classify_document_text(filename, raw_text)
        clean_text, _ = sanitize_untrusted_text(raw_text)
        records = _extract_invoice_fields_from_text(clean_text, page_number=1)

    sanitized_preview, injection_flags = sanitize_untrusted_text(raw_text[:8000])
    for rec in records:
        if rec.get("notes"):
            clean_note, note_flags = sanitize_untrusted_text(str(rec["notes"]))
            rec["notes"] = clean_note
            injection_flags.extend(note_flags)

    unique_flags = sorted(set(injection_flags))
    return {
        "doc_type": doc_type,
        "classification_confidence": conf,
        "page_count": page_count,
        "row_count": row_count,
        "raw_text_preview": sanitized_preview,
        "injection_detected": bool(unique_flags),
        "injection_flags": unique_flags,
        "meta_json": meta,
        "records": records,
    }
