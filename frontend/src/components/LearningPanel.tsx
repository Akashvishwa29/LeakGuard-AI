"use client";

import { useState } from "react";
import { apiFetch, formatINR } from "../lib/api";

type Review = {
  id: number; invoice: string; supplier: string; category: string; similar: number;
  reason: string; note: string; state: string;
  evaluation: { baseline: string; alternative: string | null; controls?: {label:string;passed:boolean}[];
    benchmark?: number; failures?: number };
};
export type Learning = { configured:boolean; delivered:number; pending:number;
  items: Review[]; exclusions: {invoice:string;rule:number}[] };

export function LearningPanel({data, refresh}: {data:Learning; refresh:()=>Promise<void>}) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  async function decide(path:string) {
    setBusy(true);
    setMessage("");
    try {
      await apiFetch(path === "run" ? "/api/investigations/run" : "/api/learning/" + path, {method:"POST"});
      await refresh();
      setMessage(path === "run" ? "Investigation complete. Review the updated exposure above." : path === "sync" ? "Sync attempted. Check the queue below." :
        path.endsWith("reject") ? "Proposal rejected. Your correction is still recorded." :
        "Decision saved. Run a new investigation to apply the change.");
    } catch (e) { setMessage(e instanceof Error ? e.message : "Could not save decision."); }
    finally { setBusy(false); }
  }
  const button = "rounded-lg border border-[var(--border-line)] px-3 py-2 text-xs font-semibold disabled:opacity-50";
  return (
    <section className="surface-card rounded-xl p-5 space-y-3 text-sm">
      <div className="flex flex-wrap justify-between items-center gap-2">
        <h2 className="font-semibold text-base">Financial Learning Engine</h2>
        <a className="text-xs font-semibold text-emerald-700 underline" href="/repeated-import.csv" download>Download practice CSV</a>
      </div>
      <p className="text-[var(--text-muted)]">Mark a false positive below. Only an owner can approve a change to future investigations.</p>
      {data.items.length > 0 && <button className={button} disabled={busy} onClick={()=>decide("run")}>{busy ? "Working…" : "Re-run investigation"}</button>}
      {message && <p role="status">{message}</p>}
      {data.exclusions.map(x => <p key={x.invoice} className="rounded-lg bg-emerald-500/10 p-3">
        Latest run · {x.invoice} counted once under approved rule #{x.rule}. Original ledger rows retained.
      </p>)}
      {!data.items.length && <p className="text-xs">No corrections yet. For practice, upload the CSV in a demo workspace, run an investigation and review LG-801.</p>}
      {data.items.map(item => {
        const e = item.evaluation;
        return <article key={item.id} className="space-y-2 border-t border-[var(--border-line)] pt-4">
          <div className="flex flex-wrap gap-2 items-center">
            <strong>#{item.id} · {item.invoice} · {item.supplier}</strong>
            <span className="rounded-full bg-slate-500/10 px-3 py-1 text-xs capitalize">{item.state}</span>
          </div>
          <p className="text-xs">{item.reason.replaceAll("_"," ")} · {item.similar} other corrections for this supplier with the same category and reason</p>
          {item.note && <p className="break-words">{item.note}</p>}
          {e.controls ? <>
            <p>Count a repeated full payment once for this supplier only when both rows match on invoice, receipt ID, bank reference, date, amount and status.</p>
            <p className="font-mono text-sm">Flagged amount {formatINR(e.baseline)} → {formatINR(e.alternative || 0)}</p>
            <details>
              <summary className="cursor-pointer text-xs font-semibold">
                {e.benchmark} benchmark cases · {e.failures} failures · {e.controls.filter(c=>c.passed).length}/{e.controls.length} payment checks passed
              </summary>
              <ul className="grid gap-1 sm:grid-cols-2 mt-2 text-xs">{e.controls.map(c => <li key={c.label}>{c.passed ? "Pass" : "Fail"} · {c.label}</li>)}</ul>
            </details>
            <div className="flex gap-2">
              {item.state === "pending" && <>
                <button disabled={busy} className={button + " bg-emerald-700 text-white"} onClick={()=>decide(item.id+"/approve")}>Approve rule</button>
                <button disabled={busy} className={button} onClick={()=>decide(item.id+"/reject")}>Reject rule</button>
              </>}
              {item.state === "active" && <button disabled={busy} className={button} onClick={()=>decide(item.id+"/revoke")}>Revoke rule</button>}
            </div>
          </> : <p className="text-xs">Correction only. The evidence does not support an automatic rule change.</p>}
        </article>;
      })}
      <div className="flex flex-wrap items-center gap-3 border-t border-[var(--border-line)] pt-3 text-xs">
        <span>TrajectDB · {data.configured ? "configured" : "offline"} · {data.delivered} batches accepted · {data.pending} queued locally</span>
        {data.configured && data.pending > 0 && <button disabled={busy} className={button} onClick={()=>decide("sync")}>Retry sync</button>}
      </div>
    </section>
  );
}
