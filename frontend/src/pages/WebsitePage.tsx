import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  BookOpen,
  Cpu,
  Download,
  ExternalLink,
  FileText,
  Globe,
  Laptop,
  Lock,
  Scale,
  Search,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { Link } from "react-router-dom";
import { fetchHealth, fetchSystemStatus, getOfflineBundleDownloadUrl } from "../lib/api";
import {
  DESKTOP_RELEASES_URL,
  MODEL_DOWNLOAD_URL,
  OLLAMA_LIBRARY_URL,
  OLLAMA_WINDOWS_URL,
  REPO_URL,
} from "../lib/links";

const workflows = [
  {
    step: "01",
    title: "Intake & Legal Cutoff Check",
    body: "Reads prompts and uploaded case PDFs safely, separates event dates (incident, arrest, termination, cheque notice), applies the 2024-07-01 IPC/BNS transition, and screens for prompt injections.",
    icon: FileText,
  },
  {
    step: "02",
    title: "Source-Grounded Research & Strategy",
    body: "Searches approved Constitution provisions, Acts, Supreme Court judgments, and licensed books. Answers are strictly grounded with citations — abstaining when authority is missing, and never inventing win percentages.",
    icon: Search,
  },
  {
    step: "03",
    title: "Hand-Drawn Sketch Flowcharts & PDF Brief",
    body: "Generates clean SVG flowcharts and downloadable ReportLab PDF briefs showing timelines, verified precedents, required documents, and explicit Model Status diagnostics.",
    icon: Sparkles,
  },
];

const modelRows = [
  {
    name: "qwen2.5:1.5b",
    size: "~1.0 GB",
    ram: "8 GB RAM",
    note: "Fastest local CPU option for laptops without a GPU.",
  },
  {
    name: "qwen2.5:3b",
    size: "~2.0 GB",
    ram: "12–16 GB RAM",
    note: "Better statutory reading and structured JSON output.",
  },
  {
    name: "qwen2.5:7b-instruct",
    size: "~4.7 GB",
    ram: "16+ GB RAM / GPU",
    note: "Recommended open-weight baseline for stronger reasoning.",
  },
];

