"use client";

import React, { useEffect, useState, useCallback } from "react";
import { useAutoAnimate } from "@formkit/auto-animate/react";
import {
  UploadCloud,
  FileText,
  Download,
  Trash2,
  ShieldAlert,
  CheckCircle2,
  Edit3,
  X,
} from "lucide-react";
import { AppShell } from "../../components/AppShell";
import { API_BASE, apiFetch, formatINR } from "../../lib/api";
import { useApp } from "../../components/Providers";

export default function UploadPage() {
  const { user } = useApp();
  const [docs, setDocs] = useState<any[]>([]);
  const [sampleFiles, setSampleFiles] = useState<any[]>([]);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [allowVision, setAllowVision] = useState(false);
  const [message, setMessage] = useState("");
  const [selectedDoc, setSelectedDoc] = useState<any>(null);
  const [editingRec, setEditingRec] = useState<any>(null);
  const [editAmount, setEditAmount] = useState("");
  const [editPrice, setEditPrice] = useState("");
  const [editNotes, setEditNotes] = useState("");
  const [listRef] = useAutoAnimate();

  const loadDocs = useCallback(async () => {
    try {
      const [dRes, sRes] = await Promise.all([
        apiFetch("/api/documents"),
        apiFetch("/api/demo/files"),
      ]);
      setDocs(dRes.documents || []);
      setSampleFiles(sRes.files || []);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    if (user) loadDocs();
  }, [user, loadDocs]);

  const handleFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    setUploading(true);
    setMessage("");
    const fd = new FormData();
    Array.from(fileList).forEach((f) => fd.append("files", f));
    try {
      const res = await apiFetch(`/api/documents/upload?allow_external_ai=${allowVision}`, {
        method: "POST",
        body: fd,
      });
      const processed = res.uploaded.filter((u: any) => u.status === "processed").length;
      const review = res.uploaded.filter((u: any) => u.status === "needs_review").length;
      const skipped = res.uploaded.filter((u: any) => u.status === "duplicate_skipped").length;
      setMessage(`Processed: ${processed} · Needs review (0 records): ${review} · Duplicates skipped: ${skipped}.`);
      await loadDocs();
    } catch (e: any) {
      setMessage(`Upload error: ${e.message}`);
    } finally {
      setUploading(false);
    }
  };

  const inspectDoc = async (docId: number) => {
    const res = await apiFetch(`/api/documents/${docId}`);
    setSelectedDoc(res);
  };

  const handleDelete = async (docId: number) => {
    await apiFetch(`/api/documents/${docId}`, { method: "DELETE" });
    if (selectedDoc?.document?.id === docId) setSelectedDoc(null);
    await loadDocs();
  };

  const saveCorrection = async () => {
    if (!editingRec) return;
    await apiFetch(`/api/records/${editingRec.id}`, {
      method: "PATCH",
      body: JSON.stringify({
        total_amount: editAmount !== "" ? Number(editAmount) : undefined,
        actual_billed_price: editPrice !== "" ? Number(editPrice) : undefined,
        notes: editNotes,
      }),
    });
    setEditingRec(null);
    setMessage("Record corrected. Re-run investigation to recalculate totals.");
    if (selectedDoc?.document?.id) await inspectDoc(selectedDoc.document.id);
  };

  return (
    <AppShell
      title="Document Upload Centre"
      subtitle="Upload PDFs, scanned images, CSVs, Excel workbooks, POs, GRNs, contracts & bank statements."
    >
      <div className="space-y-6">
        {/* Dropzone */}
        <label
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            handleFiles(e.dataTransfer.files);
          }}
          className={`surface-card rounded-2xl border-2 border-dashed p-10 flex flex-col items-center justify-center text-center cursor-pointer transition-colors ${
            dragging
              ? "border-emerald-600 bg-emerald-500/5"
              : "border-[var(--border-line)] hover:border-emerald-600/50"
          }`}
        >
          <input
            type="file"
            multiple
            className="hidden"
            accept=".pdf,.csv,.xlsx,.xls,.png,.jpg,.jpeg,.txt,.json"
            onChange={(e) => handleFiles(e.target.files)}
          />
          <div className="h-12 w-12 rounded-xl bg-emerald-500/10 text-emerald-700 flex items-center justify-center mb-3">
            <UploadCloud className="h-6 w-6" />
          </div>
          <p className="text-sm font-semibold">
            {uploading ? "Processing & sanitizing files..." : "Drag & drop business documents here"}
          </p>
          <p className="text-xs text-[var(--text-muted)] mt-1">
            Supports PDF (including scanned), PNG/JPG (Tesseract OCR), CSV, XLSX, JSON, TXT · Max 15 MB · SHA-256 dedup
          </p>
        </label>

        <label className="flex items-center gap-2 text-xs text-[var(--text-muted)] cursor-pointer select-none">
          <input
            type="checkbox"
            checked={allowVision}
            onChange={(e) => setAllowVision(e.target.checked)}
            className="rounded border-[var(--border-line)] accent-emerald-700"
          />
          Allow consent-based Gemini Vision fallback if local Tesseract OCR extracts 0 records from a scanned image.
        </label>

        {message && (
          <div className="rounded-xl border border-emerald-600/25 bg-emerald-500/10 px-4 py-2.5 text-xs font-medium text-emerald-800 dark:text-emerald-200">
            {message}
          </div>
        )}

        {/* Downloadable BharatMart Sample Files */}
        <div className="surface-card rounded-2xl p-5">
          <p className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)] mb-3">
            Downloadable BharatMart Sample Files (Modify & Re-upload to Verify)
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {sampleFiles.map((f) => (
              <a
                key={f.filename}
                href={`${API_BASE}${f.download_url}`}
                target="_blank"
                rel="noreferrer"
                className="flex items-center justify-between gap-2 rounded-lg border border-[var(--border-line)] bg-[var(--surface-subtle)] px-3 py-2 text-xs hover:border-emerald-600/50 transition-colors"
              >
                <span className="truncate font-mono">{f.filename}</span>
                <Download className="h-3.5 w-3.5 shrink-0 text-emerald-700" />
              </a>
            ))}
          </div>
        </div>

        {/* Uploaded Documents Table */}
        <div className="surface-card rounded-2xl overflow-hidden">
          <div className="px-6 py-4 border-b border-[var(--border-line)]">
            <h3 className="text-[15px] font-semibold">Ingested Documents ({docs.length})</h3>
          </div>
          <div ref={listRef} className="divide-y divide-[var(--border-line)]">
            {docs.length === 0 ? (
              <div className="p-10 text-center text-sm text-[var(--text-muted)]">
                No documents uploaded yet. Upload files above or click Load Sample Business on the dashboard.
              </div>
            ) : (
              docs.map((d) => (
                <div
                  key={d.id}
                  className="px-6 py-3.5 flex flex-wrap items-center justify-between gap-3 hover:bg-[var(--surface-subtle)]/40"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <FileText className="h-4.5 w-4.5 text-emerald-700 shrink-0" />
                    <div className="min-w-0">
                      <p className="text-xs font-semibold truncate">{d.filename}</p>
                      <p className="font-mono text-[10px] text-[var(--text-muted)]">
                        {d.doc_type} · {Math.round(d.classification_confidence * 100)}% conf · {d.page_count}p / {d.row_count} rows
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    {d.injection_detected ? (
                      <span className="inline-flex items-center gap-1 rounded-full bg-rose-500/10 text-rose-700 px-2 py-0.5 text-[10px] font-medium">
                        <ShieldAlert className="h-3 w-3" /> Injection Blocked
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/10 text-emerald-700 px-2 py-0.5 text-[10px] font-medium">
                        <CheckCircle2 className="h-3 w-3" /> Clean
                      </span>
                    )}
                    <button
                      onClick={() => inspectDoc(d.id)}
                      className="rounded-md border border-[var(--border-line)] px-2.5 py-1 text-[11px] font-medium hover:border-emerald-600/50"
                    >
                      Inspect Fields
                    </button>
                    <button
                      onClick={() => handleDelete(d.id)}
                      className="p-1.5 text-[var(--text-muted)] hover:text-rose-600"
                      aria-label="Delete document"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Extracted Fields Viewer + Human Correction */}
        {selectedDoc && (
          <div className="surface-card rounded-2xl overflow-hidden">
            <div className="px-6 py-4 border-b border-[var(--border-line)] flex items-center justify-between">
              <div>
                <h3 className="text-[15px] font-semibold">
                  Extracted Records — {selectedDoc.document.filename}
                </h3>
                <p className="text-xs text-[var(--text-muted)]">
                  Click edit on any row to apply human correction with full audit tracking.
                </p>
              </div>
              <button onClick={() => setSelectedDoc(null)} className="text-[var(--text-muted)] hover:text-[var(--text-primary)]">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="overflow-x-auto max-h-96">
              <table className="w-full text-left text-xs">
                <thead className="bg-[var(--surface-subtle)] font-mono text-[10px] uppercase text-[var(--text-muted)] sticky top-0">
                  <tr>
                    <th className="px-4 py-2.5">Row</th>
                    <th className="px-3 py-2.5">Type</th>
                    <th className="px-3 py-2.5">Supplier</th>
                    <th className="px-3 py-2.5">Invoice / Ref</th>
                    <th className="px-3 py-2.5">SKU</th>
                    <th className="px-3 py-2.5 text-right">Amount</th>
                    <th className="px-3 py-2.5">Status</th>
                    <th className="px-4 py-2.5 text-right">Edit</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-line)]">
                  {selectedDoc.extracted_records.map((r: any) => (
                    <tr key={r.id}>
                      <td className="px-4 py-2 font-mono">{r.row_number}</td>
                      <td className="px-3 py-2 font-mono">{r.record_type}</td>
                      <td className="px-3 py-2">{r.supplier_name}</td>
                      <td className="px-3 py-2 font-mono">{r.invoice_number || "—"}</td>
                      <td className="px-3 py-2 font-mono">{r.sku || "—"}</td>
                      <td className="px-3 py-2 font-mono text-right">{formatINR(r.total_amount)}</td>
                      <td className="px-3 py-2">
                        {r.payment_status}
                        {r.human_corrected && (
                          <span className="ml-1.5 text-[10px] text-amber-700 font-mono">[edited]</span>
                        )}
                      </td>
                      <td className="px-4 py-2 text-right">
                        <button
                          onClick={() => {
                            setEditingRec(r);
                            setEditAmount(String(r.total_amount ?? ""));
                            setEditPrice(String(r.actual_billed_price ?? ""));
                            setEditNotes(r.notes || "");
                          }}
                          className="text-emerald-700 hover:underline inline-flex items-center gap-1"
                        >
                          <Edit3 className="h-3 w-3" /> Edit
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Correction Modal */}
        {editingRec && (
          <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
            <div className="surface-card rounded-2xl p-6 w-full max-w-md space-y-4">
              <h4 className="font-semibold">Correct Extracted Row #{editingRec.row_number}</h4>
              <div className="space-y-3 text-xs">
                <div>
                  <label className="block font-mono text-[10px] uppercase text-[var(--text-muted)] mb-1">
                    Total Amount (INR)
                  </label>
                  <input
                    value={editAmount}
                    onChange={(e) => setEditAmount(e.target.value)}
                    className="w-full rounded-lg border border-[var(--border-line)] bg-transparent px-3 py-2 font-mono"
                  />
                </div>
                <div>
                  <label className="block font-mono text-[10px] uppercase text-[var(--text-muted)] mb-1">
                    Unit Price (INR)
                  </label>
                  <input
                    value={editPrice}
                    onChange={(e) => setEditPrice(e.target.value)}
                    className="w-full rounded-lg border border-[var(--border-line)] bg-transparent px-3 py-2 font-mono"
                  />
                </div>
                <div>
                  <label className="block font-mono text-[10px] uppercase text-[var(--text-muted)] mb-1">
                    Correction Notes
                  </label>
                  <input
                    value={editNotes}
                    onChange={(e) => setEditNotes(e.target.value)}
                    className="w-full rounded-lg border border-[var(--border-line)] bg-transparent px-3 py-2"
                  />
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  onClick={() => setEditingRec(null)}
                  className="rounded-lg border border-[var(--border-line)] px-4 py-1.5 text-xs"
                >
                  Cancel
                </button>
                <button
                  onClick={saveCorrection}
                  className="rounded-lg bg-emerald-700 text-white px-4 py-1.5 text-xs font-semibold"
                >
                  Save Correction
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
