"use client";

import React, { useEffect, useState, Suspense } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { FileText, ArrowRight } from "lucide-react";
import { AppShell } from "../../components/AppShell";
import { StatusBadge } from "../../components/ui-primitives";
import { apiFetch, categoryLabel, formatINR } from "../../lib/api";
import { useApp } from "../../components/Providers";

function EvidenceContent() {
  const { user } = useApp();
  const params = useSearchParams();
  const initialId = params.get("id");
  const [findings, setFindings] = useState<any[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<any>(null);

  useEffect(() => {
    if (!user) return;
    apiFetch("/api/findings").then((res) => {
      const list = res.findings || [];
      setFindings(list);
      if (initialId) setSelectedId(Number(initialId));
      else if (list.length > 0) setSelectedId(list[0].id);
    });
  }, [user, initialId]);

  useEffect(() => {
    if (!user || !selectedId) return;
    apiFetch(`/api/findings/${selectedId}`).then(setDetail).catch(() => {});
  }, [user, selectedId]);

  const f = detail?.finding;

  return (
    <AppShell
      title="Evidence Comparison"
      subtitle="Side-by-side audited comparison grounded in exact source documents, pages & rows."
    >
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Selector rail */}
        <div className="lg:col-span-4 space-y-2">
          {findings.map((item) => (
            <button
              key={item.id}
              onClick={() => setSelectedId(item.id)}
              className={`w-full text-left surface-card rounded-xl p-4 transition-all ${
                selectedId === item.id
                  ? "border-emerald-700 ring-1 ring-emerald-700/20"
                  : "hover:border-emerald-600/40"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="font-mono text-xs font-semibold">{item.finding_code}</span>
                <span className="font-mono text-xs font-semibold text-emerald-700">
                  {formatINR(item.difference_value)}
                </span>
              </div>
              <p className="text-xs font-medium mt-1">{categoryLabel(item.category)}</p>
              <p className="text-[11px] text-[var(--text-muted)] truncate">{item.supplier}</p>
            </button>
          ))}
          {findings.length === 0 && (
            <div className="surface-card rounded-xl p-6 text-center text-xs text-[var(--text-muted)]">
              No findings available yet.
            </div>
          )}
        </div>

        {/* Receipt-styled side-by-side diff */}
        <div className="lg:col-span-8">
          {f ? (
            <div className="space-y-5">
              <div className="surface-card rounded-2xl overflow-hidden">
                <div className="bg-[#0E1621] text-white px-6 py-4 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="font-mono text-[10px] uppercase tracking-widest text-slate-400">
                      Audited Evidence Dossier · {f.finding_code}
                    </p>
                    <h2 className="text-lg font-semibold mt-0.5">
                      {categoryLabel(f.category)} — {f.supplier}
                    </h2>
                  </div>
                  <StatusBadge status={f.verification_status} />
                </div>

                <div className="p-6 space-y-6">
                  {/* Side by Side Receipt Comparison */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div className="rounded-xl border border-emerald-600/25 bg-emerald-500/5 p-5">
                      <p className="font-mono text-[10px] uppercase tracking-wider text-emerald-800 dark:text-emerald-300">
                        Expected (Contract / GRN / Invoice)
                      </p>
                      <p className="font-mono text-3xl font-semibold mt-2 tabular-nums">
                        {formatINR(f.expected_value)}
                      </p>
                    </div>
                    <div className="rounded-xl border border-rose-500/25 bg-rose-500/5 p-5">
                      <p className="font-mono text-[10px] uppercase tracking-wider text-rose-700 dark:text-rose-300">
                        Actual (Billed / Paid / Pending)
                      </p>
                      <p className="font-mono text-3xl font-semibold mt-2 tabular-nums">
                        {formatINR(f.actual_value)}
                      </p>
                    </div>
                  </div>

                  <div className="rounded-xl bg-[var(--surface-subtle)] border border-[var(--border-line)] p-4 flex items-center justify-between">
                    <span className="text-xs font-medium">Deterministic Decimal Difference</span>
                    <span className="font-mono text-lg font-semibold text-emerald-700 tabular-nums">
                      {formatINR(f.difference_value)}
                    </span>
                  </div>

                  <div>
                    <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)] mb-1">
                      Verification Explanation
                    </p>
                    <p className="text-sm leading-relaxed">{f.explanation}</p>
                  </div>

                  <div className="rounded-xl border border-[var(--border-line)] p-4 flex items-start gap-3">
                    <FileText className="h-4 w-4 text-emerald-700 mt-0.5 shrink-0" />
                    <div className="min-w-0">
                      <p className="font-mono text-[10px] uppercase text-[var(--text-muted)]">
                        Exact Source Citation
                      </p>
                      <p className="font-mono text-xs mt-1 break-all">{f.source_reference}</p>
                    </div>
                  </div>

                  <div className="flex items-center justify-between pt-2 border-t border-[var(--border-line)]">
                    <p className="text-xs text-[var(--text-muted)]">
                      Recommended: <span className="text-[var(--text-primary)] font-medium">{f.recommended_action}</span>
                    </p>
                    <Link
                      href="/recovery"
                      className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 text-white px-4 py-2 text-xs font-semibold hover:bg-emerald-800 shrink-0"
                    >
                      Open Recovery Draft <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  </div>
                </div>
              </div>

              {/* Related ledger rows */}
              {(detail?.related_records || []).length > 0 && (
                <div className="surface-card rounded-2xl overflow-hidden">
                  <div className="px-5 py-3 border-b border-[var(--border-line)] font-semibold text-xs">
                    Matched Underlying Ledger Records
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-[var(--surface-subtle)] font-mono text-[10px] text-[var(--text-muted)]">
                        <tr>
                          <th className="px-4 py-2">Type</th>
                          <th className="px-3 py-2">Ref</th>
                          <th className="px-3 py-2">Date</th>
                          <th className="px-3 py-2 text-right">Qty</th>
                          <th className="px-3 py-2 text-right">Amount</th>
                          <th className="px-3 py-2">Page / Row</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--border-line)]">
                        {detail.related_records.map((r: any) => (
                          <tr key={r.id}>
                            <td className="px-4 py-2 font-mono uppercase">{r.entry_type}</td>
                            <td className="px-3 py-2 font-mono">{r.reference_id}</td>
                            <td className="px-3 py-2 font-mono">{r.entry_date}</td>
                            <td className="px-3 py-2 font-mono text-right">{r.quantity}</td>
                            <td className="px-3 py-2 font-mono text-right">{formatINR(r.amount)}</td>
                            <td className="px-3 py-2 font-mono text-[var(--text-muted)]">
                              P{r.source_page} / R{r.source_row}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="surface-card rounded-2xl p-12 text-center text-sm text-[var(--text-muted)]">
              Select a finding on the left to inspect its evidence.
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}

export default function EvidencePage() {
  return (
    <Suspense fallback={<div className="p-8 text-sm">Loading evidence...</div>}>
      <EvidenceContent />
    </Suspense>
  );
}
