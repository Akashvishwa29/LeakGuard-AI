"""Generate realistic BharatMart Retail Pvt. Ltd. demo dataset & downloadable documents.

Contains 36+ realistic Indian SMB transactions across CSV, Excel, and PDF documents.
Independently verifiable discrepancies (calculated dynamically by the agent — NEVER hardcoded):
  1. Duplicate payment:         ₹12,500.00  (Apex Wholesale Distributors, INV-2026-101)
  2. Missing delivered stock:   ₹ 8,400.00  (Kaveri Electronics LLP, INV-2026-104, 12 units x ₹700)
  3. Supplier overcharging:     ₹ 4,200.00  (Narmada Packaging Co., INV-2026-107, ₹35 vs ₹28 x 600 units)
  4. Pending refund:            ₹ 6,000.00  (Shakti Home Appliances, RFD-2026-009, approved 42 days ago)
  TOTAL POTENTIAL EXPOSURE:     ₹31,100.00

Includes legitimate similar transactions to prove false-positive prevention:
  - Repeated recurring order (INV-2026-102 & INV-2026-103) with distinct POs & invoices
  - Legitimate split payment (₹10,000 + ₹14,000 = ₹24,000 exact)
  - Legitimate partial delivery (ordered 50, delivered 35, billed 35 — ₹0 overbilling!)
  - Revised invoice superseding cancelled original (not double-counted)
  - Small ₹0.40 GST rounding within tolerance
"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import pandas as pd
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.core.config import get_settings


def build_bharatmart_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = [
        # --- Supplier Contracts (Agreed Rate Card) ---
        {
            "entry_type": "contract", "reference_id": "CNT-APEX-26", "supplier_name": "Apex Wholesale Distributors",
            "entry_date": "2026-04-01", "sku": "SKU-RICE-5KG", "product_name": "Basmati Rice 5kg Pack",
            "quantity": 0, "unit_price": 500, "discount_amount": 0, "gst_rate": 0, "gst_amount": 0, "amount": 500,
            "status": "active", "notes": "Annual wholesale rate valid till 2027-03-31",
        },
        {
            "entry_type": "contract", "reference_id": "CNT-KAVERI-26", "supplier_name": "Kaveri Electronics LLP",
            "entry_date": "2026-04-01", "sku": "SKU-LED-18W", "product_name": "18W LED Batten Pack",
            "quantity": 0, "unit_price": 700, "discount_amount": 0, "gst_rate": 0, "gst_amount": 0, "amount": 700,
            "status": "active", "notes": "Agreed unit rate ₹700",
        },
        {
            "entry_type": "contract", "reference_id": "CNT-NARMADA-26", "supplier_name": "Narmada Packaging Co.",
            "entry_date": "2026-04-01", "sku": "SKU-BOX-L", "product_name": "Corrugated Carton Box Large",
            "quantity": 0, "unit_price": 28, "discount_amount": 0, "gst_rate": 0, "gst_amount": 0, "amount": 28,
            "status": "active", "notes": "Contract price ₹28 per carton",
        },
        {
            "entry_type": "contract", "reference_id": "CNT-DECCAN-26", "supplier_name": "Deccan FMCG Traders",
            "entry_date": "2026-04-01", "sku": "SKU-OIL-1L", "product_name": "Sunflower Cooking Oil 1L",
            "quantity": 0, "unit_price": 120, "discount_amount": 0, "gst_rate": 0, "gst_amount": 0, "amount": 120,
            "status": "active", "notes": "Standard distributor rate",
        },
        {
            "entry_type": "contract", "reference_id": "CNT-SHAKTI-26", "supplier_name": "Shakti Home Appliances",
            "entry_date": "2026-04-01", "sku": "SKU-KETTLE-1.5", "product_name": "Stainless Steel Electric Kettle",
            "quantity": 0, "unit_price": 1500, "discount_amount": 0, "gst_rate": 0, "gst_amount": 0, "amount": 1500,
            "status": "active", "notes": "Includes 14-day return refund SLA",
        },

        # --- LEAK #1: Duplicate Payment ₹12,500 (Apex Wholesale Distributors, INV-2026-101) ---
        {
            "entry_type": "po", "reference_id": "PO-2026-101", "related_po_no": "PO-2026-101",
            "supplier_name": "Apex Wholesale Distributors", "entry_date": "2026-11-02",
            "sku": "SKU-RICE-5KG", "product_name": "Basmati Rice 5kg Pack",
            "quantity": 25, "unit_price": 500, "amount": 12500, "status": "approved",
        },
        {
            "entry_type": "grn", "reference_id": "GRN-2026-101", "related_po_no": "PO-2026-101",
            "related_invoice_no": "INV-2026-101", "supplier_name": "Apex Wholesale Distributors",
            "entry_date": "2026-11-04", "sku": "SKU-RICE-5KG", "product_name": "Basmati Rice 5kg Pack",
            "quantity": 25, "unit_price": 500, "amount": 12500, "status": "received",
        },
        {
            "entry_type": "invoice", "reference_id": "INV-2026-101", "related_invoice_no": "INV-2026-101",
            "related_po_no": "PO-2026-101", "supplier_name": "Apex Wholesale Distributors",
            "entry_date": "2026-11-05", "sku": "SKU-RICE-5KG", "product_name": "Basmati Rice 5kg Pack",
            "quantity": 25, "unit_price": 500, "discount_amount": 0, "gst_rate": 0, "gst_amount": 0, "amount": 12500,
            "status": "paid",
        },
        {
            "entry_type": "payment", "reference_id": "PAY-2026-101A", "related_invoice_no": "INV-2026-101",
            "supplier_name": "Apex Wholesale Distributors", "entry_date": "2026-11-08",
            "payment_ref": "UTR4110809001", "amount": 12500, "status": "settled",
            "notes": "First NEFT transfer",
        },
        {
            "entry_type": "payment", "reference_id": "PAY-2026-101B", "related_invoice_no": "INV-2026-101",
            "supplier_name": "Apex Wholesale Distributors", "entry_date": "2026-11-09",
            "payment_ref": "UTR4110909044", "amount": 12500, "status": "settled",
            "notes": "Duplicate NEFT transfer for same invoice INV-2026-101",
        },

        # --- LEGITIMATE FALSE-POSITIVE TEST #1: Recurring Identical Orders (Distinct POs/Invoices) ---
        {
            "entry_type": "po", "reference_id": "PO-2026-102", "related_po_no": "PO-2026-102",
            "supplier_name": "Deccan FMCG Traders", "entry_date": "2026-11-03",
            "sku": "SKU-OIL-1L", "product_name": "Sunflower Cooking Oil 1L",
            "quantity": 100, "unit_price": 120, "amount": 12000, "status": "approved",
        },
        {
            "entry_type": "grn", "reference_id": "GRN-2026-102", "related_po_no": "PO-2026-102",
            "related_invoice_no": "INV-2026-102", "supplier_name": "Deccan FMCG Traders",
            "entry_date": "2026-11-05", "sku": "SKU-OIL-1L", "product_name": "Sunflower Cooking Oil 1L",
            "quantity": 100, "unit_price": 120, "amount": 12000, "status": "received",
        },
        {
            "entry_type": "invoice", "reference_id": "INV-2026-102", "related_invoice_no": "INV-2026-102",
            "related_po_no": "PO-2026-102", "supplier_name": "Deccan FMCG Traders",
            "entry_date": "2026-11-06", "sku": "SKU-OIL-1L", "product_name": "Sunflower Cooking Oil 1L",
            "quantity": 100, "unit_price": 120, "amount": 12000, "status": "paid",
        },
        {
            "entry_type": "payment", "reference_id": "PAY-2026-102", "related_invoice_no": "INV-2026-102",
            "supplier_name": "Deccan FMCG Traders", "entry_date": "2026-11-10",
            "payment_ref": "UTR4111001122", "amount": 12000, "status": "settled",
        },
        {
            "entry_type": "po", "reference_id": "PO-2026-103", "related_po_no": "PO-2026-103",
            "supplier_name": "Deccan FMCG Traders", "entry_date": "2026-11-17",
            "sku": "SKU-OIL-1L", "product_name": "Sunflower Cooking Oil 1L",
            "quantity": 100, "unit_price": 120, "amount": 12000, "status": "approved",
        },
        {
            "entry_type": "grn", "reference_id": "GRN-2026-103", "related_po_no": "PO-2026-103",
            "related_invoice_no": "INV-2026-103", "supplier_name": "Deccan FMCG Traders",
            "entry_date": "2026-11-19", "sku": "SKU-OIL-1L", "product_name": "Sunflower Cooking Oil 1L",
            "quantity": 100, "unit_price": 120, "amount": 12000, "status": "received",
        },
        {
            "entry_type": "invoice", "reference_id": "INV-2026-103", "related_invoice_no": "INV-2026-103",
            "related_po_no": "PO-2026-103", "supplier_name": "Deccan FMCG Traders",
            "entry_date": "2026-11-20", "sku": "SKU-OIL-1L", "product_name": "Sunflower Cooking Oil 1L",
            "quantity": 100, "unit_price": 120, "amount": 12000, "status": "paid",
        },
        {
            "entry_type": "payment", "reference_id": "PAY-2026-103", "related_invoice_no": "INV-2026-103",
            "supplier_name": "Deccan FMCG Traders", "entry_date": "2026-11-22",
            "payment_ref": "UTR4112202299", "amount": 12000, "status": "settled",
            "notes": "Legitimate recurring bi-weekly order",
        },

        # --- LEAK #2: Missing Delivered Stock ₹8,400 (Kaveri Electronics LLP, INV-2026-104) ---
        {
            "entry_type": "po", "reference_id": "PO-2026-104", "related_po_no": "PO-2026-104",
            "supplier_name": "Kaveri Electronics LLP", "entry_date": "2026-11-10",
            "sku": "SKU-LED-18W", "product_name": "18W LED Batten Pack",
            "quantity": 40, "unit_price": 700, "amount": 28000, "status": "approved",
        },
        {
            "entry_type": "grn", "reference_id": "GRN-2026-104", "related_po_no": "PO-2026-104",
            "related_invoice_no": "INV-2026-104", "supplier_name": "Kaveri Electronics LLP",
            "entry_date": "2026-11-12", "sku": "SKU-LED-18W", "product_name": "18W LED Batten Pack",
            "quantity": 28, "unit_price": 700, "amount": 19600, "status": "short_received",
            "notes": "Only 28 units delivered; 12 units short at warehouse gate",
        },
        {
            "entry_type": "invoice", "reference_id": "INV-2026-104", "related_invoice_no": "INV-2026-104",
            "related_po_no": "PO-2026-104", "supplier_name": "Kaveri Electronics LLP",
            "entry_date": "2026-11-13", "sku": "SKU-LED-18W", "product_name": "18W LED Batten Pack",
            "quantity": 40, "unit_price": 700, "amount": 28000, "status": "paid",
        },
        {
            "entry_type": "payment", "reference_id": "PAY-2026-104", "related_invoice_no": "INV-2026-104",
            "supplier_name": "Kaveri Electronics LLP", "entry_date": "2026-11-15",
            "payment_ref": "UTR4111504411", "amount": 28000, "status": "settled",
        },

        # --- LEGITIMATE FALSE-POSITIVE TEST #2: Split Payment (₹10,000 + ₹14,000 = ₹24,000) ---
        {
            "entry_type": "po", "reference_id": "PO-2026-105", "related_po_no": "PO-2026-105",
            "supplier_name": "Shakti Home Appliances", "entry_date": "2026-11-11",
            "sku": "SKU-KETTLE-1.5", "product_name": "Stainless Steel Electric Kettle",
            "quantity": 16, "unit_price": 1500, "amount": 24000, "status": "approved",
        },
        {
            "entry_type": "grn", "reference_id": "GRN-2026-105", "related_po_no": "PO-2026-105",
            "related_invoice_no": "INV-2026-105", "supplier_name": "Shakti Home Appliances",
            "entry_date": "2026-11-13", "sku": "SKU-KETTLE-1.5", "product_name": "Stainless Steel Electric Kettle",
            "quantity": 16, "unit_price": 1500, "amount": 24000, "status": "received",
        },
        {
            "entry_type": "invoice", "reference_id": "INV-2026-105", "related_invoice_no": "INV-2026-105",
            "related_po_no": "PO-2026-105", "supplier_name": "Shakti Home Appliances",
            "entry_date": "2026-11-14", "sku": "SKU-KETTLE-1.5", "product_name": "Stainless Steel Electric Kettle",
            "quantity": 16, "unit_price": 1500, "amount": 24000, "status": "paid",
        },
        {
            "entry_type": "payment", "reference_id": "PAY-2026-105A", "related_invoice_no": "INV-2026-105",
            "supplier_name": "Shakti Home Appliances", "entry_date": "2026-11-14",
            "payment_ref": "UTR4111405501", "amount": 10000, "status": "settled",
            "notes": "Split payment 1 of 2 (advance)",
        },
        {
            "entry_type": "payment", "reference_id": "PAY-2026-105B", "related_invoice_no": "INV-2026-105",
            "supplier_name": "Shakti Home Appliances", "entry_date": "2026-11-18",
            "payment_ref": "UTR4111805502", "amount": 14000, "status": "settled",
            "notes": "Split payment 2 of 2 (balance)",
        },

        # --- LEGITIMATE FALSE-POSITIVE TEST #3: Partial Delivery Billed Correctly ---
        {
            "entry_type": "po", "reference_id": "PO-2026-106", "related_po_no": "PO-2026-106",
            "supplier_name": "Apex Wholesale Distributors", "entry_date": "2026-11-20",
            "sku": "SKU-RICE-5KG", "product_name": "Basmati Rice 5kg Pack",
            "quantity": 50, "unit_price": 500, "amount": 25000, "status": "partially_fulfilled",
            "is_partial": True,
        },
        {
            "entry_type": "grn", "reference_id": "GRN-2026-106", "related_po_no": "PO-2026-106",
            "related_invoice_no": "INV-2026-106", "supplier_name": "Apex Wholesale Distributors",
            "entry_date": "2026-11-22", "sku": "SKU-RICE-5KG", "product_name": "Basmati Rice 5kg Pack",
            "quantity": 35, "unit_price": 500, "amount": 17500, "status": "partial_received",
            "is_partial": True,
        },
        {
            "entry_type": "invoice", "reference_id": "INV-2026-106", "related_invoice_no": "INV-2026-106",
            "related_po_no": "PO-2026-106", "supplier_name": "Apex Wholesale Distributors",
            "entry_date": "2026-11-23", "sku": "SKU-RICE-5KG", "product_name": "Basmati Rice 5kg Pack",
            "quantity": 35, "unit_price": 500, "amount": 17500, "status": "paid",
            "is_partial": True, "notes": "Billed only for 35 delivered units",
        },
        {
            "entry_type": "payment", "reference_id": "PAY-2026-106", "related_invoice_no": "INV-2026-106",
            "supplier_name": "Apex Wholesale Distributors", "entry_date": "2026-11-26",
            "payment_ref": "UTR4112606611", "amount": 17500, "status": "settled",
        },

        # --- LEAK #3: Supplier Overcharging ₹4,200 (Narmada Packaging Co., INV-2026-107) ---
        {
            "entry_type": "po", "reference_id": "PO-2026-107", "related_po_no": "PO-2026-107",
            "supplier_name": "Narmada Packaging Co.", "entry_date": "2026-11-24",
            "sku": "SKU-BOX-L", "product_name": "Corrugated Carton Box Large",
            "quantity": 600, "unit_price": 28, "amount": 16800, "status": "approved",
        },
        {
            "entry_type": "grn", "reference_id": "GRN-2026-107", "related_po_no": "PO-2026-107",
            "related_invoice_no": "INV-2026-107", "supplier_name": "Narmada Packaging Co.",
            "entry_date": "2026-11-25", "sku": "SKU-BOX-L", "product_name": "Corrugated Carton Box Large",
            "quantity": 600, "unit_price": 28, "amount": 16800, "status": "received",
        },
        {
            "entry_type": "invoice", "reference_id": "INV-2026-107", "related_invoice_no": "INV-2026-107",
            "related_po_no": "PO-2026-107", "supplier_name": "Narmada Packaging Co.",
            "entry_date": "2026-11-26", "sku": "SKU-BOX-L", "product_name": "Corrugated Carton Box Large",
            "quantity": 600, "unit_price": 35, "amount": 21000, "status": "paid",
            "notes": "Billed ₹35/unit vs contract price ₹28/unit (₹7 x 600 = ₹4,200 overcharge)",
        },
        {
            "entry_type": "payment", "reference_id": "PAY-2026-107", "related_invoice_no": "INV-2026-107",
            "supplier_name": "Narmada Packaging Co.", "entry_date": "2026-11-29",
            "payment_ref": "UTR4112907788", "amount": 21000, "status": "settled",
        },

        # --- LEAK #4: Pending Refund ₹6,000 (Shakti Home Appliances, RFD-2026-009) ---
        {
            "entry_type": "refund", "reference_id": "RFD-2026-009", "related_invoice_no": "INV-2026-105",
            "supplier_name": "Shakti Home Appliances", "entry_date": "2026-11-12",
            "sku": "SKU-KETTLE-1.5", "product_name": "Stainless Steel Electric Kettle (4 defective returned)",
            "quantity": 4, "unit_price": 1500, "amount": 6000, "status": "pending",
            "notes": "Return approved on 2026-11-12; refund overdue by 42 days (SLA: 14 days)",
        },

        # --- LEGITIMATE FALSE-POSITIVE TEST #4: Revised Invoice Superseding Cancelled Original ---
        {
            "entry_type": "invoice", "reference_id": "INV-2026-108", "related_invoice_no": "INV-2026-108",
            "related_po_no": "PO-2026-108", "supplier_name": "Deccan FMCG Traders",
            "entry_date": "2026-12-01", "sku": "SKU-OIL-1L", "product_name": "Sunflower Cooking Oil 1L",
            "quantity": 50, "unit_price": 120, "amount": 6000, "status": "cancelled",
            "notes": "Cancelled due to GSTIN typo — replaced by INV-2026-108R",
        },
        {
            "entry_type": "invoice", "reference_id": "INV-2026-108R", "related_invoice_no": "INV-2026-108R",
            "related_po_no": "PO-2026-108", "supplier_name": "Deccan FMCG Traders",
            "entry_date": "2026-12-02", "sku": "SKU-OIL-1L", "product_name": "Sunflower Cooking Oil 1L",
            "quantity": 50, "unit_price": 120, "amount": 6000, "status": "paid",
            "is_revised": True, "notes": "Revised invoice replacing cancelled INV-2026-108",
        },
        {
            "entry_type": "payment", "reference_id": "PAY-2026-108R", "related_invoice_no": "INV-2026-108R",
            "supplier_name": "Deccan FMCG Traders", "entry_date": "2026-12-05",
            "payment_ref": "UTR4120508833", "amount": 6000, "status": "settled",
        },
        # --- Clean GST Rounding within tolerance ---
        {
            "entry_type": "invoice", "reference_id": "INV-2026-109", "related_invoice_no": "INV-2026-109",
            "related_po_no": "PO-2026-109", "supplier_name": "Narmada Packaging Co.",
            "entry_date": "2026-12-08", "sku": "SKU-BOX-L", "product_name": "Corrugated Carton Box Large",
            "quantity": 200, "unit_price": 28, "discount_amount": 0, "gst_rate": 18, "gst_amount": 1008, "amount": 6608.40,
            "status": "paid", "notes": "Normal ₹0.40 rounding within tolerance",
        },
        {
            "entry_type": "payment", "reference_id": "PAY-2026-109", "related_invoice_no": "INV-2026-109",
            "supplier_name": "Narmada Packaging Co.", "entry_date": "2026-12-10",
            "payment_ref": "UTR4121009911", "amount": 6608.40, "status": "settled",
        },
        # --- Clean Inventory Snapshot (Matches expected stock) ---
        {
            "entry_type": "inventory", "reference_id": "INVCHK-RICE-01", "supplier_name": "Apex Wholesale Distributors",
            "entry_date": "2026-12-20", "sku": "SKU-RICE-5KG", "product_name": "Basmati Rice 5kg Pack",
            "quantity": 60, "unit_price": 500, "amount": 30000, "status": "matched",
            "notes": "Physical=60, System=60",
        },
    ]
    return rows


def generate_sample_files() -> list[dict[str, str]]:
    """Write real downloadable CSV, XLSX, and PDF documents for BharatMart Retail Pvt. Ltd."""
    out_dir = get_settings().sample_docs_path
    rows = build_bharatmart_rows()
    df = pd.DataFrame(rows)

    generated: list[dict[str, str]] = []

    # 1. Unified Master Ledger CSV
    master_csv = out_dir / "bharatmart_master_ledger.csv"
    df.to_csv(master_csv, index=False)
    generated.append({"filename": master_csv.name, "doc_type": "master_ledger", "path": str(master_csv)})

    # 2. Separate Invoices CSV
    inv_csv = out_dir / "bharatmart_invoices.csv"
    df[df["entry_type"] == "invoice"].to_csv(inv_csv, index=False)
    generated.append({"filename": inv_csv.name, "doc_type": "invoice", "path": str(inv_csv)})

    # 3. Separate Payments Statement Excel
    pay_xlsx = out_dir / "bharatmart_payments_statement.xlsx"
    df[df["entry_type"] == "payment"].to_excel(pay_xlsx, index=False)
    generated.append({"filename": pay_xlsx.name, "doc_type": "payment_statement", "path": str(pay_xlsx)})

    # 4. Separate POs + GRNs + Contracts Excel (multi-sheet)
    ops_xlsx = out_dir / "bharatmart_po_grn_contracts.xlsx"
    with pd.ExcelWriter(ops_xlsx, engine="openpyxl") as writer:
        df[df["entry_type"] == "po"].to_excel(writer, sheet_name="Purchase_Orders", index=False)
        df[df["entry_type"] == "grn"].to_excel(writer, sheet_name="GRN_Deliveries", index=False)
        df[df["entry_type"] == "contract"].to_excel(writer, sheet_name="Supplier_Contracts", index=False)
        df[df["entry_type"] == "refund"].to_excel(writer, sheet_name="Pending_Refunds", index=False)
    generated.append({"filename": ops_xlsx.name, "doc_type": "operations_workbook", "path": str(ops_xlsx)})

    # 5. Sample PDF Invoice (INV-2026-107 Overcharge)
    pdf_path = out_dir / "INV-2026-107_Narmada_Packaging.pdf"
    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, 790, "TAX INVOICE — Narmada Packaging Co.")
    c.setFont("Helvetica", 10)
    c.drawString(50, 765, "Supplier: Narmada Packaging Co.")
    c.drawString(50, 750, "GSTIN: 29AABCN1234F1Z5")
    c.drawString(50, 735, "Bill To: BharatMart Retail Pvt. Ltd., Bengaluru")
    c.drawString(50, 710, "Invoice No: INV-2026-107")
    c.drawString(50, 695, "PO No: PO-2026-107")
    c.drawString(50, 680, "Date: 2026-11-26")
    c.drawString(50, 645, "Item: Corrugated Carton Box Large (SKU: SKU-BOX-L)")
    c.drawString(50, 630, "Quantity: 600")
    c.drawString(50, 615, "Rate: INR 35.00 per carton (Contract Rate: INR 28.00)")
    c.drawString(50, 595, "Grand Total: INR 21,000.00")
    c.drawString(50, 570, "Payment Ref: UTR4112907788")
    c.save()
    generated.append({"filename": pdf_path.name, "doc_type": "invoice_pdf", "path": str(pdf_path)})

    return generated
