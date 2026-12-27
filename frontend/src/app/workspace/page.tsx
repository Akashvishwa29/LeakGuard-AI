"use client";

import React, { useEffect, useState, useRef } from "react";
import { useAutoAnimate } from "@formkit/auto-animate/react";
import { Play, CheckCircle2, Loader2, Clock, Terminal } from "lucide-react";
import { AppShell } from "../../components/AppShell";
import { API_BASE, apiFetch, getToken, formatINR } from "../../lib/api";
import { useApp } from "../../components/Providers";

export default function WorkspacePage() {
  const { user } = useApp();
  const [events, setEvents] = useState<any[]>([]);
  const [meta, setMeta] = useState<any>(null);
  const [running, setRunning] = useState(false);
  const [feedRef] = useAutoAnimate();
  const esRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!user) return;
    apiFetch("/api/investigations/latest")
      .then((res) => {
        setMeta(res.investigation);
        setEvents(res.events || []);
      })
      .catch(() => {});
    return () => {
      esRef.current?.abort();
    };
  }, [user]);

  const [streamError, setStreamError] = useState("");
  const startLiveStream = async () => {
    const token = getToken();
    if (!token) return;
    esRef.current?.abort();
    const controller = new AbortController();
    esRef.current = controller;
    setEvents([]);
    setStreamError("");
    setRunning(true);
    try {
      const res = await fetch(API_BASE + "/api/investigations/stream", {
        method: "POST",
        headers: { Authorization: "Bearer " + token },
        signal: controller.signal,
      });
      if (!res.ok || !res.body) throw new Error("Stream unavailable");
      const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
      let pending = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) throw new Error("Incomplete stream");
        pending += value;
        const blocks = pending.split(/\r?\n\r?\n/);
        pending = blocks.pop() || "";
        for (const block of blocks) {
          const type = block.match(/^event: (.+)$/m)?.[1];
          const line = block.match(/^data: (.+)$/m)?.[1];
          if (!line) continue;
          const data = JSON.parse(line);
          if (type === "tool_event") setEvents(prev => [...prev, data]);
          if (type === "done") { setMeta(data); return; }
          if (type === "error") throw new Error("Investigation failed");
        }
      }
    } catch {
      if (!controller.signal.aborted) setStreamError("Stream interrupted. Check the latest investigation before retrying.");
    } finally {
      if (esRef.current === controller) setRunning(false);
    }
  };

  return (
    <AppShell
      title="AI Investigation Workspace"
      subtitle="Live Server-Sent Events stream of all 14 autonomous investigation tools."
      actions={
        <button
          onClick={startLiveStream}
          disabled={running}
          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 text-white px-4 py-1.5 text-xs font-semibold hover:bg-emerald-800 transition-colors disabled:opacity-60"
        >
          {running ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
          {running ? "Streaming Tools..." : "Start Live Investigation"}
        </button>
      }
    >
      <div className="space-y-6">
        {streamError && <p role="alert">{streamError}</p>}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 font-mono">
          <div className="surface-card rounded-xl p-4">
            <p className="text-[10px] uppercase text-[var(--text-muted)]">Status</p>
            <p className="text-sm font-semibold mt-1 text-emerald-700">
              {running ? "RUNNING (SSE)" : meta?.status || "IDLE"}
            </p>
          </div>
          <div className="surface-card rounded-xl p-4">
            <p className="text-[10px] uppercase text-[var(--text-muted)]">AI Planner</p>
            <p className="text-sm font-semibold mt-1 truncate">
              {meta?.ai_provider || "Local Deterministic"}
            </p>
          </div>
          <div className="surface-card rounded-xl p-4">
            <p className="text-[10px] uppercase text-[var(--text-muted)]">Potential Exposure</p>
            <p className="text-sm font-semibold mt-1">
              {formatINR(meta?.potential_exposure || 0)}
            </p>
          </div>
          <div className="surface-card rounded-xl p-4">
            <p className="text-[10px] uppercase text-[var(--text-muted)]">Total Duration</p>
            <p className="text-sm font-semibold mt-1">{meta?.duration_ms ?? 0} ms</p>
          </div>
        </div>

        {(meta?.missing_documents || []).length > 0 && (
          <div className="surface-card rounded-xl border-amber-600/30 bg-amber-500/5 p-4 text-xs">
            <p className="font-mono text-[10px] uppercase text-amber-800 dark:text-amber-300 font-semibold mb-1.5">
              Missing Supporting Documents Requested by Agent
            </p>
            <ul className="list-disc list-inside space-y-0.5 text-[var(--text-muted)]">
              {meta.missing_documents.map((md: string, idx: number) => (
                <li key={idx}>{md}</li>
              ))}
            </ul>
          </div>
        )}

        {/* Live 14-Tool Execution Timeline */}
        <div className="surface-card rounded-2xl overflow-hidden">
          <div className="px-6 py-4 border-b border-[var(--border-line)] flex items-center gap-2">
            <Terminal className="h-4 w-4 text-emerald-700" />
            <h3 className="text-[15px] font-semibold">Real-Time Tool Execution Log</h3>
          </div>
          <div ref={feedRef} className="divide-y divide-[var(--border-line)]">
            {events.length === 0 ? (
              <div className="p-10 text-center text-sm text-[var(--text-muted)]">
                Click <strong>Start Live Investigation</strong> to watch all 14 deterministic tools execute in real time.
              </div>
            ) : (
              events.map((e, i) => (
                <div
                  key={`${e.tool_name}-${i}`}
                  className="px-6 py-4 flex items-start justify-between gap-4 hover:bg-[var(--surface-subtle)]/40"
                >
                  <div className="flex items-start gap-3 min-w-0">
                    <div className="mt-0.5 h-6 w-6 rounded-full bg-emerald-500/10 text-emerald-700 flex items-center justify-center shrink-0">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                    </div>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-semibold">
                          {String(e.step_index || i + 1).padStart(2, "0")}. {e.tool_name}()
                        </span>
                        <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-[var(--surface-subtle)] text-[var(--text-muted)]">
                          {e.phase}
                        </span>
                        <span className={`font-mono text-[10px] px-2 py-0.5 rounded ${
                          e.status === "skipped"
                            ? "bg-slate-500/10 text-slate-600 dark:text-slate-300"
                            : "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                        }`}>
                          {e.status === "skipped" ? "Skipped (Not Needed)" : "Mandatory Verification"}
                        </span>
                      </div>
                      <p className="text-xs text-[var(--text-muted)] mt-1">{e.summary}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-1 font-mono text-[11px] text-[var(--text-muted)] shrink-0">
                    <Clock className="h-3 w-3" />
                    {e.duration_ms}ms
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
