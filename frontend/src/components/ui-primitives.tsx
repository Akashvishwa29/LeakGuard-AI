"use client";

import { useEffect, useState } from "react";
import { cn } from "../lib/api";

export function StatusBadge({ status }: { status: string }) {
  const s = (status || "").toLowerCase();
  const styles =
    s.includes("verified") || s === "recovered" || s === "completed"
      ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border-emerald-600/20"
      : s.includes("potential") || s === "pending_supplier" || s === "approved"
      ? "bg-amber-500/10 text-amber-700 dark:text-amber-300 border-amber-600/20"
      : s.includes("review") || s === "dispute_drafted"
      ? "bg-sky-500/10 text-sky-700 dark:text-sky-300 border-sky-600/20"
      : s.includes("rejected") || s === "error" || s.includes("insufficient")
      ? "bg-rose-500/10 text-rose-700 dark:text-rose-300 border-rose-600/20"
      : "bg-slate-500/10 text-slate-700 dark:text-slate-300 border-slate-500/20";

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium tracking-tight whitespace-nowrap",
        styles
      )}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {status}
    </span>
  );
}

export function NumberTicker({
  value,
  prefix = "₹",
  decimals = 2,
  className = "",
}: {
  value: number;
  prefix?: string;
  decimals?: number;
  className?: string;
}) {
  const [display, setDisplay] = useState(0);

  useEffect(() => {
    const start = display;
    const end = Number(value || 0);
    if (Math.abs(end - start) < 0.01) {
      setDisplay(end);
      return;
    }
    const duration = 650;
    const t0 = performance.now();
    let raf = 0;
    const step = (now: number) => {
      const p = Math.min(1, (now - t0) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      setDisplay(start + (end - start) * eased);
      if (p < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [value]);

  const formatted = new Intl.NumberFormat("en-IN", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(display);

  return (
    <span className={cn("tabular-nums", className)}>
      {prefix}
      {formatted}
    </span>
  );
}

export function SkeletonCard({ className = "h-28" }: { className?: string }) {
  return (
    <div
      className={cn(
        "surface-card rounded-xl animate-pulse bg-black/[0.03] dark:bg-white/[0.03]",
        className
      )}
    />
  );
}
