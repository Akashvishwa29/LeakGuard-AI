"use client";

import React, { useEffect, useState } from "react";
import { Download, Save } from "lucide-react";
import { AppShell } from "../../components/AppShell";
import { API_BASE, apiFetch, getToken, sessionExpired } from "../../lib/api";
import { useApp } from "../../components/Providers";

export default function SettingsPage() {
  const { user, business, refreshAuth } = useApp();
  const [name, setName] = useState("");
  const [gstin, setGstin] = useState("");
  const [city, setCity] = useState("");
  const [logs, setLogs] = useState<any[]>([]);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    if (business) {
      setName(business.name || "");
      setGstin(business.gstin || "");
      setCity(business.city || "");
    }
  }, [business]);

  useEffect(() => {
    if (!user) return;
    apiFetch("/api/audit-logs")
      .then((res) => setLogs(res.logs || []))
      .catch(() => {});
  }, [user]);

  const saveBiz = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/settings/business", {
      method: "PATCH",
      body: JSON.stringify({ name, gstin, city }),
    });
    setMsg("Business profile updated.");
    await refreshAuth();
  };

  const downloadCsv = async () => {
    const token = getToken();
    const res = await fetch(`${API_BASE}/api/reports/export-csv`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (sessionExpired(res, token) || !res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "leakguard_findings_report.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <AppShell
      title="Reports & Settings"
      subtitle="Export verified audit reports, manage business profile & review immutable audit logs."
      actions={
        <button
          onClick={downloadCsv}
          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 text-white px-4 py-1.5 text-xs font-semibold hover:bg-emerald-800"
        >
          <Download className="h-3.5 w-3.5" /> Export Findings CSV
        </button>
      }
    >
      <div className="space-y-6 max-w-4xl">
        <form onSubmit={saveBiz} className="surface-card rounded-2xl p-6 space-y-4">
          <h3 className="text-[15px] font-semibold">Business Profile</h3>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
            <div>
              <label className="block font-mono text-[10px] uppercase text-[var(--text-muted)] mb-1">
                Business Name
              </label>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full rounded-lg border border-[var(--border-line)] bg-transparent px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-mono text-[10px] uppercase text-[var(--text-muted)] mb-1">
                GSTIN
              </label>
              <input
                value={gstin}
                onChange={(e) => setGstin(e.target.value)}
                className="w-full rounded-lg border border-[var(--border-line)] bg-transparent px-3 py-2 font-mono"
              />
            </div>
            <div>
              <label className="block font-mono text-[10px] uppercase text-[var(--text-muted)] mb-1">
                City
              </label>
              <input
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="w-full rounded-lg border border-[var(--border-line)] bg-transparent px-3 py-2"
              />
            </div>
          </div>
          {msg && <p className="text-xs text-emerald-700">{msg}</p>}
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#0E1621] text-white px-4 py-2 text-xs font-semibold"
          >
            <Save className="h-3.5 w-3.5" /> Save Profile
          </button>
        </form>

        <div className="surface-card rounded-2xl overflow-hidden">
          <div className="px-6 py-4 border-b border-[var(--border-line)]">
            <h3 className="text-[15px] font-semibold">Immutable Audit Trail ({logs.length})</h3>
          </div>
          <div className="divide-y divide-[var(--border-line)] max-h-80 overflow-y-auto">
            {logs.length === 0 ? (
              <div className="p-8 text-center text-xs text-[var(--text-muted)]">No audit events recorded yet.</div>
            ) : (
              logs.map((l) => (
                <div key={l.id} className="px-6 py-3 flex items-center justify-between text-xs font-mono">
                  <div>
                    <span className="font-semibold">{l.action}</span>
                    <span className="text-[var(--text-muted)] ml-2">
                      {l.entity_type} #{l.entity_id}
                    </span>
                  </div>
                  <span className="text-[var(--text-muted)]">{l.user_email}</span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
