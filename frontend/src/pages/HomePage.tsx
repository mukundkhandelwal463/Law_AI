import { FormEvent, KeyboardEvent, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  ArrowUp,
  Calendar,
  Laptop,
  Plus,
  Scale,
  Server,
  ShieldCheck,
} from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { fetchHealth, fetchSystemStatus } from "../lib/api";

const starterPrompts = [
  "What does Article 21 protect regarding personal liberty?",
  "Does BNS 2023 or IPC 1860 apply on 2024-08-15?",
  "Find bail precedents with favourable and adverse rulings",
  "Summarize my private case documents and evidence gaps",
];

export function HomePage() {
  const navigate = useNavigate();
  const [prompt, setPrompt] = useState("");
  const [asOfDate, setAsOfDate] = useState("");

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
  });

  const statusQuery = useQuery({
    queryKey: ["systemStatus"],
    queryFn: fetchSystemStatus,
  });

  function submitToAssistant(text?: string) {
    const cleaned = (text ?? prompt).trim();
    if (!cleaned) return;
    const params = new URLSearchParams({ q: cleaned });
    if (asOfDate) params.set("as_of_date", asOfDate);
    navigate(`/assistant?${params.toString()}`);
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    submitToAssistant();
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submitToAssistant();
    }
  }

  return (
    <div className="space-y-16">
      {/* Centered Codex / Antigravity / ChatGPT Welcome & Prompt Composer */}
      <motion.section
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.25 }}
        className="flex min-h-[62vh] flex-col items-center justify-center pt-4"
      >
        <div className="mb-8 flex flex-wrap items-center justify-center gap-2 text-[11px]">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1 text-[var(--text-secondary)]">
            <Server className="h-3 w-3 text-gold-400" aria-hidden="true" />
            {statusQuery.data?.edition === "offline"
              ? "Offline Local Edition"
              : "Online Self-Hosted Edition"}
          </span>

          <div aria-live="polite">
            {healthQuery.isLoading && (
              <span className="rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1 text-[var(--text-muted)]">
                Checking API liveness...
              </span>
            )}
            {healthQuery.isError && (
              <span className="rounded-full bg-red-950/70 px-3 py-1 text-red-200 ring-1 ring-red-400/40">
                API Unreachable
              </span>
            )}
            {healthQuery.data && (
              <span className="rounded-full bg-emerald-950/70 px-3 py-1 text-emerald-200 ring-1 ring-emerald-400/35">
                API Online · v{healthQuery.data.version} ({healthQuery.data.environment})
              </span>
            )}
          </div>
        </div>

        <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-gold-400 shadow-sm">
          <Scale className="h-6 w-6" aria-hidden="true" />
        </div>

        <h1 className="max-w-2xl text-center text-3xl font-medium tracking-tight text-[var(--text-primary)] sm:text-4xl">
          Source-Grounded Indian Legal Research
        </h1>
        <p className="mt-2.5 max-w-xl text-center text-sm text-[var(--text-secondary)]">
          Ask about Articles, Acts, BNS/IPC incident dates, or Supreme Court precedents — every
          claim cites verified sources.
        </p>

        {/* Codex / ChatGPT Floating Composer Card */}
        <div className="mt-10 w-full max-w-2xl">
          <div className="mb-2 flex items-center gap-2 px-1 text-[11px] text-[var(--text-secondary)]">
            <span className="inline-flex items-center gap-1.5 rounded-t-lg bg-[var(--bg-surface)] px-3 py-1.5 text-[var(--text-primary)] ring-1 ring-[var(--border-subtle)]">
              <Laptop className="h-3 w-3 text-emerald-400" aria-hidden="true" />
              This computer · Self-Hosted
            </span>
            <Link
              to="/cases"
              className="rounded-t-lg px-2.5 py-1.5 transition hover:text-[var(--text-primary)]"
            >
              Open private case
            </Link>
          </div>

          <form
            onSubmit={handleSubmit}
            className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 shadow-lg"
          >
            <label htmlFor="home-prompt" className="sr-only">
              Ask a legal question
            </label>
            <textarea
              id="home-prompt"
              rows={2}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask anything about Indian law..."
              className="w-full resize-none border-0 bg-transparent px-2 py-1.5 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus:ring-0"
            />
            <div className="mt-2 flex flex-wrap items-center justify-between gap-2 pt-1">
              <div className="flex flex-wrap items-center gap-2">
                <Link
                  to="/cases"
                  title="Attach or manage private case documents"
                  aria-label="Open private cases"
                  className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-[var(--border-subtle)] text-[var(--text-secondary)] transition hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)]"
                >
                  <Plus className="h-4 w-4" aria-hidden="true" />
                </Link>
                <label className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1 text-[11px] text-[var(--text-secondary)]">
                  <Calendar className="h-3 w-3" aria-hidden="true" />
                  <input
                    type="date"
                    aria-label="Optional incident date"
                    value={asOfDate}
                    onChange={(e) => setAsOfDate(e.target.value)}
                    className="border-0 bg-transparent p-0 text-[11px] text-[var(--text-secondary)] focus:outline-none"
                  />
                </label>
              </div>

              <div className="flex items-center gap-2.5">
                <span className="hidden items-center gap-1 text-[11px] text-[var(--text-muted)] sm:inline-flex">
                  <ShieldCheck className="h-3.5 w-3.5 text-emerald-500/80" aria-hidden="true" />
                  {statusQuery.data?.llm_mode ?? "self-hosted"}
                </span>
                <button
                  type="submit"
                  aria-label="Send legal query"
                  className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-emerald-600 text-white transition hover:bg-emerald-500 disabled:opacity-50"
                >
                  <ArrowUp className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>
            </div>
          </form>

          <div className="mt-4 flex flex-wrap justify-center gap-2">
            {starterPrompts.map((chip) => (
              <button
                key={chip}
                type="button"
                onClick={() => submitToAssistant(chip)}
                className="rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface)]/70 px-3 py-1.5 text-[11px] text-[var(--text-secondary)] transition hover:border-gold-500/40 hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)]"
              >
                {chip}
              </button>
            ))}
          </div>
        </div>
      </motion.section>

      {/* Honest Live Status & Module Grid */}
      <section aria-labelledby="live-modules-heading" className="space-y-4 border-t border-[var(--border-subtle)] pt-8">
        {statusQuery.isError && (
          <div role="alert" className="rounded-xl border border-red-400/40 bg-red-950/40 p-4 text-sm text-red-200">
            Could not load system status from the backend API. Ensure the backend service is running
            and retry.
          </div>
        )}

        {statusQuery.data && (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2
                id="live-modules-heading"
                className="text-sm font-medium text-[var(--text-secondary)]"
              >
                Platform Status · Corpus Snapshot ({statusQuery.data.edition} mode)
              </h2>
              <Link
                to="/status"
                className="text-xs text-gold-400 hover:underline"
              >
                View full readiness &rarr;
              </Link>
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                ["Constitution", statusQuery.data.corpus_counts.constitution_articles],
                ["Acts & Codes", statusQuery.data.corpus_counts.legislation_acts],
                ["Judgments", statusQuery.data.corpus_counts.judgments],
                ["Licensed Books", statusQuery.data.corpus_counts.books],
              ].map(([label, count]) => (
                <div
                  key={String(label)}
                  className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-3"
                >
                  <p className="text-[11px] text-[var(--text-muted)]">{label}</p>
                  <p className="mt-1 text-xl font-semibold text-[var(--text-primary)]">{count}</p>
                </div>
              ))}
            </div>

            <div className="grid gap-3 pt-2 sm:grid-cols-2 lg:grid-cols-3">
              {statusQuery.data.modules.map((mod) => (
                <div
                  key={mod.key}
                  className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-medium uppercase tracking-wide text-[var(--text-muted)]">
                      Phase {mod.phase}
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                        mod.status === "active"
                          ? "bg-emerald-950/80 text-emerald-300 ring-1 ring-emerald-500/30"
                          : "bg-zinc-800 text-zinc-400"
                      }`}
                    >
                      {mod.status === "active" ? "Active" : "Planned"}
                    </span>
                  </div>
                  <h3 className="mt-1.5 text-sm font-medium text-[var(--text-primary)]">
                    {mod.name}
                  </h3>
                  <p className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">
                    {mod.summary}
                  </p>
                </div>
              ))}
            </div>
          </>
        )}
      </section>
    </div>
  );
}