export function WebsitePage() {
  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    retry: false,
  });

  const statusQuery = useQuery({
    queryKey: ["systemStatus"],
    queryFn: fetchSystemStatus,
    retry: false,
  });

  const counts = statusQuery.data?.corpus_counts;

  return (
    <div className="mx-auto max-w-6xl space-y-12 pb-8">
      {/* Hero */}
      <section className="rounded-3xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-7 sm:p-10">
        <div className="flex flex-wrap items-center gap-2 text-[11px]">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-gold-500/35 bg-gold-500/10 px-3 py-1 font-medium text-gold-300">
            <Scale className="h-3.5 w-3.5" aria-hidden="true" />
            BharatLaw AI · Online &amp; Offline Windows 11
          </span>
          {healthQuery.data ? (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-950/60 px-3 py-1 font-medium text-emerald-300 ring-1 ring-emerald-500/30">
              <Globe className="h-3 w-3" aria-hidden="true" />
              API Online · {statusQuery.data?.edition?.toUpperCase() ?? "WEB"} · v
              {healthQuery.data.version}
            </span>
          ) : (
            <span className="rounded-full border border-[var(--border-subtle)] px-3 py-1 text-[var(--text-muted)]">
              Self-hosted open-weight legal research platform
            </span>
          )}
        </div>

        <div className="mt-6 grid gap-8 lg:grid-cols-12 lg:items-center">
          <div className="space-y-4 lg:col-span-7">
            <h1 className="font-serif text-3xl font-semibold tracking-tight text-[var(--text-primary)] sm:text-5xl sm:leading-[1.1]">
              Indian Legal Research &amp; Case Briefs — Online or Fully Offline
            </h1>
            <p className="max-w-2xl text-sm leading-relaxed text-[var(--text-secondary)] sm:text-base">
              Built for law students, advocates, and legal teams who require verifiable citations
              instead of hallucinated answers. Use the <strong>Online Web App</strong> from any
              browser, or download the <strong>Windows 11 Desktop Edition</strong> to keep private
              case PDFs strictly on your laptop.
            </p>
            <div className="flex flex-wrap gap-3 pt-2">
              <Link
                to="/assistant"
                className="inline-flex items-center gap-2 rounded-xl bg-gold-500 px-5 py-3 text-sm font-semibold text-navy-950 shadow transition hover:bg-gold-400"
              >
                Open Online Workspace
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
              <a
                href={DESKTOP_RELEASES_URL}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-5 py-3 text-sm font-medium text-[var(--text-primary)] transition hover:border-gold-500/40 hover:bg-[var(--bg-surface-hover)]"
              >
                <Download className="h-4 w-4 text-emerald-400" aria-hidden="true" />
                Windows 11 App (.exe / .msi)
              </a>
              <Link
                to="/offline"
                className="inline-flex items-center gap-2 rounded-xl px-4 py-3 text-sm font-medium text-[var(--text-secondary)] transition hover:text-[var(--text-primary)]"
              >
                Model &amp; Setup Guide &rarr;
              </Link>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 lg:col-span-5">
            {[
              {
                label: "Constitution Articles",
                value: counts ? String(counts.constitution_articles) : "—",
                sub: "Live corpus count",
              },
              {
                label: "Acts & Codes",
                value: counts ? String(counts.legislation_acts) : "—",
                sub: "Approved records",
              },
              {
                label: "Court Judgments",
                value: counts ? String(counts.judgments) : "—",
                sub: "CC BY 4.0 SC archive",
              },
              {
                label: "Licensed Books",
                value: counts ? String(counts.books) : "—",
                sub: "Permission-gated",
              },
            ].map((stat) => (
              <div
                key={stat.label}
                className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-4"
              >
                <p className="text-[11px] font-medium text-[var(--text-muted)]">{stat.label}</p>
                <p className="mt-1.5 text-2xl font-semibold text-[var(--text-primary)]">
                  {stat.value}
                </p>
                <p className="mt-0.5 text-[10px] text-[var(--text-muted)]">{stat.sub}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Choose Your Mode: Online vs Offline */}
      <section className="grid gap-5 md:grid-cols-2">
        <div className="flex flex-col justify-between rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6">
          <div className="space-y-3">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-sky-950/60 px-3 py-1 text-[11px] font-medium text-sky-300 ring-1 ring-sky-500/30">
              <Globe className="h-3.5 w-3.5" aria-hidden="true" />
              Online Web Mode
            </span>
            <h2 className="font-serif text-xl font-semibold text-[var(--text-primary)]">
              Access From Any Browser
            </h2>
            <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
              Runs on operator-controlled infrastructure with PostgreSQL, HttpOnly session cookies,
              DPDP export/erasure controls, and email-verified accounts. Zero external commercial
              LLM APIs are called.
            </p>
            <ul className="space-y-1.5 text-xs text-[var(--text-secondary)]">
              <li>• Hybrid search across Acts, Constitution, Judgments &amp; licensed books</li>
              <li>• Persistent chat sessions &amp; downloadable case-brief PDFs</li>
              <li>• Owner-isolated private case workspace &amp; Admin review queue</li>
            </ul>
          </div>
          <div className="mt-5 flex flex-wrap gap-2.5">
            <Link
              to="/assistant"
              className="rounded-lg bg-gold-500 px-4 py-2 text-xs font-semibold text-navy-950 hover:bg-gold-400"
            >
              Launch Assistant
            </Link>
            <Link
              to="/research"
              className="rounded-lg border border-[var(--border-subtle)] px-4 py-2 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-surface-hover)]"
            >
              Search Corpus
            </Link>
            <Link
              to="/library"
              className="rounded-lg border border-[var(--border-subtle)] px-4 py-2 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-surface-hover)]"
            >
              Browse Library
            </Link>
          </div>
        </div>

        <div className="flex flex-col justify-between rounded-2xl border border-emerald-500/30 bg-[var(--bg-surface)] p-6">
          <div className="space-y-3">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-950/60 px-3 py-1 text-[11px] font-medium text-emerald-300 ring-1 ring-emerald-500/30">
              <Laptop className="h-3.5 w-3.5" aria-hidden="true" />
              Offline Windows 11 Edition
            </span>
            <h2 className="font-serif text-xl font-semibold text-[var(--text-primary)]">
              Install Locally · Private by Design
            </h2>
            <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
              Install the native Tauri 2 Windows app (<code>.exe</code> / <code>.msi</code>) so
              accounts, PDFs, SQLite FTS5 search, local vector RAG, and Ollama models stay 100% on
              your own laptop. No email verification token needed offline.
            </p>
            <ul className="space-y-1.5 text-xs text-[var(--text-secondary)]">
              <li>• Local-only SQLite + FTS5 + persistent vector index</li>
              <li>• Upload your own judgments/reports straight into local RAG</li>
              <li>• Export approved library chunks as JSONL for custom fine-tuning</li>
            </ul>
          </div>
          <div className="mt-5 flex flex-wrap gap-2.5">
            <a
              href={DESKTOP_RELEASES_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-navy-950 hover:bg-emerald-400"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              GitHub Releases (.exe/.msi)
            </a>
            <a
              href={getOfflineBundleDownloadUrl()}
              download="BharatLaw-AI-Windows-Setup.zip"
              className="rounded-lg border border-[var(--border-subtle)] px-4 py-2 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-surface-hover)]"
            >
              Setup Bundle (.zip)
            </a>
          </div>
        </div>
      </section>

      {/* Model Download & Local Setup Hub */}
      <section className="space-y-4 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="flex items-center gap-2 font-serif text-xl font-semibold text-[var(--text-primary)]">
              <Cpu className="h-5 w-5 text-emerald-400" aria-hidden="true" />
              AI Model Downloads &amp; Ollama Setup
            </h2>
            <p className="mt-1 max-w-2xl text-xs leading-relaxed text-[var(--text-secondary)]">
              BharatLaw AI separates verified retrieval from generation so every citation is
              checked. Connect any local open-weight model via Ollama — or import your fine-tuned{" "}
              <code>.gguf</code> checkpoint from the{" "}
              <Link to="/offline" className="text-gold-400 underline">
                Offline App
              </Link>{" "}
              page.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <a
              href={OLLAMA_WINDOWS_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500/15 px-3.5 py-2 text-xs font-semibold text-emerald-300 ring-1 ring-emerald-500/35 hover:bg-emerald-500/25"
            >
              Download Ollama for Windows
              <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
            </a>
            {MODEL_DOWNLOAD_URL ? (
              <a
                href={MODEL_DOWNLOAD_URL}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg bg-gold-500 px-3.5 py-2 text-xs font-semibold text-navy-950 hover:bg-gold-400"
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                Download Fine-Tuned .gguf
              </a>
            ) : (
              <Link
                to="/offline"
                className="inline-flex items-center gap-1.5 rounded-lg border border-gold-500/40 bg-gold-500/10 px-3.5 py-2 text-xs font-medium text-gold-300 hover:bg-gold-500/20"
              >
                Import Local .gguf File
              </Link>
            )}
          </div>
        </div>

        <div className="overflow-x-auto rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)]">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[var(--border-subtle)] text-[10px] uppercase tracking-wide text-[var(--text-muted)]">
              <tr>
                <th className="px-4 py-2.5">Ollama Model Tag</th>
                <th className="px-4 py-2.5">Approx. Download</th>
                <th className="px-4 py-2.5">Hardware</th>
                <th className="px-4 py-2.5">Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)] text-[var(--text-secondary)]">
              {modelRows.map((row) => (
                <tr key={row.name}>
                  <td className="px-4 py-2.5 font-mono text-[var(--text-primary)]">{row.name}</td>
                  <td className="px-4 py-2.5">{row.size}</td>
                  <td className="px-4 py-2.5">{row.ram}</td>
                  <td className="px-4 py-2.5">{row.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <p className="text-[11px] text-[var(--text-muted)]">
          Verified open-weight source:{" "}
          <a
            href={OLLAMA_LIBRARY_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="text-gold-400 hover:underline"
          >
            ollama.com/library/qwen2.5
          </a>
          . Custom fine-tuned v2/v3 GGUF weights can be hosted externally and linked via the{" "}
          <code>VITE_MODEL_DOWNLOAD_URL</code> build variable (no large model files are stored in
          Git).
        </p>
      </section>

      {/* How the 3-Stage Legal Pipeline Works */}
      <section className="space-y-4">
        <h2 className="font-serif text-xl font-semibold text-[var(--text-primary)]">
          How Every Query &amp; Case PDF Is Processed
        </h2>
        <div className="grid gap-4 md:grid-cols-3">
          {workflows.map((wf) => {
            const Icon = wf.icon;
            return (
              <div
                key={wf.step}
                className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5"
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs font-semibold text-gold-400">
                    STAGE {wf.step}
                  </span>
                  <Icon className="h-4 w-4 text-emerald-400" aria-hidden="true" />
                </div>
                <h3 className="mt-3 text-sm font-semibold text-[var(--text-primary)]">
                  {wf.title}
                </h3>
                <p className="mt-2 text-xs leading-relaxed text-[var(--text-secondary)]">
                  {wf.body}
                </p>
              </div>
            );
          })}
        </div>
      </section>

      {/* Honest Scope & Transparency */}
      <section className="grid gap-4 md:grid-cols-2">
        <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
            <ShieldCheck className="h-4 w-4 text-emerald-400" aria-hidden="true" />
            Privacy, Security &amp; Attribution
          </h2>
          <ul className="mt-3 space-y-2 text-xs leading-relaxed text-[var(--text-secondary)]">
            <li className="flex gap-2">
              <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0 text-gold-400" aria-hidden="true" />
              Argon2id passwords, HttpOnly SameSite=Lax cookies, CSRF protection, and DPDP data
              export/erasure controls.
            </li>
            <li className="flex gap-2">
              <BookOpen className="mt-0.5 h-3.5 w-3.5 shrink-0 text-gold-400" aria-hidden="true" />
              Public Supreme Court / High Court archives attributed under CC BY 4.0 (Dattam Labs).
              Zero SCC Online, Manupatra, or private client cases are included in training.
            </li>
          </ul>
        </div>

        <div className="rounded-2xl border border-amber-500/30 bg-amber-950/15 p-5">
          <h2 className="text-sm font-semibold text-amber-200">
            Current Scope &amp; Honest Limitations (v2 → v3)
          </h2>
          <p className="mt-2 text-xs leading-relaxed text-amber-100/85">
            BharatLaw AI is a <strong>legal research aid, not legal advice</strong>. It abstains
            whenever official statutory text or precedents are missing from the loaded corpus — for
            example, specialised family, motor-accident, labour-code, and RBI circular coverage is
            scheduled for the v3 corpus &amp; dense-reranker upgrade.
          </p>
          <div className="mt-3 flex flex-wrap gap-3 text-xs">
            <Link to="/status" className="font-medium text-gold-300 hover:underline">
              Live Readiness
            </Link>
            <Link to="/privacy" className="font-medium text-gold-300 hover:underline">
              Privacy &amp; DPDP
            </Link>
            <a
              href={REPO_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 font-medium text-gold-300 hover:underline"
            >
              Source on GitHub
              <ExternalLink className="h-3 w-3" aria-hidden="true" />
            </a>
          </div>
        </div>
      </section>
    </div>
  );
}
