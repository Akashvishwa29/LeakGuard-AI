"use client";

import React, { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { useAutoAnimate } from "@formkit/auto-animate/react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import {
  Play,
  Database,
  ArrowUpRight,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { AppShell } from "../../components/AppShell";
import { LeakFlowRibbon } from "../../components/LeakFlowRibbon";
import { NumberTicker, StatusBadge, SkeletonCard } from "../../components/ui-primitives";
import { investigate } from "../../lib/investigation";
import { useApp } from "../../components/Providers";
import { apiFetch, categoryLabel, formatINR } from "../../lib/api";

export default function DashboardPage() {
  const { user, business } = useApp();
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState("");
  const [tableRef] = useAutoAnimate();

  const loadSummary = useCallback(async () => {
    try {
      const res = await apiFetch("/api/dashboard/summary");
      setData(res);
    } catch {
      // retry once auth initializes
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (user) loadSummary();
  }, [user, loadSummary]);

  const handleLoadSample = async () => {
    if (!window.confirm("Replace this demo workspace’s records and recovery history with sample data?")) return;
    setBusy(true);
    setToast("");
    try {
      const res = await apiFetch("/api/demo/load", { method: "POST" });
      setToast(
        `Loaded ${res.rows_ingested} transactions · Found ${res.findings_count} discrepancies (${res.potential_formatted})`
      );
      await loadSummary();
    } catch (e: any) {
      setToast(e.message);
    } finally {
      setBusy(false);
    }
  };

  const [stages, setStages] = useState<string[]>([]);
  const handleRunAudit = async (simulate = false) => {
    setStages([]);
    setBusy(true);
    setToast("");
    try {
      const res = await investigate(simulate, state => setStages(prev => [...prev, state]), () => {});
      setToast(`Investigation #${res.investigation_id} complete in ${res.duration_ms}ms`);
      await loadSummary();
    } catch (e: any) {
      setToast(e.message);
    } finally {
      setBusy(false);
    }
  };

  const metrics = data?.metrics || {
    potential_exposure: 0,
    verified_exposure: 0,
    prevented_losses: 0,
    pending_recovery: 0,
    confirmed_recovery: 0,
  };

  return (
    <AppShell
      title="Executive Dashboard"
      subtitle={business?.name || "Loading workspace..."}
      actions={
        <div className="flex items-center gap-2">
          {business?.is_demo && <button
            onClick={handleLoadSample}
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-line)] bg-[var(--surface-card)] px-3 py-1.5 text-xs font-medium hover:border-emerald-600/50 transition-colors disabled:opacity-50"
          >
            <Database className="h-3.5 w-3.5 text-emerald-700" />
            Load Sample Business
          </button>}
          <button
            onClick={() => handleRunAudit()}
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 text-white px-3.5 py-1.5 text-xs font-semibold hover:bg-emerald-800 transition-colors disabled:opacity-50"
          >
            {busy ? <RefreshCw className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
            Run Investigation
          </button>
        </div>
      }
    >
      {(business?.is_demo || stages.length > 0) && (
        <div className="mb-4 flex flex-wrap items-center gap-3 text-xs">
          {business?.is_demo && <button disabled={busy} onClick={() => handleRunAudit(true)}
            className="rounded-lg border border-amber-600 px-3 py-2 font-semibold disabled:opacity-50">
            Simulate Interruption
          </button>}
          {stages.length > 0 && <span role="status">Omega · {stages.join(" → ")}</span>}
        </div>
      )}
      {toast && (
        <div className="mb-5 rounded-xl border border-emerald-600/30 bg-emerald-500/10 px-4 py-2.5 text-xs font-medium text-emerald-800 dark:text-emerald-200 flex items-center justify-between">
          <span>{toast}</span>
          <button onClick={() => setToast("")} className="opacity-60 hover:opacity-100">
            Dismiss
          </button>
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-5 gap-4">
          {[...Array(5)].map((_, i) => (
            <SkeletonCard key={i} />
          ))}
        </div>
      ) : (
        <div className="space-y-6">
          {/* 5 Separate Financial Exposure Metrics */}
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
            {[
              { label: "Potential Exposure", value: metrics.potential_exposure, accent: true, sub: `${data?.counts?.findings || 0} active findings` },
              { label: "Verified Exposure", value: metrics.verified_exposure, sub: `${data?.counts?.verified_findings || 0} evidence-backed` },
              { label: "Prevented Losses", value: metrics.prevented_losses, sub: "Held before payout" },
              { label: "Pending Recovery", value: metrics.pending_recovery, sub: "Awaiting supplier/owner" },
              { label: "Confirmed Recovery", value: metrics.confirmed_recovery, sub: "Settled back to bank" },
            ].map((card) => (
              <div
                key={card.label}
                className={`surface-card rounded-2xl p-4.5 p-5 flex flex-col justify-between ${
                  card.accent ? "border-emerald-700/40 ring-1 ring-emerald-700/10" : ""
                }`}
              >
                <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-[var(--text-muted)]">
                  {card.label}
                </p>
                <p className="text-2xl font-semibold tracking-tight mt-2">
                  <NumberTicker value={card.value} />
                </p>
                <p className="text-[11px] text-[var(--text-muted)] mt-1">{card.sub}</p>
              </div>
            ))}
          </div>

          {/* Signature Reconciliation Flow Ribbon */}
          <LeakFlowRibbon
            totalExposure={metrics.potential_exposure}
            categories={data?.category_breakdown || []}
          />

          {/* Charts & Reliability */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <div className="surface-card rounded-2xl p-6 lg:col-span-7">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-[var(--text-muted)]">
                    Supplier Exposure
                  </p>
                  <h3 className="text-[15px] font-semibold mt-0.5">
                    Discrepancies by Vendor (INR)
                  </h3>
                </div>
                <Link
                  href="/suppliers"
                  className="text-xs font-medium text-emerald-700 hover:underline inline-flex items-center gap-0.5"
                >
                  View all <ArrowUpRight className="h-3.5 w-3.5" />
                </Link>
              </div>
              <div className="h-64">
                {(data?.supplier_exposure || []).length === 0 ? (
                  <div className="h-full flex items-center justify-center text-sm text-[var(--text-muted)]">
                    No supplier discrepancies yet. Upload documents to investigate.
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={data.supplier_exposure}
                      layout="vertical"
                      margin={{ left: 10, right: 20, top: 4, bottom: 4 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(100,116,139,0.18)" horizontal={false} />
                      <XAxis type="number" tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${v}`} />
                      <YAxis
                        type="category"
                        dataKey="supplier"
                        width={145}
                        tick={{ fontSize: 11 }}
                      />
                      <Tooltip formatter={(v: any) => formatINR(v)} />
                      <Bar dataKey="amount" fill="#047857" radius={[0, 6, 6, 0]} barSize={22} />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            </div>

            <div className="surface-card rounded-2xl p-6 lg:col-span-5 flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between">
                  <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-[var(--text-muted)]">
                    Agent Reliability
                  </p>
                  <ShieldCheck className="h-4 w-4 text-emerald-700" />
                </div>
                <h3 className="text-[15px] font-semibold mt-0.5">
                  Verification & Observability
                </h3>

                <div className="grid grid-cols-2 gap-3 mt-4 font-mono">
                  <div className="rounded-xl bg-[var(--surface-subtle)] p-3.5">
                    <p className="text-[10px] text-[var(--text-muted)] uppercase">Transactions</p>
                    <p className="text-xl font-semibold mt-0.5">{data?.counts?.transactions || 0}</p>
                  </div>
                  <div className="rounded-xl bg-[var(--surface-subtle)] p-3.5">
                    <p className="text-[10px] text-[var(--text-muted)] uppercase">Tools Executed</p>
                    <p className="text-xl font-semibold mt-0.5">
                      {data?.latest_investigation?.tools_executed_count || 0}/14
                    </p>
                  </div>
                  <div className="rounded-xl bg-[var(--surface-subtle)] p-3.5">
                    <p className="text-[10px] text-[var(--text-muted)] uppercase">Eval F1 Score</p>
                    <p className="text-xl font-semibold mt-0.5 text-emerald-700">
                      {data?.latest_eval ? data.latest_eval.f1_score.toFixed(2) : "—"}
                    </p>
                  </div>
                  <div className="rounded-xl bg-[var(--surface-subtle)] p-3.5">
                    <p className="text-[10px] text-[var(--text-muted)] uppercase">Calc Accuracy</p>
                    <p className="text-xl font-semibold mt-0.5 text-emerald-700">
                      {data?.latest_eval
                        ? `${Math.round(data.latest_eval.financial_calc_accuracy * 100)}%`
                        : "—"}
                    </p>
                  </div>
                </div>
              </div>

              <div className="mt-5 rounded-xl border border-amber-600/25 bg-amber-500/10 px-3.5 py-2.5 flex items-center justify-between text-xs">
                <span className="font-mono text-amber-800 dark:text-amber-300">
                  {data?.observability?.future_agi_status || "Awaiting Future AGI credentials"}
                </span>
                <Link href="/reliability" className="font-semibold underline text-amber-900 dark:text-amber-200">
                  Details
                </Link>
              </div>
            </div>
          </div>

          {/* Verified Financial Findings Table */}
          <div className="surface-card rounded-2xl overflow-hidden">
            <div className="px-6 py-4 border-b border-[var(--border-line)] flex items-center justify-between">
              <div>
                <h3 className="text-[15px] font-semibold">Recent Financial Findings</h3>
                <p className="text-xs text-[var(--text-muted)]">
                  Calculated dynamically with Python Decimal and tied to exact document citations.
                </p>
              </div>
              <Link
                href="/discrepancies"
                className="text-xs font-medium text-emerald-700 hover:underline inline-flex items-center gap-0.5"
              >
                All Discrepancies <ArrowUpRight className="h-3.5 w-3.5" />
              </Link>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-[var(--surface-subtle)] font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                  <tr>
                    <th className="px-6 py-3">ID</th>
                    <th className="px-4 py-3">Category</th>
                    <th className="px-4 py-3">Supplier</th>
                    <th className="px-4 py-3">Invoice</th>
                    <th className="px-4 py-3 text-right">Difference</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-6 py-3 text-right">Evidence</th>
                  </tr>
                </thead>
                <tbody ref={tableRef} className="divide-y divide-[var(--border-line)]">
                  {(data?.recent_findings || []).length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-6 py-10 text-center text-sm text-[var(--text-muted)]">
                        No findings yet. Upload records and run an investigation.
                      </td>
                    </tr>
                  ) : (
                    data.recent_findings.map((f: any) => (
                      <tr key={f.id} className="hover:bg-[var(--surface-subtle)]/50 transition-colors">
                        <td className="px-6 py-3.5 font-mono text-xs font-semibold">
                          {f.finding_code}
                        </td>
                        <td className="px-4 py-3.5 text-xs font-medium">
                          {categoryLabel(f.category)}
                        </td>
                        <td className="px-4 py-3.5 text-xs">{f.supplier}</td>
                        <td className="px-4 py-3.5 font-mono text-xs text-[var(--text-muted)]">
                          {f.invoice_reference}
                        </td>
                        <td className="px-4 py-3.5 font-mono text-xs font-semibold text-right tabular-nums">
                          {formatINR(f.difference_value)}
                        </td>
                        <td className="px-4 py-3.5">
                          <StatusBadge status={f.verification_status} />
                        </td>
                        <td className="px-6 py-3.5 text-right">
                          <Link
                            href={`/evidence?id=${f.id}`}
                            className="text-xs font-medium text-emerald-700 hover:underline"
                          >
                            Inspect →
                          </Link>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
