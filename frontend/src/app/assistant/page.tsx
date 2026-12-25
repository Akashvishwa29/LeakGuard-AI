"use client";

import React, { useEffect, useState, Suspense } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { useAutoAnimate } from "@formkit/auto-animate/react";
import { Send, Sparkles } from "lucide-react";
import { AppShell } from "../../components/AppShell";
import { apiFetch, formatINR } from "../../lib/api";
import { useApp } from "../../components/Providers";

const PROMPTS = [
  "Where am I losing money?",
  "Which supplier is overcharging me?",
  "Show duplicate payments this month.",
  "How much money can I recover?",
  "Kis supplier ne extra paise charge kiye?",
  "मेरे बिजनेस में कितना नुकसान हो रहा है?",
];

function AssistantContent() {
  const { user } = useApp();
  const params = useSearchParams();
  const [messages, setMessages] = useState<any[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [chatRef] = useAutoAnimate();

  useEffect(() => {
    if (!user) return;
    apiFetch("/api/assistant/history")
      .then((res) => setMessages(res.messages || []))
      .catch(() => {});
  }, [user]);

  const ask = async (text: string) => {
    if (!text.trim() || sending) return;
    setSending(true);
    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: text, language: "en" }]);
    try {
      const res = await apiFetch("/api/assistant/ask", {
        method: "POST",
        body: JSON.stringify({ message: text }),
      });
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: res.answer,
          language: res.language,
          citations: res.citations || [],
        },
      ]);
    } catch (e: any) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: `Error: ${e.message}`, language: "en", citations: [] },
      ]);
    } finally {
      setSending(false);
    }
  };

  useEffect(() => {
    const q = params.get("q");
    if (q && user) ask(q);
  }, [params, user]);

  return (
    <AppShell
      title="AI Business Assistant"
      subtitle="Grounded answers in English, Hindi & Hinglish with clickable evidence citations."
    >
      <div className="space-y-4 max-w-4xl mx-auto">
        {/* Quick Prompts */}
        <div className="flex flex-wrap gap-2">
          {PROMPTS.map((p) => (
            <button
              key={p}
              onClick={() => ask(p)}
              className="surface-card rounded-full px-3.5 py-1.5 text-xs hover:border-emerald-600/60 transition-colors"
            >
              {p}
            </button>
          ))}
        </div>

        {/* Chat Stream */}
        <div
          ref={chatRef}
          className="surface-card rounded-2xl p-5 min-h-[420px] max-h-[540px] overflow-y-auto space-y-4"
        >
          {messages.length === 0 ? (
            <div className="h-72 flex flex-col items-center justify-center text-center text-[var(--text-muted)]">
              <Sparkles className="h-7 w-7 text-emerald-700 mb-2" />
              <p className="text-sm font-medium">Ask anything about your verified financial records</p>
              <p className="text-xs mt-1">Supports English, Hindi (हिन्दी), and Hinglish.</p>
            </div>
          ) : (
            messages.map((m, i) => (
              <div
                key={i}
                className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm whitespace-pre-line ${
                    m.role === "user"
                      ? "bg-[#0E1621] text-white"
                      : "bg-[var(--surface-subtle)] border border-[var(--border-line)]"
                  }`}
                >
                  <p className="leading-relaxed">{m.content}</p>
                  {m.citations && m.citations.length > 0 && (
                    <div className="mt-3 pt-2.5 border-t border-[var(--border-line)] flex flex-wrap gap-1.5">
                      {m.citations.map((c: any) => (
                        <Link
                          key={c.finding_code}
                          href={`/evidence?id=${c.finding_id}`}
                          className="font-mono text-[10px] px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-800 dark:text-emerald-300 hover:underline"
                        >
                          {c.finding_code} · {formatINR(c.amount)}
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))
          )}
        </div>

        {/* Input */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            ask(input);
          }}
          className="surface-card rounded-xl p-2 flex items-center gap-2"
        >
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask in English, Hindi, or Hinglish..."
            className="flex-1 bg-transparent px-3 py-2 text-sm outline-none"
          />
          <button
            type="submit"
            disabled={sending || !input.trim()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 text-white px-4 py-2 text-xs font-semibold hover:bg-emerald-800 disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" /> Ask
          </button>
        </form>
      </div>
    </AppShell>
  );
}

export default function AssistantPage() {
  return (
    <Suspense fallback={<div className="p-8 text-sm">Loading assistant...</div>}>
      <AssistantContent />
    </Suspense>
  );
}
