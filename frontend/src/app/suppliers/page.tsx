"use client";

import React, { useEffect, useState } from "react";
import { Building2 } from "lucide-react";
import { AppShell } from "../../components/AppShell";
import { apiFetch, formatINR } from "../../lib/api";
import { useApp } from "../../components/Providers";

export default function SuppliersPage() {
  const { user } = useApp();
  const [suppliers, setSuppliers] = useState<any[]>([]);

  useEffect(() => {
    if (!user) return;
    apiFetch("/api/suppliers")
      .then((res) => setSuppliers(res.suppliers || []))
      .catch(() => {});
  }, [user]);

  return (
    <AppShell
      title="Supplier Intelligence"
      subtitle="Risk scoring, spend volume, and discrepancy history across all linked vendors."
    >
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {suppliers.length === 0 ? (
          <div className="surface-card rounded-2xl p-10 col-span-full text-center text-sm text-[var(--text-muted)]">
            No suppliers indexed yet. Load the sample business or upload supplier invoices.
          </div>
        ) : (
          suppliers.map((s) => (
            <div key={s.id} className="surface-card rounded-2xl p-5 space-y-4">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <div className="h-9 w-9 rounded-lg bg-[var(--surface-subtle)] flex items-center justify-center text-emerald-700">
                    <Building2 className="h-4.5 w-4.5" />
                  </div>
                  <div>
                    <h3 className="text-sm font-semibold">{s.name}</h3>
                    <p className="text-[11px] text-[var(--text-muted)]">{s.category}</p>
                  </div>
                </div>
                <span
                  className={`font-mono text-xs font-semibold px-2 py-0.5 rounded-full ${
                    s.risk_score >= 25
                      ? "bg-rose-500/10 text-rose-700"
                      : s.risk_score >= 15
                      ? "bg-amber-500/10 text-amber-700"
                      : "bg-emerald-500/10 text-emerald-700"
                  }`}
                >
                  Risk {s.risk_score}
                </span>
              </div>

              <div className="w-full h-1.5 rounded-full bg-[var(--surface-subtle)] overflow-hidden">
                <div
                  className={`h-full rounded-full ${
                    s.risk_score >= 25 ? "bg-rose-500" : s.risk_score >= 15 ? "bg-amber-500" : "bg-emerald-600"
                  }`}
                  style={{ width: `${Math.min(100, Math.max(5, s.risk_score))}%` }}
                />
              </div>

              <div className="grid grid-cols-2 gap-3 text-xs font-mono">
                <div>
                  <p className="text-[10px] uppercase text-[var(--text-muted)]">Total Spend</p>
                  <p className="font-semibold mt-0.5">{formatINR(s.total_spend)}</p>
                </div>
                <div>
                  <p className="text-[10px] uppercase text-[var(--text-muted)]">Leakage Found</p>
                  <p className="font-semibold mt-0.5 text-emerald-700">{formatINR(s.total_leakage)}</p>
                </div>
                <div>
                  <p className="text-[10px] uppercase text-[var(--text-muted)]">Invoices</p>
                  <p className="font-semibold mt-0.5">{s.invoice_count}</p>
                </div>
                <div>
                  <p className="text-[10px] uppercase text-[var(--text-muted)]">Findings</p>
                  <p className="font-semibold mt-0.5">{s.discrepancy_count}</p>
                </div>
              </div>
            </div>
          ))
        )}
      </div>
    </AppShell>
  );
}
