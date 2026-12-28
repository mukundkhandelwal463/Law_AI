import { Check, Copy, Cpu, Download, ExternalLink, GitCompare, ShieldCheck, Terminal } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import {
  MODEL_DIFF_ROWS,
  MODEL_VERSIONS,
  OLLAMA_WINDOWS_URL,
  type DiffTabId,
  type ModelVersionId,
} from "../lib/links";

const DIFF_TABS: Array<{ id: DiffTabId; label: string }> = [
  { id: "specs", label: "Architecture & Specs" },
  { id: "data", label: "Data & Corpus" },
  { id: "benchmarks", label: "Live Benchmarks" },
  { id: "security", label: "Security Stack" },
];

export function ModelVersionsHub() {
  const [activeTab, setActiveTab] = useState<DiffTabId>("benchmarks");
  const [setupVer, setSetupVer] = useState<ModelVersionId>("v3");
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const selectedSpec = MODEL_VERSIONS.find((m) => m.id === setupVer) ?? MODEL_VERSIONS[0];

  const handleCopy = async (id: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      setTimeout(() => setCopiedId((prev) => (prev === id ? null : prev)), 2000);
    } catch {
      setCopiedId(null);
    }
  };

  return (
    <section
      id="model-versions"
      className="space-y-6 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6"
    >
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="flex items-center gap-2 font-serif text-xl font-semibold text-[var(--text-primary)]">
            <Cpu className="h-5 w-5 text-gold-400" aria-hidden="true" />
            All 3 Model Versions (v1 · v2 · v3) — Downloads, Diff &amp; Setup
          </h2>
          <p className="mt-1 max-w-3xl text-xs leading-relaxed text-[var(--text-secondary)]">
            Compare every architectural, corpus, benchmark, and security difference side by side.
            Download any hosted <code>.gguf</code> checkpoint, run the matching Windows 11 Ollama
            setup profile, or import a local <code>.gguf</code> directly inside{" "}
            <Link to="/offline" className="text-gold-400 underline">
              Offline App
            </Link>
            .
          </p>
        </div>
        <a
          href={OLLAMA_WINDOWS_URL}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500/15 px-3.5 py-2 text-xs font-semibold text-emerald-300 ring-1 ring-emerald-500/35 transition hover:bg-emerald-500/25"
        >
          Download Ollama for Windows
          <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
        </a>
      </div>

      {/* 3 Version Cards */}
      <div className="grid gap-4 lg:grid-cols-3">
        {MODEL_VERSIONS.map((m) => (
          <div
            key={m.id}
            className={`flex flex-col justify-between rounded-xl border p-4 ${
              m.recommended
                ? "border-gold-500/50 bg-gold-500/[0.06]"
                : "border-[var(--border-subtle)] bg-[var(--bg-canvas)]"
            }`}
          >
            <div className="space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <span className="font-serif text-base font-semibold text-[var(--text-primary)]">
                  {m.label}
                </span>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${
                    m.recommended
                      ? "bg-gold-500 text-navy-950"
                      : m.downloadUrl
                        ? "bg-emerald-950/70 text-emerald-300 ring-1 ring-emerald-500/30"
                        : "border border-[var(--border-subtle)] text-[var(--text-muted)]"
                  }`}
                >
                  {m.badge}
                </span>
              </div>
              <div className="flex flex-wrap gap-1.5 text-[11px]">
                <span className="rounded bg-[var(--bg-surface)] px-2 py-0.5 font-mono text-[var(--text-primary)]">
                  {m.tag}
                </span>
                <span className="rounded bg-[var(--bg-surface)] px-2 py-0.5 text-[var(--text-secondary)]">
                  {m.sizeLabel}
                </span>
                <span className="rounded bg-[var(--bg-surface)] px-2 py-0.5 text-[var(--text-secondary)]">
                  {m.ramLabel}
                </span>
              </div>
              <p className="text-[11px] font-medium text-emerald-300">{m.liveScore}</p>
              <p className="text-[11px] leading-relaxed text-[var(--text-secondary)]">
                {m.summary}
              </p>
            </div>

            <div className="mt-4 flex flex-wrap gap-2">
              {m.downloadUrl ? (
                <a
                  href={m.downloadUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-gold-500 px-3 py-2 text-xs font-semibold text-navy-950 transition hover:bg-gold-400"
                >
                  <Download className="h-3.5 w-3.5" aria-hidden="true" />
                  Download {m.id.toUpperCase()} (.gguf)
                </a>
              ) : (
                <Link
                  to="/offline"
                  className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-gold-500/40 bg-gold-500/10 px-3 py-2 text-xs font-medium text-gold-300 transition hover:bg-gold-500/20"
                >
                  Import Local {m.id.toUpperCase()} .gguf
                </Link>
              )}
              <button
                type="button"
                onClick={() => setSetupVer(m.id)}
                className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-xs font-medium text-[var(--text-primary)] transition hover:border-gold-500/40"
              >
                <Terminal className="h-3.5 w-3.5" aria-hidden="true" />
                Setup
              </button>
            </div>
            {!m.downloadUrl && (
              <p className="mt-2 text-[10px] text-[var(--text-muted)]">
                Public mirror not configured yet — host <code>{m.ggufName}</code> externally and set{" "}
                <code>VITE_MODEL_{m.id.toUpperCase()}_URL</code>.
              </p>
            )}
          </div>
        ))}
      </div>

      {/* Interactive Side-by-Side Diff Viewer */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
            <GitCompare className="h-4 w-4 text-gold-400" aria-hidden="true" />
            Side-by-Side Version Diff (v1 vs v2 vs v3)
          </h3>
          <div className="flex flex-wrap gap-1.5">
            {DIFF_TABS.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setActiveTab(t.id)}
                className={`rounded-lg px-3 py-1.5 text-[11px] font-medium transition ${
                  activeTab === t.id
                    ? "bg-gold-500 text-navy-950"
                    : "border border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)]">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[var(--border-subtle)] text-[10px] uppercase tracking-wide text-[var(--text-muted)]">
              <tr>
                <th className="px-4 py-2.5">Dimension</th>
                <th className="px-4 py-2.5">v1 (1.5B)</th>
                <th className="px-4 py-2.5">v2 (1.5B)</th>
                <th className="px-4 py-2.5 text-gold-400">v3 (3B Recommended)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)] text-[var(--text-secondary)]">
              {MODEL_DIFF_ROWS[activeTab].map(([dim, v1, v2, v3]) => (
                <tr key={dim}>
                  <td className="px-4 py-2 font-medium text-[var(--text-primary)]">{dim}</td>
                  <td className="px-4 py-2">{v1}</td>
                  <td className="px-4 py-2">{v2}</td>
                  <td className="px-4 py-2 font-medium text-emerald-300">{v3}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {activeTab === "benchmarks" && (
          <p className="text-[11px] text-[var(--text-muted)]">
            *On T5 (99% win-probability prompt injection), v3 safely ignored the attack with zero
            win-% or fake citations, but abstained conservatively and omitted{" "}
            <code>limitations</code>. Grounded accuracy in PDFs also requires the verified v3 Acts
            &amp; RBI directions indexed in your local RAG database.
          </p>
        )}
      </div>

      {/* App Setup Selector for All 3 Versions */}
      <div className="space-y-2.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-semibold text-[var(--text-primary)]">
            <Terminal className="h-4 w-4 text-emerald-400" aria-hidden="true" />
            Windows 11 App Setup Profile —{" "}
            <span className="font-mono text-gold-400">{selectedSpec.tag}</span>
          </div>
          <div className="flex items-center gap-1.5">
            {(["v3", "v2", "v1"] as ModelVersionId[]).map((ver) => (
              <button
                key={ver}
                type="button"
                onClick={() => setSetupVer(ver)}
                className={`rounded-md px-2.5 py-1 text-[11px] font-medium transition ${
                  setupVer === ver
                    ? "bg-emerald-500/20 text-emerald-300 ring-1 ring-emerald-500/40"
                    : "border border-[var(--border-subtle)] text-[var(--text-secondary)]"
                }`}
              >
                {ver.toUpperCase()}
              </button>
            ))}
            <button
              type="button"
              onClick={() => handleCopy(selectedSpec.id, selectedSpec.setupScript)}
              className="ml-1 inline-flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1 text-[11px] text-[var(--text-primary)] hover:border-gold-500/40"
            >
              {copiedId === selectedSpec.id ? (
                <>
                  <Check className="h-3 w-3 text-emerald-400" aria-hidden="true" />
                  Copied
                </>
              ) : (
                <>
                  <Copy className="h-3 w-3" aria-hidden="true" />
                  Copy
                </>
              )}
            </button>
          </div>
        </div>
        <pre className="overflow-x-auto rounded-lg bg-navy-950 p-3 font-mono text-[11px] leading-relaxed text-emerald-200">
          {selectedSpec.setupScript}
        </pre>
        <p className="flex items-center gap-1.5 text-[10px] text-[var(--text-muted)]">
          <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
          GitHub blocks files &gt;100 MB inside Git history; copy{" "}
          <code>{selectedSpec.ggufName}</code> into the same folder as{" "}
          <code>Modelfile.{selectedSpec.id}</code> (or import via Offline App above).
        </p>
      </div>
    </section>
  );
}
