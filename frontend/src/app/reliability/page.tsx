"use client";

import React, { useEffect, useState, useCallback } from "react";
import { Play, ShieldCheck, Activity, CheckCircle2, RefreshCw, Sparkles } from "lucide-react";
import { AppShell } from "../../components/AppShell";
import { apiFetch } from "../../lib/api";
import { useApp } from "../../components/Providers";

export default function ReliabilityPage() {
  const { user } = useApp();
  const [obs, setObs] = useState<any>(null);
  const [ai, setAi] = useState<any>(null);
  const [runs, setRuns] = useState<any[]>([]);
  const [running, setRunning] = useState(false);
  const [verifyingAi, setVerifyingAi] = useState(false);

  const load = useCallback(async () => {
    try {
      const [o, h] = await Promise.all([
        apiFetch("/api/observability/status"),
        apiFetch("/api/evaluation/history"),
      ]);
      setObs(o);
      setAi(o.ai_status);
      setRuns(h.runs || []);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    if (user) load();
  }, [user, load]);

  const runEval = async () => {
    setRunning(true);
    try {
      await apiFetch("/api/evaluation/run", { method: "POST" });
      await load();
    } finally {
      setRunning(false);
    }
  };

  const verifyGemini = async () => {
    setVerifyingAi(true);
    try {
      const res = await apiFetch("/api/ai/verify", { method: "POST" });
      setAi(res);
    } finally {
      setVerifyingAi(false);
    }
  };

  const latest = runs[0];
  const ext = latest?.metrics || {};
  const failedCases = latest?.failed_cases || [];

  return (
    <AppShell
      title="Agent Activity & Reliability"
      subtitle="AI connection telemetry, Future AGI observability adapter & 105-case evaluation benchmark."
      actions={
        <button
          onClick={runEval}
          disabled={running}
          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 text-white px-4 py-1.5 text-xs font-semibold hover:bg-emerald-800 disabled:opacity-60"
        >
          <Play className="h-3.5 w-3.5" />
          {running ? "Running 105 Cases..." : "Run Evaluation Suite"}
        </button>
      }
    >
      <div className="space-y-6">
        {/* AI Connection Status Panel */}
        <div className="surface-card rounded-2xl p-6 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex items-center gap-2.5">
              <Sparkles className="h-5 w-5 text-emerald-700" />
              <div>
                <p className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                  AI Provider Connection Status
                </p>
                <h3 className="text-base font-semibold">
                  {ai?.connection_status || "Local Rules Engine"}
                </h3>
              </div>
            </div>
            <button
              onClick={verifyGemini}
              disabled={verifyingAi}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-line)] px-3 py-1.5 text-xs font-medium hover:border-emerald-600/50 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${verifyingAi ? "animate-spin" : ""}`} />
              Verify Gemini Connection
            </button>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 font-mono text-xs">
            <div className="rounded-xl bg-[var(--surface-subtle)] p-3">
              <p className="text-[10px] text-[var(--text-muted)] uppercase">Active Provider</p>
              <p className="font-semibold mt-0.5">{ai?.active_provider || "Local Deterministic Engine"}</p>
            </div>
            <div className="rounded-xl bg-[var(--surface-subtle)] p-3">
              <p className="text-[10px] text-[var(--text-muted)] uppercase">Active Model</p>
              <p className="font-semibold mt-0.5">{ai?.active_model || "gemini-2.0-flash"}</p>
            </div>
            <div className="rounded-xl bg-[var(--surface-subtle)] p-3">
              <p className="text-[10px] text-[var(--text-muted)] uppercase">Last Latency</p>
              <p className="font-semibold mt-0.5">{ai?.last_latency_ms != null ? `${ai.last_latency_ms} ms` : "—"}</p>
            </div>
            <div className="rounded-xl bg-[var(--surface-subtle)] p-3">
              <p className="text-[10px] text-[var(--text-muted)] uppercase">Tokens Used</p>
              <p className="font-semibold mt-0.5">{ai?.token_usage?.total_tokens ?? 0}</p>
            </div>
          </div>
        </div>

        {/* Future AGI Adapter Status Banner */}
        <div className="surface-card rounded-2xl p-6 flex flex-wrap items-start justify-between gap-4 border-amber-600/30">
          <div className="space-y-1">
            <p className="font-mono text-[10px] uppercase tracking-widest text-amber-700 dark:text-amber-300">
              Future AGI Integration Adapter
            </p>
            <h3 className="text-lg font-semibold">
              {obs?.observer?.future_agi_status || "Awaiting Future AGI credentials"}
            </h3>
            <p className="text-xs text-[var(--text-muted)] max-w-2xl">
              Active backend: <code className="font-mono">{obs?.observer?.active_backend || "LocalObserver"}</code>.
              Sensitive PII and monetary amounts are redacted before external tracing. Configure{" "}
              <code className="font-mono">FUTURE_AGI_ENABLED=true</code>, <code className="font-mono">FI_API_KEY</code>, and{" "}
              <code className="font-mono">FI_SECRET_KEY</code> in <code className="font-mono">.env</code> to enable cloud tracing.
            </p>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-600/30 bg-amber-500/10 px-3 py-1 font-mono text-xs text-amber-800 dark:text-amber-200">
            <ShieldCheck className="h-3.5 w-3.5" />
            {obs?.observer?.verified_connection ? "Verified" : "Local Fallback Active"}
          </span>
        </div>

        {/* Real 105-Case Metrics */}
        {latest && (
          <div className="space-y-4">
            <div className="flex items-center justify-between text-xs font-mono text-[var(--text-muted)]">
              <span>Dataset: {ext.dataset_version || "v2.0"} ({latest.dataset_size} cases, {ext.held_out_size || 0} held-out)</span>
              <span>Failed Cases: {failedCases.length}</span>
            </div>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 font-mono">
              {[
                ["Precision", latest.precision.toFixed(3)],
                ["Recall", latest.recall.toFixed(3)],
                ["F1 Score", latest.f1_score.toFixed(3)],
                ["False Positive Rate", `${(latest.false_positive_rate * 100).toFixed(1)}%`],
                ["Calc Accuracy", `${(latest.financial_calc_accuracy * 100).toFixed(1)}%`],
                ["Classification Acc", ext.classification_accuracy != null ? `${(ext.classification_accuracy * 100).toFixed(1)}%` : "—"],
                ["Avg Latency", `${latest.avg_latency_ms} ms`],
                ["P95 Latency", ext.p95_latency_ms != null ? `${ext.p95_latency_ms} ms` : "—"],
              ].map(([label, val]) => (
                <div key={label} className="surface-card rounded-xl p-4">
                  <p className="text-[10px] uppercase text-[var(--text-muted)]">{label}</p>
                  <p className="text-2xl font-semibold text-emerald-700 mt-1">{val}</p>
                </div>
              ))}
            </div>

            {failedCases.length > 0 && (
              <div className="surface-card rounded-2xl overflow-hidden">
                <div className="px-6 py-3 border-b border-[var(--border-line)] text-xs font-semibold text-amber-800 dark:text-amber-300">
                  Honest Failed Cases ({failedCases.length})
                </div>
                <div className="divide-y divide-[var(--border-line)]">
                  {failedCases.map((fc: any) => (
                    <div key={fc.case_id} className="px-6 py-3 text-xs font-mono flex items-center justify-between gap-4">
                      <span>{fc.case_id} · {fc.category} ({fc.split})</span>
                      <span className="text-rose-600">
                        expected={String(fc.expected_flagged)}, actual={String(fc.actual_flagged)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Local Redacted Trace Log */}
        <div className="surface-card rounded-2xl overflow-hidden">
          <div className="px-6 py-4 border-b border-[var(--border-line)] flex items-center gap-2">
            <Activity className="h-4 w-4 text-emerald-700" />
            <h3 className="text-[15px] font-semibold">Recent Redacted Trace Spans</h3>
          </div>
          <div className="divide-y divide-[var(--border-line)] max-h-80 overflow-y-auto">
            {(obs?.recent_traces || []).length === 0 ? (
              <div className="p-8 text-center text-xs text-[var(--text-muted)]">
                No trace spans logged yet. Run an investigation to generate redacted telemetry.
              </div>
            ) : (
              obs.recent_traces.map((t: any, i: number) => (
                <div key={i} className="px-6 py-3 flex items-center justify-between gap-4 text-xs font-mono">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-700 shrink-0" />
                    <span className="font-semibold truncate">{t.tool_name || t.type}</span>
                    <span className="text-[var(--text-muted)] truncate">{t.trace_id}</span>
                  </div>
                  <span className="text-[var(--text-muted)] shrink-0">
                    {t.duration_ms != null ? `${t.duration_ms}ms` : t.status || ""}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
