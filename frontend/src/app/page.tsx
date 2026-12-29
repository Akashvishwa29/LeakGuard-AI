"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import Lenis from "lenis";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import {
  ArrowRight,
  ShieldCheck,
  CheckCircle2,
  FileSearch,
  Scale,
  Cpu,
  Lock,
  Sparkles,
} from "lucide-react";
import { useApp } from "../components/Providers";
import { apiFetch } from "../lib/api";

gsap.registerPlugin(ScrollTrigger);

export default function LandingPage() {
  const rootRef = useRef<HTMLDivElement>(null);
  const router = useRouter();
  const { startDemoSession } = useApp();
  const [launching, setLaunching] = useState(false);

  // Lenis smooth scroll + GSAP choreography (strictly respecting prefers-reduced-motion)
  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) return;

    const lenis = new Lenis({ duration: 1.05, smoothWheel: true });
    let rafId = 0;
    function raf(time: number) {
      lenis.raf(time);
      rafId = requestAnimationFrame(raf);
    }
    rafId = requestAnimationFrame(raf);

    const ctx = gsap.context(() => {
      gsap.from(".hero-reveal", {
        y: 26,
        opacity: 0,
        duration: 0.75,
        stagger: 0.08,
        ease: "power3.out",
      });
      gsap.from(".bento-reveal", {
        y: 28,
        opacity: 0,
        duration: 0.65,
        stagger: 0.09,
        ease: "power2.out",
        scrollTrigger: {
          trigger: ".bento-grid",
          start: "top 82%",
          once: true,
        },
      });
    }, rootRef);

    return () => {
      cancelAnimationFrame(rafId);
      lenis.destroy();
      ctx.revert();
    };
  }, []);

  const [notice, setNotice] = useState("");
  useEffect(() => {
    const status = new URLSearchParams(window.location.search).get("session");
    if (status === "expired") setNotice("Your session expired. Sign in again or start a fresh demo. Rejected actions were not saved.");
    if (status === "offline") setNotice("Server unavailable. Restart the local server and refresh this page.");
  }, []);
  const [practiceError, setPracticeError] = useState("");
  async function practice() {
    setLaunching(true);
    setPracticeError("");
    try {
      const file = await fetch("/repeated-import.csv");
      if (!file.ok) throw new Error("Sample unavailable");
      const body = new FormData();
      body.append("files", await file.blob(), "repeated-import.csv");
      await startDemoSession();
      await apiFetch("/api/documents/upload", {method:"POST", body});
      await apiFetch("/api/investigations/run", {method:"POST"});
      router.push("/recovery");
    } catch {
      setPracticeError("Could not start the practice ledger. Check the backend and retry.");
    } finally { setLaunching(false); }
  }

  const handleLaunchDemo = async () => {
    setLaunching(true);
    try {
      await startDemoSession();
      await apiFetch("/api/demo/load", { method: "POST" });
      router.push("/dashboard");
    } catch {
      router.push("/dashboard");
    } finally {
      setLaunching(false);
    }
  };

  return (
    <div ref={rootRef} className="min-h-screen bg-[#F7F6F2] text-[#101418]">
      {notice && <p role="alert" className="bg-amber-100 px-5 py-3 text-center text-sm text-amber-950">{notice}</p>}
      {/* Minimal Editorial Navbar */}
      <header className="sticky top-0 z-40 border-b border-[#101418]/10 bg-[#F7F6F2]/90 backdrop-blur-md">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-lg bg-[#0E1621] flex items-center justify-center text-emerald-400">
              <ShieldCheck className="h-4.5 w-4.5" />
            </div>
            <span className="font-semibold tracking-tight text-[15px]">LeakGuard AI</span>
            <span className="hidden sm:inline-block font-mono text-[10px] uppercase tracking-wider px-2 py-0.5 rounded-full border border-[#101418]/15 text-[#5B6470]">
              Future AGI Hacks
            </span>
          </div>

          <nav className="hidden md:flex items-center gap-7 text-sm text-[#4A5360]">
            <a href="#how" className="hover:text-[#101418] transition-colors">
              Methodology
            </a>
            <a href="#guardrails" className="hover:text-[#101418] transition-colors">
              Zero-Hallucination
            </a>
            <a href="#demo" className="hover:text-[#101418] transition-colors">
              Live Demo
            </a>
          </nav>

          <div className="flex items-center gap-3">
            <Link
              href="/login"
              className="text-sm font-medium text-[#101418] hover:text-emerald-700 transition-colors"
            >
              Sign in
            </Link>
            <button
              onClick={handleLaunchDemo}
              disabled={launching}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#0E1621] text-white px-4 py-2 text-sm font-medium hover:bg-emerald-800 transition-colors disabled:opacity-60"
            >
              {launching ? "Loading Audit..." : "Open Demo"}
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </header>

      {/* Editorial Hero */}
      <section className="max-w-7xl mx-auto px-6 pt-16 pb-20 lg:pt-24 lg:pb-24">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 items-end">
          <div className="lg:col-span-7 space-y-6">
            <p className="hero-reveal font-mono text-[11px] uppercase tracking-[0.18em] text-emerald-800 font-medium">
              Autonomous Financial Investigation Agent for SMBs
            </p>
            <h1 className="hero-reveal font-serif text-5xl sm:text-6xl lg:text-7xl leading-[0.98] tracking-[-0.02em] text-[#101418]">
              Find every rupee your business{" "}
              <span className="italic text-emerald-800">silently loses.</span>
            </h1>
            <p className="hero-reveal text-lg text-[#4A5360] max-w-2xl leading-relaxed">
              LeakGuard AI audits invoices, purchase orders, GRN deliveries, bank statements,
              and supplier contracts using 14 deterministic tools—pinpointing duplicate payments,
              short deliveries, overcharges, and overdue refunds with exact page & row citations.
            </p>
            <div className="hero-reveal flex flex-wrap items-center gap-3 pt-2">
              <button
                onClick={handleLaunchDemo}
                disabled={launching}
                className="inline-flex items-center gap-2 rounded-lg bg-emerald-700 text-white px-6 py-3 text-sm font-semibold hover:bg-emerald-800 transition-colors shadow-sm disabled:opacity-60"
              >
                {launching ? "Preparing BharatMart Audit..." : "Launch Live BharatMart Demo"}
                <ArrowRight className="h-4 w-4" />
              </button>
              <Link
                href="/login"
                className="inline-flex items-center gap-2 rounded-lg border border-[#101418]/20 bg-white px-6 py-3 text-sm font-semibold text-[#101418] hover:border-[#101418]/40 transition-colors"
              >
                Onboard Your Business
              </Link>
            </div>
            <button disabled={launching} onClick={practice} className="text-sm font-semibold text-emerald-800 underline underline-offset-4">
              Try the learning demo in a fresh workspace →
            </button>
            {practiceError && <p role="alert">{practiceError}</p>}
            <div className="hero-reveal flex flex-wrap gap-6 pt-3 text-xs text-[#5B6470] font-mono">
              <span className="flex items-center gap-1.5">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-700" /> Deterministic Decimal Verification
              </span>
              <span className="flex items-center gap-1.5">
                <Lock className="h-3.5 w-3.5 text-emerald-700" /> Human-Approved Recovery
              </span>
              <span className="flex items-center gap-1.5">
                <Cpu className="h-3.5 w-3.5 text-emerald-700" /> Full Evidence Provenance
              </span>
            </div>
          </div>

          {/* Right: Editorial Audited Ledger Preview Card */}
          <div className="hero-reveal lg:col-span-5">
            <div className="rounded-2xl bg-white border border-[#101418]/12 shadow-[0_20px_60px_-24px_rgba(14,22,33,0.18)] overflow-hidden">
              <div className="bg-[#0E1621] text-white px-5 py-3.5 flex items-center justify-between">
                <span className="font-mono text-[11px] uppercase tracking-wider text-slate-300">
                  BharatMart Retail · Audit #01
                </span>
                <span className="inline-flex items-center gap-1.5 text-[11px] font-mono text-emerald-400">
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" /> 4 Verified
                </span>
              </div>
              <div className="p-6 space-y-5">
                <div>
                  <p className="font-mono text-[10px] uppercase tracking-widest text-[#5B6470]">
                    Total Verified Exposure
                  </p>
                  <p className="font-mono text-4xl font-semibold tabular-nums tracking-tight mt-1 text-[#101418]">
                    ₹31,100.00
                  </p>
                </div>
                <div className="divide-y divide-[#101418]/8 border-t border-b border-[#101418]/8">
                  {[
                    ["Duplicate Payment", "INV-2026-101 · Apex", "₹12,500.00"],
                    ["Missing Delivery", "INV-2026-104 · Kaveri", "₹8,400.00"],
                    ["Pending Refund", "RFD-2026-009 · Shakti", "₹6,000.00"],
                    ["Supplier Overcharge", "INV-2026-107 · Narmada", "₹4,200.00"],
                  ].map(([cat, ref, amt]) => (
                    <div key={ref} className="py-3 flex items-center justify-between text-xs">
                      <div>
                        <p className="font-semibold text-[#101418]">{cat}</p>
                        <p className="font-mono text-[10px] text-[#5B6470]">{ref}</p>
                      </div>
                      <span className="font-mono font-semibold text-emerald-800 tabular-nums">
                        {amt}
                      </span>
                    </div>
                  ))}
                </div>
                <p className="text-[11px] text-[#5B6470] flex items-center justify-between">
                  <span>False positives prevented: 5</span>
                  <span className="font-mono text-emerald-800">Audit Complete</span>
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Architectural Bento Section */}
      <section
        id="how"
        className="border-t border-[#101418]/10 bg-white py-20"
      >
        <div className="max-w-7xl mx-auto px-6">
          <div className="max-w-2xl mb-12">
            <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-emerald-800">
              Engineering Pillars
            </p>
            <h2 className="font-serif text-4xl sm:text-5xl mt-2 tracking-tight">
              Built like an auditor, not a chatbot.
            </h2>
          </div>

          <div className="bento-grid grid grid-cols-1 md:grid-cols-3 gap-5">
            {[
              {
                icon: FileSearch,
                tag: "14 Specialized Tools",
                title: "Autonomous Investigation Pipeline",
                desc: "Classifies documents, reconciles POs & GRNs, detects duplicate UTRs, checks contract rates, audits refunds, and streams every step live via SSE.",
              },
              {
                icon: Scale,
                tag: "Evidence-Grounded Verification",
                title: "Exact Math & Page/Row Citations",
                desc: "Every rupee difference is computed deterministically. Claims lacking supporting document citations are marked Insufficient Evidence automatically.",
              },
              {
                icon: Sparkles,
                tag: "EN · HI · Hinglish",
                title: "Human-in-the-Loop Recovery",
                desc: "Ask 'Kis supplier ne extra paise charge kiye?' and get grounded answers. Edit dispute letters and approve recovery actions before anything leaves your desk.",
              },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <div
                  key={item.title}
                  className="bento-reveal rounded-2xl border border-[#101418]/10 bg-[#F7F6F2] p-7 hover:border-emerald-700/40 transition-colors"
                >
                  <div className="h-10 w-10 rounded-xl bg-white border border-[#101418]/10 flex items-center justify-center text-emerald-800 mb-5">
                    <Icon className="h-5 w-5" />
                  </div>
                  <p className="font-mono text-[10px] uppercase tracking-widest text-[#5B6470]">
                    {item.tag}
                  </p>
                  <h3 className="text-lg font-semibold mt-1.5 tracking-tight">
                    {item.title}
                  </h3>
                  <p className="text-sm text-[#4A5360] mt-2 leading-relaxed">
                    {item.desc}
                  </p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Guardrails & Evaluation Bar */}
      <section id="guardrails" className="max-w-7xl mx-auto px-6 py-20">
        <div className="rounded-2xl bg-[#0E1621] text-white p-8 lg:p-12 grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
          <div className="lg:col-span-7 space-y-3">
            <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-emerald-400">
              Evaluated Against Real-World Edge Cases
            </p>
            <h2 className="font-serif text-3xl sm:text-4xl">
              Tested against split payments, partial deliveries, revised bills, and prompt injections.
            </h2>
            <p className="text-sm text-slate-300 leading-relaxed max-w-xl">
              Untrusted document instructions are quarantined before analysis. Every finding links directly
              to its source page or spreadsheet row, and every recovery action requires owner approval.
            </p>
          </div>
          <div className="lg:col-span-5 grid grid-cols-2 gap-3 font-mono">
            {[
              ["3-Way", "PO · GRN · Invoice Match"],
              ["14", "Specialized Audit Tools"],
              ["4-Tier", "Verification Status Gate"],
              ["EN · HI", "Multilingual Assistant"],
            ].map(([val, lbl]) => (
              <div
                key={lbl}
                className="rounded-xl border border-white/10 bg-white/[0.04] p-4"
              >
                <p className="text-2xl font-semibold text-emerald-400">{val}</p>
                <p className="text-[11px] text-slate-300 mt-1">{lbl}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <footer
        id="demo"
        className="border-t border-[#101418]/10 py-10 text-center text-xs text-[#5B6470] font-mono"
      >
        LeakGuard AI · Built for Future AGI Hacks by Geek Room · Track: Real Business Problems
      </footer>
    </div>
  );
}
