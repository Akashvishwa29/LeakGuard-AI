"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useAutoAnimate } from "@formkit/auto-animate/react";
import { AppShell } from "../../components/AppShell";
import { StatusBadge } from "../../components/ui-primitives";
import { apiFetch, categoryLabel, formatINR } from "../../lib/api";
import { useApp } from "../../components/Providers";

export default function DiscrepanciesPage() {
  const { user } = useApp();
  const [findings, setFindings] = useState<any[]>([]);
  const [catFilter, setCatFilter] = useState("");
  const [search, setSearch] = useState("");
  const [tbodyRef] = useAutoAnimate();

  useEffect(() => {
    if (!user) return;
    apiFetch("/api/findings")
      .then((res) => setFindings(res.findings || []))
      .catch(() => {});
  }, [user]);

  const filtered = findings.filter((f) => {
    if (catFilter && f.category !== catFilter) return false;
    if (
      search &&
      !`${f.finding_code} ${f.supplier} ${f.invoice_reference} ${f.explanation}`
        .toLowerCase()
        .includes(search.toLowerCase())
    )
      return false;
    return true;
  });

  const categories = Array.from(new Set(findings.map((f) => f.category)));

  return (
    <AppShell
      title="Financial Discrepancies"
      subtitle="Every flagged item includes expected vs actual Decimal math and exact document citations."
    >
      <div className="space-y-5">
        <div className="flex flex-wrap items-center gap-3">
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by supplier, invoice, or finding ID..."
            className="surface-card rounded-lg px-3.5 py-2 text-xs w-full sm:w-80 outline-none focus:border-emerald-600"
          />
          <select
            value={catFilter}
            onChange={(e) => setCatFilter(e.target.value)}
            className="surface-card rounded-lg px-3 py-2 text-xs outline-none"
          >
            <option value="">All Categories</option>
            {categories.map((c) => (
              <option key={c} value={c}>
                {categoryLabel(c)}
              </option>
            ))}
          </select>
        </div>

        <div className="surface-card rounded-2xl overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[var(--surface-subtle)] font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                <tr>
                  <th className="px-5 py-3">Finding ID</th>
                  <th className="px-4 py-3">Category</th>
                  <th className="px-4 py-3">Supplier</th>
                  <th className="px-4 py-3">Invoice</th>
                  <th className="px-4 py-3 text-right">Expected</th>
                  <th className="px-4 py-3 text-right">Actual</th>
                  <th className="px-4 py-3 text-right">Difference</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-5 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody ref={tbodyRef} className="divide-y divide-[var(--border-line)]">
                {filtered.length === 0 ? (
                  <tr>
                    <td colSpan={9} className="px-5 py-10 text-center text-sm text-[var(--text-muted)]">
                      No discrepancies match your filters.
                    </td>
                  </tr>
                ) : (
                  filtered.map((f) => (
                    <tr key={f.id} className="hover:bg-[var(--surface-subtle)]/40">
                      <td className="px-5 py-3.5 font-mono font-semibold">{f.finding_code}</td>
                      <td className="px-4 py-3.5 font-medium">{categoryLabel(f.category)}</td>
                      <td className="px-4 py-3.5">{f.supplier}</td>
                      <td className="px-4 py-3.5 font-mono text-[var(--text-muted)]">{f.invoice_reference}</td>
                      <td className="px-4 py-3.5 font-mono text-right tabular-nums">{formatINR(f.expected_value)}</td>
                      <td className="px-4 py-3.5 font-mono text-right tabular-nums">{formatINR(f.actual_value)}</td>
                      <td className="px-4 py-3.5 font-mono font-semibold text-right text-emerald-700 tabular-nums">
                        {formatINR(f.difference_value)}
                      </td>
                      <td className="px-4 py-3.5"><StatusBadge status={f.verification_status} /></td>
                      <td className="px-5 py-3.5 text-right whitespace-nowrap space-x-2">
                        <Link href={`/evidence?id=${f.id}`} className="font-medium text-emerald-700 hover:underline">
                          Evidence
                        </Link>
                        <Link href="/recovery" className="font-medium text-[var(--text-muted)] hover:text-[var(--text-primary)]">
                          Recover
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
    </AppShell>
  );
}
