"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";
import {
  LayoutDashboard,
  Upload,
  Activity,
  AlertTriangle,
  Scale,
  CheckCircle2,
  Building2,
  MessageSquare,
  Cpu,
  Settings,
  ShieldCheck,
  Search,
  Moon,
  Sun,
  LogOut,
  Menu,
  X,
} from "lucide-react";
import { useApp } from "./Providers";
import { cn, getToken } from "../lib/api";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Executive Dashboard", icon: LayoutDashboard },
  { href: "/upload", label: "Document Upload", icon: Upload },
  { href: "/workspace", label: "Investigation Workspace", icon: Activity },
  { href: "/discrepancies", label: "Discrepancies", icon: AlertTriangle },
  { href: "/evidence", label: "Evidence Comparison", icon: Scale },
  { href: "/recovery", label: "Recovery Centre", icon: CheckCircle2 },
  { href: "/suppliers", label: "Supplier Intelligence", icon: Building2 },
  { href: "/assistant", label: "AI Assistant", icon: MessageSquare },
  { href: "/reliability", label: "Agent Reliability", icon: Cpu },
  { href: "/settings", label: "Reports & Settings", icon: Settings },
];

export function AppShell({
  title,
  subtitle,
  actions,
  children,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, business, loadingAuth, dark, toggleDark, startDemoSession, logout } = useApp();
  const [cmdOpen, setCmdOpen] = useState(false);
  const [cmdQuery, setCmdQuery] = useState("");
  const [mobileOpen, setMobileOpen] = useState(false);

  // Auto-open command bar with Cmd+K
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((v) => !v);
      } else if (e.key === "Escape") {
        setCmdOpen(false);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  // Ensure smooth demo access if unauthenticated visitor jumps straight into /dashboard
  useEffect(() => {
    if (!loadingAuth && !user && !getToken()) {
      startDemoSession().catch(() => {});
    }
  }, [loadingAuth, user, startDemoSession]);

  const filteredNav = NAV_ITEMS.filter((n) =>
    n.label.toLowerCase().includes(cmdQuery.toLowerCase())
  );

  return (
    <div className="min-h-screen flex bg-[var(--surface)] text-[var(--text-primary)]">
      {/* Desktop Deep Navy Editorial Sidebar */}
      <aside className="hidden lg:flex w-64 shrink-0 flex-col bg-[#0E1621] text-slate-200 border-r border-white/10 sticky top-0 h-screen">
        <div className="px-5 py-5 border-b border-white/10">
          <Link href="/" className="flex items-center gap-2.5 group">
            <div className="h-8 w-8 rounded-lg bg-emerald-600/20 border border-emerald-500/40 flex items-center justify-center text-emerald-400">
              <ShieldCheck className="h-4.5 w-4.5" />
            </div>
            <div>
              <p className="text-sm font-semibold tracking-tight text-white">
                LeakGuard AI
              </p>
              <p className="font-mono text-[10px] text-slate-400 tracking-wider uppercase">
                Forensic Finance
              </p>
            </div>
          </Link>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-0.5">
          {NAV_ITEMS.map((item) => {
            const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13px] font-medium transition-colors relative",
                  active
                    ? "bg-white/[0.08] text-white"
                    : "text-slate-400 hover:text-slate-100 hover:bg-white/[0.04]"
                )}
              >
                {active && (
                  <motion.span
                    layoutId="sidebar-active"
                    className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-full bg-emerald-400"
                    transition={{ type: "spring", stiffness: 380, damping: 32 }}
                  />
                )}
                <Icon className={cn("h-4 w-4 shrink-0", active && "text-emerald-400")} />
                <span className="truncate">{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="p-3 border-t border-white/10 space-y-2">
          <div className="rounded-lg bg-white/[0.04] border border-white/10 px-3 py-2">
            <p className="text-[11px] font-medium text-white truncate">
              {business?.name || "BharatMart Retail Pvt. Ltd."}
            </p>
            <p className="font-mono text-[10px] text-amber-300/90 mt-0.5">
              Awaiting Future AGI credentials
            </p>
          </div>
          <div className="flex items-center justify-between px-1">
            <button
              onClick={toggleDark}
              className="flex items-center gap-1.5 text-xs text-slate-400 hover:text-white transition-colors"
            >
              {dark ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
              {dark ? "Light" : "Dark"}
            </button>
            <button
              onClick={() => {
                logout();
                router.push("/login");
              }}
              className="flex items-center gap-1.5 text-xs text-slate-400 hover:text-rose-300 transition-colors"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign out
            </button>
          </div>
        </div>
      </aside>

      {/* Mobile Drawer */}
      <AnimatePresence>
        {mobileOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 bg-black/50 lg:hidden"
            onClick={() => setMobileOpen(false)}
          >
            <motion.aside
              initial={{ x: -260 }}
              animate={{ x: 0 }}
              exit={{ x: -260 }}
              transition={{ type: "spring", stiffness: 320, damping: 32 }}
              className="w-64 h-full bg-[#0E1621] text-slate-200 p-4 flex flex-col"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center justify-between pb-4 border-b border-white/10">
                <span className="font-semibold text-white">LeakGuard AI</span>
                <button onClick={() => setMobileOpen(false)} className="text-slate-400">
                  <X className="h-5 w-5" />
                </button>
              </div>
              <nav className="mt-4 space-y-1 flex-1 overflow-y-auto">
                {NAV_ITEMS.map((item) => {
                  const Icon = item.icon;
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      onClick={() => setMobileOpen(false)}
                      className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-slate-300 hover:bg-white/10"
                    >
                      <Icon className="h-4 w-4" />
                      {item.label}
                    </Link>
                  );
                })}
              </nav>
            </motion.aside>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Main Content */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 h-14 border-b border-[var(--border-line)] bg-[var(--surface)]/90 backdrop-blur-md px-4 lg:px-8 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-1.5 rounded-md border border-[var(--border-line)]"
              aria-label="Open menu"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <h1 className="text-[15px] font-semibold tracking-tight truncate">{title}</h1>
              {subtitle && (
                <p className="text-[11px] text-[var(--text-muted)] truncate hidden sm:block">
                  {subtitle}
                </p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            <button
              onClick={() => setCmdOpen(true)}
              className="hidden md:flex items-center gap-2 rounded-lg border border-[var(--border-line)] bg-[var(--surface-card)] px-3 py-1.5 text-xs text-[var(--text-muted)] hover:border-emerald-600/40 transition-colors"
            >
              <Search className="h-3.5 w-3.5" />
              <span>Ask or jump...</span>
              <kbd className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-[var(--surface-subtle)]">
                ⌘K
              </kbd>
            </button>
            {actions}
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-8 max-w-[1400px] w-full mx-auto">
          <motion.div
            key={pathname}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.25, ease: "easeOut" }}
          >
            {children}
          </motion.div>
        </main>
      </div>

      {/* Command Palette (⌘K) */}
      <AnimatePresence>
        {cmdOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 bg-black/40 backdrop-blur-xs flex items-start justify-center pt-24 px-4"
            onClick={() => setCmdOpen(false)}
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.96, y: -8 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.96, y: -8 }}
              className="surface-card rounded-2xl shadow-2xl w-full max-w-lg overflow-hidden"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center gap-3 px-4 py-3 border-b border-[var(--border-line)]">
                <Search className="h-4 w-4 text-[var(--text-muted)]" />
                <input
                  autoFocus
                  value={cmdQuery}
                  onChange={(e) => setCmdQuery(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && cmdQuery.trim()) {
                      router.push(`/assistant?q=${encodeURIComponent(cmdQuery.trim())}`);
                      setCmdOpen(false);
                    }
                  }}
                  placeholder="Search pages or ask in English / Hindi / Hinglish..."
                  className="flex-1 bg-transparent text-sm outline-none"
                />
              </div>
              <div className="max-h-72 overflow-y-auto p-2 space-y-0.5">
                {cmdQuery.trim() && (
                  <button
                    onClick={() => {
                      router.push(`/assistant?q=${encodeURIComponent(cmdQuery.trim())}`);
                      setCmdOpen(false);
                    }}
                    className="w-full flex items-center gap-2.5 rounded-lg px-3 py-2 text-left text-xs bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 font-medium"
                  >
                    <MessageSquare className="h-4 w-4" />
                    Ask AI Assistant: “{cmdQuery.trim()}”
                  </button>
                )}
                {filteredNav.map((item) => {
                  const Icon = item.icon;
                  return (
                    <button
                      key={item.href}
                      onClick={() => {
                        router.push(item.href);
                        setCmdOpen(false);
                      }}
                      className="w-full flex items-center gap-2.5 rounded-lg px-3 py-2 text-left text-xs hover:bg-[var(--surface-subtle)] transition-colors"
                    >
                      <Icon className="h-4 w-4 text-[var(--text-muted)]" />
                      {item.label}
                    </button>
                  );
                })}
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
