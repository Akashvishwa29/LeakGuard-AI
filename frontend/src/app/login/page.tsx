"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ShieldCheck, ArrowRight, Sparkles } from "lucide-react";
import { useApp } from "../../components/Providers";
import { apiFetch } from "../../lib/api";

export default function LoginPage() {
  const router = useRouter();
  const { setSession, startDemoSession } = useApp();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [businessName, setBusinessName] = useState("");
  const [gstin, setGstin] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      if (mode === "login") {
        const res = await apiFetch("/api/auth/login", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
        setSession(res.access_token, res.user, res.business);
      } else {
        const res = await apiFetch("/api/auth/register", {
          method: "POST",
          body: JSON.stringify({
            full_name: fullName,
            email,
            password,
            business_name: businessName,
            gstin: gstin || null,
            city,
          }),
        });
        setSession(res.access_token, res.user, res.business);
      }
      router.push("/dashboard");
    } catch (err: any) {
      setError(err.message || "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  const handleDemo = async () => {
    setLoading(true);
    setError("");
    try {
      await startDemoSession();
      router.push("/dashboard");
    } catch (err: any) {
      setError(err.message || "Could not start demo session");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[var(--surface)] grid grid-cols-1 lg:grid-cols-12">
      <div className="hidden lg:flex lg:col-span-5 bg-[#0E1621] text-white p-12 flex-col justify-between">
        <Link href="/" className="flex items-center gap-2.5">
          <div className="h-9 w-9 rounded-lg bg-emerald-600/20 border border-emerald-500/40 flex items-center justify-center text-emerald-400">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <span className="text-lg font-semibold tracking-tight">LeakGuard AI</span>
        </Link>
        <div className="space-y-4">
          <p className="font-mono text-xs uppercase tracking-[0.16em] text-emerald-400">
            Business-Level Data Isolation
          </p>
          <h2 className="font-serif text-4xl leading-tight">
            Audit your finances without handing over accounting control.
          </h2>
          <p className="text-sm text-slate-300 leading-relaxed">
            Every workspace is isolated per business with SHA-256 duplicate upload prevention,
            audit logging, and human approval gates.
          </p>
        </div>
        <p className="font-mono text-[11px] text-slate-400">
          Zero-cost local SQLite · PostgreSQL ready
        </p>
      </div>

      <div className="lg:col-span-7 flex items-center justify-center p-6 lg:p-16">
        <div className="w-full max-w-md space-y-6">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">
              {mode === "login" ? "Sign in to your workspace" : "Onboard your business"}
            </h1>
            <p className="text-sm text-[var(--text-muted)] mt-1">
              {mode === "login"
                ? "Access your investigations, discrepancies, and recovery drafts."
                : "Create an isolated workspace for your SMB financial records."}
            </p>
          </div>

          <button
            type="button"
            onClick={handleDemo}
            disabled={loading}
            className="w-full flex items-center justify-center gap-2 rounded-xl bg-emerald-700 text-white py-2.5 px-4 text-sm font-semibold hover:bg-emerald-800 transition-colors disabled:opacity-60"
          >
            <Sparkles className="h-4 w-4" />
            Instant Demo: BharatMart Retail Pvt. Ltd.
          </button>

          <div className="relative text-center">
            <div className="absolute inset-0 flex items-center">
              <div className="w-full border-t border-[var(--border-line)]" />
            </div>
            <span className="relative bg-[var(--surface)] px-3 text-xs text-[var(--text-muted)] font-mono">
              OR USE EMAIL
            </span>
          </div>

          <div className="flex rounded-lg border border-[var(--border-line)] p-1 bg-[var(--surface-card)]">
            {(["login", "register"] as const).map((tab) => (
              <button
                key={tab}
                type="button"
                onClick={() => setMode(tab)}
                className={`flex-1 rounded-md py-1.5 text-xs font-medium transition-colors ${
                  mode === tab
                    ? "bg-[#0E1621] text-white"
                    : "text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                }`}
              >
                {tab === "login" ? "Sign In" : "Create Account"}
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmit} className="space-y-3.5">
            {mode === "register" && (
              <>
                <input
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Full Name"
                  className="w-full rounded-lg border border-[var(--border-line)] bg-[var(--surface-card)] px-3.5 py-2.5 text-sm outline-none focus:border-emerald-600"
                />
                <input
                  required
                  value={businessName}
                  onChange={(e) => setBusinessName(e.target.value)}
                  placeholder="Business Name (e.g. Sharma Traders)"
                  className="w-full rounded-lg border border-[var(--border-line)] bg-[var(--surface-card)] px-3.5 py-2.5 text-sm outline-none focus:border-emerald-600"
                />
                <div className="grid grid-cols-2 gap-3">
                  <input
                    value={gstin}
                    onChange={(e) => setGstin(e.target.value)}
                    placeholder="GSTIN (Optional)"
                    className="w-full rounded-lg border border-[var(--border-line)] bg-[var(--surface-card)] px-3.5 py-2.5 text-sm outline-none focus:border-emerald-600"
                  />
                  <input
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    placeholder="City"
                    className="w-full rounded-lg border border-[var(--border-line)] bg-[var(--surface-card)] px-3.5 py-2.5 text-sm outline-none focus:border-emerald-600"
                  />
                </div>
              </>
            )}

            <input
              required
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="Work Email"
              className="w-full rounded-lg border border-[var(--border-line)] bg-[var(--surface-card)] px-3.5 py-2.5 text-sm outline-none focus:border-emerald-600"
            />
            <input
              required
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Password (min 6 chars)"
              className="w-full rounded-lg border border-[var(--border-line)] bg-[var(--surface-card)] px-3.5 py-2.5 text-sm outline-none focus:border-emerald-600"
            />

            {error && (
              <p className="text-xs text-rose-600 bg-rose-500/10 border border-rose-500/20 rounded-lg px-3 py-2">
                {error}
              </p>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-[#0E1621] text-white py-2.5 text-sm font-semibold hover:bg-[#1a2739] transition-colors disabled:opacity-60"
            >
              {loading ? "Processing..." : mode === "login" ? "Sign In" : "Create Business Workspace"}
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
