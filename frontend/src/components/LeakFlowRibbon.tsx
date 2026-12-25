"use client";

import React from "react";
import { motion } from "framer-motion";
import { formatINR } from "../lib/api";

interface CategoryItem {
  category: string;
  key: string;
  amount: number;
}

const COLORS: Record<string, string> = {
  duplicate_payment: "#047857",
  missing_delivery: "#0F766E",
  pending_refund: "#B45309",
  overcharging: "#334155",
  math_error: "#9F1239",
};

/**
 * Editorial SVG money-flow reconciliation ribbon.
 * Visualizes Purchase Orders → Deliveries → Payments splitting off verified leaks.
 */
export function LeakFlowRibbon({
  totalExposure,
  categories,
}: {
  totalExposure: number;
  categories: CategoryItem[];
}) {
  const safeTotal = Math.max(1, totalExposure);
  const top = categories.slice(0, 4);

  return (
    <div className="surface-card rounded-2xl p-6 overflow-hidden">
      <div className="flex items-baseline justify-between mb-5">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.14em] text-[var(--text-muted)]">
            Reconciliation Flow Map
          </p>
          <h3 className="text-[17px] font-semibold tracking-tight mt-0.5">
            Where business cash leaks out
          </h3>
        </div>
        <span className="font-mono text-xs text-[var(--text-muted)]">
          DECIMAL VERIFIED
        </span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-12 gap-4 items-center">
        {/* Left: Source Ledger */}
        <div className="md:col-span-3 space-y-2">
          {["Purchase Orders", "GRN Deliveries", "Tax Invoices", "Bank UTRs"].map(
            (stage, idx) => (
              <div
                key={stage}
                className="flex items-center justify-between rounded-lg border border-[var(--border-line)] bg-[var(--surface-subtle)] px-3 py-2 text-xs font-medium"
              >
                <span>{stage}</span>
                <span className="font-mono text-[10px] text-[var(--text-muted)]">
                  0{idx + 1}
                </span>
              </div>
            )
          )}
        </div>

        {/* Center: Smooth vector ribbons */}
        <div className="md:col-span-4 hidden md:block">
          <svg
            viewBox="0 0 220 180"
            className="w-full h-44 overflow-visible"
            aria-hidden="true"
          >
            {top.map((item, idx) => {
              const targetY = 24 + idx * 44;
              const startY = 90;
              const strokeW = Math.max(3, Math.min(18, (item.amount / safeTotal) * 28));
              const color = COLORS[item.key] || "#047857";
              return (
                <motion.path
                  key={item.key}
                  d={`M 0 ${startY} C 95 ${startY}, 115 ${targetY}, 220 ${targetY}`}
                  fill="none"
                  stroke={color}
                  strokeWidth={strokeW}
                  strokeOpacity={0.22}
                  initial={{ pathLength: 0, opacity: 0 }}
                  animate={{ pathLength: 1, opacity: 1 }}
                  transition={{ duration: 0.9, delay: idx * 0.1, ease: "easeOut" }}
                />
              );
            })}
            {top.map((item, idx) => {
              const targetY = 24 + idx * 44;
              const color = COLORS[item.key] || "#047857";
              return (
                <circle key={`dot-${item.key}`} cx={220} cy={targetY} r={4} fill={color} />
              );
            })}
            <circle cx={0} cy={90} r={5} fill="var(--text-primary)" />
          </svg>
        </div>

        {/* Right: Leak buckets */}
        <div className="md:col-span-5 space-y-2.5">
          {top.length === 0 ? (
            <div className="rounded-lg border border-dashed border-[var(--border-line)] p-6 text-center text-sm text-[var(--text-muted)]">
              Load sample business or upload documents to visualize leakage flow.
            </div>
          ) : (
            top.map((item) => {
              const pct = Math.round((item.amount / safeTotal) * 100);
              const color = COLORS[item.key] || "#047857";
              return (
                <div
                  key={item.key}
                  className="rounded-lg border border-[var(--border-line)] px-3.5 py-2.5 flex items-center justify-between gap-3"
                >
                  <div className="min-w-0 flex items-center gap-2.5">
                    <span
                      className="h-2.5 w-2.5 rounded-sm shrink-0"
                      style={{ backgroundColor: color }}
                    />
                    <div className="min-w-0">
                      <p className="text-xs font-medium truncate">{item.category}</p>
                      <p className="font-mono text-[10px] text-[var(--text-muted)]">
                        {pct}% of exposure
                      </p>
                    </div>
                  </div>
                  <span className="font-mono text-xs font-semibold tabular-nums shrink-0">
                    {formatINR(item.amount)}
                  </span>
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
