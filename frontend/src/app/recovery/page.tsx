"use client";

import React, { useEffect, useState, useCallback } from "react";
import { Check, X, Download, Save, Send, Lock, Sparkles, FileText } from "lucide-react";
import { LearningPanel, type Learning } from "../../components/LearningPanel";
import { AppShell } from "../../components/AppShell";
import { StatusBadge, NumberTicker } from "../../components/ui-primitives";
import { API_BASE, apiFetch, categoryLabel, formatINR, getToken, sessionExpired } from "../../lib/api";
import { useApp } from "../../components/Providers";

export default function RecoveryPage() {
  const { user } = useApp();
  const [learning, setLearning] = useState<Learning | null>(null);
  const [review, setReview] = useState<number | null>(null);
  const [reason, setReason] = useState("other");
  const [note, setNote] = useState("");
  const [cases, setCases] = useState<any[]>([]);
  const [metrics, setMetrics] = useState<any>({});
  const [editing, setEditing] = useState<any>(null);
  const [partialCase, setPartialCase] = useState<any>(null);
  const [partialAmt, setPartialAmt] = useState("");
  const [draftBody, setDraftBody] = useState("");
  const [draftSubject, setDraftSubject] = useState("");
  const [recipientEmail, setRecipientEmail] = useState("");
  const [ccEmail, setCcEmail] = useState("");
  const [emailTone, setEmailTone] = useState("formal");
  const [emailLang, setEmailLang] = useState("en");
  const [generatingEmail, setGeneratingEmail] = useState(false);
  const [emailSource, setEmailSource] = useState("");
  const [copied, setCopied] = useState(false);
  const [supplierResp, setSupplierResp] = useState("");
  const [toast, setToast] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const res = await apiFetch("/api/recovery");
      setCases(res.cases || []);
      setMetrics(res.metrics || {});
    } catch {
      setError("Unable to refresh recovery cases.");
    }
    if (user?.role === "owner") {
      try { setLearning(await apiFetch("/api/learning")); }
      catch { setError("Unable to refresh correction history."); }
    }
  }, [user]);

  useEffect(() => {
    if (user) load();
  }, [user, load]);

  const updateStage = async (caseId: number, payload: Record<string, any>, msg: string) => {
    setError("");
    try {
      await apiFetch(`/api/recovery/${caseId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      setReview(null);
      setToast(msg);
      setEditing(null);
      setPartialCase(null);
      await load();
    } catch (e: any) {
      setError(e.message || "Invalid state transition");
    }
  };

  const downloadDraft = (f: any) => {
    const text = `Subject: ${f.recovery_case.dispute_subject}\n\n${f.recovery_case.dispute_body}`;
    const blob = new Blob([text], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${f.finding_code}_dispute_draft.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const downloadPdf = async (f: any) => {
    const token = getToken();
    const res = await fetch(
      `${API_BASE}/api/recovery/${f.recovery_case.id}/download-pdf`,
      { method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({ recipient: recipientEmail, cc: ccEmail }) }
    );
    if (sessionExpired(res, token)) return;
    if (!res.ok) { window.alert("Could not download the PDF."); return; }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${f.finding_code}_dispute_notice.pdf`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const generateWithAI = async (overrideTone?: string) => {
    if (!editing) return;
    const toneToUse = overrideTone || emailTone;
    setGeneratingEmail(true);
    setError("");
    try {
      const res = await apiFetch(`/api/recovery/${editing.recovery_case.id}/generate-email`, {
        method: "POST",
        body: JSON.stringify({
          tone: toneToUse,
          language: emailLang,
          recipient_email: recipientEmail,
          cc_email: ccEmail,
          use_ai: true,
        }),
      });
      setDraftSubject(res.subject);
      setDraftBody(res.body);
      setEmailSource(
        res.generated_by === "gemini"
          ? `${res.provider} (${res.model}) · ${res.generation_time_ms}ms · ${res.tokens_used} tokens · amounts validated`
          : `Local fallback template · ${res.generation_time_ms}ms`
      );
      await load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setGeneratingEmail(false);
    }
  };

  const copyEmail = async () => {
    await navigator.clipboard.writeText(`Subject: ${draftSubject}\n\n${draftBody}`);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <AppShell
      title="Recovery Centre"
      subtitle="Strict state-machine workflow: Draft → Owner Approved → Submitted → Partially / Fully Recovered → Closed."
    >
      <div className="space-y-6">
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
          {[
            ["Potential", metrics.potential_exposure || 0],
            ["Verified", metrics.verified_exposure || 0],
            ["Prevented", metrics.prevented_losses || 0],
            ["Pending Recovery", metrics.pending_recovery || 0],
            ["Confirmed Recovered", metrics.confirmed_recovery || 0],
          ].map(([label, val]) => (
            <div key={label as string} className="surface-card rounded-xl p-4">
              <p className="font-mono text-[10px] uppercase text-[var(--text-muted)]">{label}</p>
              <p className="text-lg font-semibold mt-1">
                <NumberTicker value={val as number} />
              </p>
            </div>
          ))}
        </div>

        {learning && <LearningPanel data={learning} refresh={load} />}
        {toast && (
          <div className="rounded-xl border border-emerald-600/25 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-800 dark:text-emerald-200">
            {toast}
          </div>
        )}
        {error && (
          <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-700 dark:text-rose-200">
            {error}
          </div>
        )}

        <div className="space-y-4">
          {cases.length === 0 ? (
            <div className="surface-card rounded-2xl p-10 text-center text-sm text-[var(--text-muted)]">
              No recovery cases yet. Upload documents or run an investigation first.
            </div>
          ) : (
            cases.map((f) => {
              const rc = f.recovery_case;
              if (!rc) return null;
              const allowed: string[] = rc.allowed_next_stages || [];
              const canApprove = allowed.includes("owner_approved");
              const canSubmit = allowed.includes("submitted");
              const canPartial = allowed.includes("partially_recovered");
              const canRecover = allowed.includes("fully_recovered");
              const canClose = allowed.includes("closed");
              const canReject = allowed.includes("false_positive") || allowed.includes("rejected");

              return (
                <div key={f.id} className="surface-card rounded-2xl p-6 space-y-4">
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div>
                      <div className="flex items-center gap-2.5">
                        <span className="font-mono text-xs font-semibold">{f.finding_code}</span>
                        <StatusBadge status={rc.stage_label || rc.stage.replace(/_/g, " ")} />
                      </div>
                      <h3 className="text-base font-semibold mt-1.5">
                        {categoryLabel(f.category)} · {f.supplier} ({f.invoice_reference})
                      </h3>
                      <p className="text-xs text-[var(--text-muted)] mt-1">{f.recommended_action}</p>
                    </div>
                    <div className="text-right">
                      <p className="font-mono text-2xl font-semibold text-emerald-700 tabular-nums">
                        {formatINR(f.difference_value)}
                      </p>
                      <p className="font-mono text-[11px] text-[var(--text-muted)]">
                        Recovered: {formatINR(rc.confirmed_recovered_amount)} · Remaining: {formatINR(rc.remaining_amount)}
                      </p>
                    </div>
                  </div>

                  {f.category === "duplicate_payment" && <p className="text-xs leading-5">{f.explanation}</p>}
                  <div className="flex flex-wrap items-center gap-2 pt-3 border-t border-[var(--border-line)]">
                    <button
                      disabled={!canApprove}
                      onClick={() => updateStage(rc.id, { stage: "owner_approved" }, `Owner approved dispute draft for ${f.finding_code}`)}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 text-white px-3 py-1.5 text-xs font-semibold hover:bg-emerald-800 disabled:opacity-35 disabled:cursor-not-allowed"
                    >
                      <Check className="h-3.5 w-3.5" /> Approve Dispute
                    </button>
                    <button
                      disabled={!canSubmit}
                      onClick={() => updateStage(rc.id, { stage: "submitted" }, `Marked ${f.finding_code} as submitted / follow-up`)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-line)] px-3 py-1.5 text-xs font-medium hover:border-emerald-600/50 disabled:opacity-35 disabled:cursor-not-allowed"
                    >
                      <Send className="h-3.5 w-3.5" /> Mark Submitted
                    </button>
                    <button
                      disabled={!canPartial}
                      title={!canPartial ? "Requires Owner Approval first" : "Record partial recovery"}
                      onClick={() => {
                        setPartialCase(f);
                        setPartialAmt("");
                      }}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-amber-600/40 text-amber-800 dark:text-amber-300 px-3 py-1.5 text-xs font-medium hover:bg-amber-500/10 disabled:opacity-35 disabled:cursor-not-allowed"
                    >
                      {!canPartial && <Lock className="h-3 w-3" />} Partial Recovery
                    </button>
                    <button
                      disabled={!canRecover}
                      title={!canRecover ? "Requires Owner Approval first" : "Confirm full recovery"}
                      onClick={() =>
                        updateStage(
                          rc.id,
                          { stage: "fully_recovered", confirmed_recovered_amount: f.difference_value },
                          `Confirmed full recovery of ${formatINR(f.difference_value)} for ${f.finding_code}`
                        )
                      }
                      className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-700/40 text-emerald-800 dark:text-emerald-300 px-3 py-1.5 text-xs font-semibold hover:bg-emerald-500/10 disabled:opacity-35 disabled:cursor-not-allowed"
                    >
                      {!canRecover && <Lock className="h-3 w-3" />} Confirm Full Recovery
                    </button>
                    {canClose && (
                      <button
                        onClick={() => updateStage(rc.id, { stage: "closed" }, `Closed case ${f.finding_code}`)}
                        className="rounded-lg bg-[#0E1621] text-white px-3 py-1.5 text-xs font-semibold"
                      >
                        Close Case
                      </button>
                    )}
                    <button
                      onClick={() => {
                        setEditing(f);
                        setDraftSubject(rc.dispute_subject);
                        setDraftBody(rc.dispute_body);
                        setSupplierResp(rc.supplier_response || "");
                        setEmailSource("");
                      }}
                      className="inline-flex items-center gap-1 rounded-lg border border-emerald-700/35 px-3 py-1.5 text-xs font-medium text-emerald-800 dark:text-emerald-300 hover:bg-emerald-500/10"
                    >
                      <Sparkles className="h-3.5 w-3.5" /> AI Email / Edit Draft
                    </button>
                    <button
                      onClick={() => downloadPdf(f)}
                      className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-line)] px-3 py-1.5 text-xs font-medium hover:border-emerald-600/50"
                    >
                      <FileText className="h-3.5 w-3.5" /> PDF
                    </button>
                    <button
                      onClick={() => downloadDraft(f)}
                      className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-line)] px-3 py-1.5 text-xs font-medium hover:border-emerald-600/50"
                    >
                      <Download className="h-3.5 w-3.5" /> Draft TXT
                    </button>
                    <button
                      disabled={!canReject || user?.role !== "owner"}
                      onClick={() => {setReview(rc.id); setReason(f.evidence_json?.identical_transfer ? "repeated_import" : "other"); setNote("");}}
                      className="inline-flex items-center gap-1 rounded-lg text-rose-600 px-3 py-1.5 text-xs font-medium hover:bg-rose-500/10 ml-auto disabled:opacity-35 disabled:cursor-not-allowed"
                    >
                      <X className="h-3.5 w-3.5" /> False Positive
                    </button>
                  </div>
                  {review === rc.id && <div className="mt-3 space-y-3 rounded-lg bg-slate-500/5 p-4 text-sm">
                    <label className="block">Why is this a false positive?
                      <select value={reason} onChange={e=>setReason(e.target.value)} className="ml-2 rounded border p-2 bg-[var(--surface-card)]">
                        <option value="other">Other evidence</option>
                        {f.category === "duplicate_payment" && <>
                          <option value="repeated_import">Same transfer imported twice</option>
                          <option value="split_payment">Legitimate split payment</option>
                        </>}
                      </select>
                    </label>
                    <input aria-label="Correction note" maxLength={500} value={note} onChange={e=>setNote(e.target.value)}
                      placeholder="What did you verify? Avoid private bank details." className="w-full rounded border p-2 bg-[var(--surface-card)]" />
                    <p className="text-xs">This closes the case as a false positive. Future rules require separate approval.</p>
                    <button className="mr-4 rounded bg-emerald-700 text-white px-3 py-2" onClick={()=>updateStage(rc.id,
                      {stage:"false_positive",correction_reason:reason,evidence_note:note}, "Correction saved. Review it in Financial Learning Engine above.")}>Record correction</button>
                    <button onClick={()=>setReview(null)}>Cancel</button>
                  </div>}
                </div>
              );
            })
          )}
        </div>

        {/* Partial Recovery Modal */}
        {partialCase && (
          <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
            <div className="surface-card rounded-2xl p-6 w-full max-w-md space-y-4">
              <h4 className="font-semibold">Record Partial Recovery — {partialCase.finding_code}</h4>
              <p className="text-xs text-[var(--text-muted)]">
                Claimed exposure: <strong>{formatINR(partialCase.difference_value)}</strong>. Enter amount confirmed received in bank so far:
              </p>
              <input
                type="number"
                value={partialAmt}
                onChange={(e) => setPartialAmt(e.target.value)}
                placeholder="e.g. 4000"
                className="w-full rounded-lg border border-[var(--border-line)] bg-transparent px-3 py-2 font-mono text-sm"
              />
              <div className="flex justify-end gap-2">
                <button onClick={() => setPartialCase(null)} className="rounded-lg border border-[var(--border-line)] px-4 py-1.5 text-xs">Cancel</button>
                <button
                  onClick={() =>
                    updateStage(
                      partialCase.recovery_case.id,
                      { stage: "partially_recovered", confirmed_recovered_amount: Number(partialAmt) },
                      `Recorded partial recovery of ${formatINR(partialAmt)} for ${partialCase.finding_code}`
                    )
                  }
                  className="rounded-lg bg-emerald-700 text-white px-4 py-1.5 text-xs font-semibold"
                >
                  Record Partial Recovery
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Edit & AI Generate Dispute Modal */}
        {editing && (
          <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
            <div className="surface-card rounded-2xl p-6 w-full max-w-2xl space-y-3.5 max-h-[92vh] overflow-y-auto">
              <div className="flex items-center justify-between">
                <h4 className="font-semibold">AI Dispute Email — {editing.finding_code}</h4>
                <button onClick={() => setEditing(null)} className="text-[var(--text-muted)]">
                  <X className="h-4 w-4" />
                </button>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                <select value={emailTone} onChange={(e) => setEmailTone(e.target.value)} className="rounded-lg border border-[var(--border-line)] bg-transparent px-2.5 py-2">
                  <option value="formal">Formal</option>
                  <option value="polite">Polite</option>
                  <option value="assertive">Assertive</option>
                  <option value="professional">Executive Professional</option>
                </select>
                <select value={emailLang} onChange={(e) => setEmailLang(e.target.value)} className="rounded-lg border border-[var(--border-line)] bg-transparent px-2.5 py-2">
                  <option value="en">English</option>
                  <option value="hi">Hindi (हिन्दी)</option>
                </select>
                <button
                  type="button"
                  disabled={generatingEmail}
                  onClick={() => generateWithAI()}
                  className="col-span-2 inline-flex items-center justify-center gap-1.5 rounded-lg bg-emerald-700 text-white px-3 py-2 font-semibold hover:bg-emerald-800 disabled:opacity-60"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  {generatingEmail ? "Generating via Gemini..." : "Generate / Regenerate with AI"}
                </button>
              </div>
              <div className="flex flex-wrap gap-2 text-[11px]">
                <button type="button" disabled={generatingEmail} onClick={() => generateWithAI("shorter")} className="rounded-md border border-[var(--border-line)] px-2.5 py-1 hover:border-emerald-600/50 disabled:opacity-50">
                  Make Shorter
                </button>
                <button type="button" disabled={generatingEmail} onClick={() => generateWithAI("professional")} className="rounded-md border border-[var(--border-line)] px-2.5 py-1 hover:border-emerald-600/50 disabled:opacity-50">
                  Make More Professional
                </button>
                <button type="button" onClick={copyEmail} className="rounded-md border border-[var(--border-line)] px-2.5 py-1 hover:border-emerald-600/50">
                  {copied ? "Copied ✓" : "Copy Email"}
                </button>
              </div>
              {emailSource && (
                <p className="font-mono text-[11px] text-emerald-700 dark:text-emerald-300">{emailSource}</p>
              )}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                <input value={recipientEmail} onChange={(e) => setRecipientEmail(e.target.value)} placeholder="To: accounts@supplier.com" className="rounded-lg border border-[var(--border-line)] bg-transparent px-3 py-2" />
                <input value={ccEmail} onChange={(e) => setCcEmail(e.target.value)} placeholder="CC: finance@yourcompany.in" className="rounded-lg border border-[var(--border-line)] bg-transparent px-3 py-2" />
              </div>
              <input
                value={draftSubject}
                onChange={(e) => setDraftSubject(e.target.value)}
                placeholder="Subject line"
                className="w-full rounded-lg border border-[var(--border-line)] bg-transparent px-3 py-2 text-xs font-medium"
              />
              <textarea
                rows={8}
                value={draftBody}
                onChange={(e) => setDraftBody(e.target.value)}
                className="w-full rounded-xl border border-[var(--border-line)] bg-[var(--surface-subtle)] p-3 font-mono text-xs outline-none focus:border-emerald-600"
              />
              <input
                value={supplierResp}
                onChange={(e) => setSupplierResp(e.target.value)}
                placeholder="Supplier response notes..."
                className="w-full rounded-lg border border-[var(--border-line)] bg-transparent px-3 py-2 text-xs"
              />
              <div className="flex flex-wrap justify-between gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => downloadPdf(editing)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-line)] px-3 py-1.5 text-xs font-medium"
                >
                  <FileText className="h-3.5 w-3.5" /> Download PDF
                </button>
                <div className="flex gap-2">
                  <button onClick={() => setEditing(null)} className="rounded-lg border border-[var(--border-line)] px-4 py-1.5 text-xs">Cancel</button>
                  <button
                    onClick={() =>
                      updateStage(editing.recovery_case.id, { dispute_subject: draftSubject, dispute_body: draftBody, supplier_response: supplierResp }, `Saved draft for ${editing.finding_code}`)
                    }
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[#0E1621] text-white px-4 py-1.5 text-xs font-semibold"
                  >
                    <Save className="h-3.5 w-3.5" /> Save Changes
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
