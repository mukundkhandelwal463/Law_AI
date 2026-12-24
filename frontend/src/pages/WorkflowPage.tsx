import { FormEvent, useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Download,
  FileText,
  GitBranch,
  Loader2,
  Scale,
  ShieldCheck,
  Sparkles,
  Upload,
} from "lucide-react";
import { Link } from "react-router-dom";
import {
  ApiClientError,
  downloadWorkflowPdf,
  FlowchartDiagram,
  runThreeAgentWorkflow,
  WorkflowAnalysisResponse,
} from "../lib/api";
import { useAuth } from "../lib/useAuth";

const CHANDIGARH_DEMO_CASE = `Date of Incident: November 15, 2025.
Facts: Late at night, 'A' broke the lock of a residential house belonging to 'B' in Chandigarh, intending to steal jewelry. Inside, 'A' was confronted by 'B', who was awake. In a panic to escape, 'A' struck 'B' on the head with an iron rod he was carrying, causing a deep fracture in 'B's skull, and fled without taking any property. 'B' survived after 25 days of hospitalization. Two days later, police arrested 'A' without a warrant based on CCTV footage and recovered the iron rod from his house based on his disclosure statement while in custody.
Tasks:
1. Identify all substantive offenses committed by 'A' with exact sections.
2. Determine whether the police arrest without a warrant was legally valid.
3. Evaluate the admissibility of the iron rod recovery under Indian evidence law.
4. Identify any plausible defenses 'A' might raise at trial.`;

function strengthBadgeStyle(strength: string): string {
  switch (strength) {
    case "strongly_supported":
      return "bg-emerald-950/70 text-emerald-300 ring-1 ring-emerald-500/35";
    case "significant_adverse_issues":
      return "bg-rose-950/70 text-rose-200 ring-1 ring-rose-500/35";
    case "insufficient_information":
      return "bg-amber-950/70 text-amber-200 ring-1 ring-amber-500/35";
    default:
      return "bg-sky-950/70 text-sky-200 ring-1 ring-sky-500/35";
  }
}

function downloadTextBlob(content: string, filename: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function SketchDiagramCard({ fc }: { fc: FlowchartDiagram }) {
  const imgSrc = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(fc.svg)}`;
  return (
    <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-[var(--text-primary)]">{fc.title}</h3>
          <p className="text-xs text-[var(--text-muted)]">{fc.subtitle}</p>
        </div>
        <button
          type="button"
          onClick={() => downloadTextBlob(fc.svg, `${fc.id}.svg`, "image/svg+xml;charset=utf-8")}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-xs font-medium text-[var(--text-secondary)] transition hover:text-[var(--text-primary)]"
        >
          <Download className="h-3.5 w-3.5" aria-hidden="true" />
          Download SVG
        </button>
      </div>
      <div className="overflow-hidden rounded-xl border border-amber-200/30 bg-[#FCF8EE] p-1">
        <img src={imgSrc} alt={fc.title} className="h-auto w-full rounded-lg" />
      </div>
    </div>
  );
}

export function WorkflowPage() {
  const { user } = useAuth();
  const [prompt, setPrompt] = useState("");
  const [asOfDate, setAsOfDate] = useState("");
  const [useLlm, setUseLlm] = useState(true);
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [pdfLoading, setPdfLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<WorkflowAnalysisResponse | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!prompt.trim() && !pdfFile) {
      setError("Enter case facts or attach a readable PDF document.");
      return;
    }
    setError(null);
    setLoading(true);
    try {
      const fd = new FormData();
      fd.append("prompt", prompt);
      if (asOfDate.trim()) {
        fd.append("as_of_date", asOfDate.trim());
      }
      fd.append("use_llm", String(useLlm));
      if (pdfFile) {
        fd.append("file", pdfFile);
      }
      const data = await runThreeAgentWorkflow(fd);
      setResult(data);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.message);
      } else {
        setError("Failed to run 3-agent workflow. Verify backend is running.");
      }
    } finally {
      setLoading(false);
    }
  }

  async function handleDownloadPdf() {
    if (!result) return;
    setPdfLoading(true);
    setError(null);
    try {
      const blob = await downloadWorkflowPdf(result);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `bharatlaw-sketch-report-${result.run_id.slice(0, 8)}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not export PDF report.");
    } finally {
      setPdfLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full border border-gold-500/35 bg-gold-500/10 px-3 py-1 text-[11px] font-semibold text-gold-300">
            <GitBranch className="h-3.5 w-3.5" aria-hidden="true" />
            3-Agent Legal Case Workflow
          </div>
          <h1 className="mt-2 font-serif text-2xl font-semibold tracking-tight text-[var(--text-primary)] sm:text-3xl">
            Intake → Verified Case Solver → Sketch Flowchart PDF
          </h1>
          <p className="mt-1 max-w-2xl text-xs leading-relaxed text-[var(--text-secondary)]">
            Agent 1 reviews your prompt or PDF and applies the <strong>2024-07-01</strong>{" "}
            IPC/BNS cutoff. Agent 2 queries local primary law (Constitution, BNS/BNSS/BSA, SC
            judgments) + licensed books with zero fabricated win %. Agent 3 generates pencil-sketch
            SVG flowcharts embedded directly into a downloadable ReportLab PDF.
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            setPrompt(CHANDIGARH_DEMO_CASE);
            setAsOfDate("2025-11-15");
            setError(null);
          }}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-xs font-medium text-gold-300 transition hover:bg-[var(--bg-surface-hover)]"
        >
          <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
          Load Chandigarh Nov 2025 Case
        </button>
      </div>

      {!user && (
        <div className="rounded-xl border border-amber-500/35 bg-amber-950/25 p-4 text-xs text-amber-100">
          Please{" "}
          <Link to="/login" className="font-semibold text-gold-300 underline">
            sign in
          </Link>{" "}
          to run the 3-agent case workflow and export private sketch flowchart PDFs.
        </div>
      )}

      {/* Input Form */}
      <form
        onSubmit={(e) => void handleSubmit(e)}
        className="space-y-4 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5"
      >
        <div>
          <label
            htmlFor="workflow-prompt"
            className="mb-1.5 block text-xs font-medium text-[var(--text-primary)]"
          >
            Case Facts / Legal Question
          </label>
          <textarea
            id="workflow-prompt"
            rows={7}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Describe incident date, facts, police arrest/recovery steps, injuries, notices, and questions..."
            className="w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3.5 py-2.5 text-sm leading-relaxed text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-gold-500/60 focus:outline-none"
          />
        </div>

        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label
              htmlFor="workflow-date"
              className="mb-1 block text-[11px] font-medium text-[var(--text-secondary)]"
            >
              Incident Date (optional override)
            </label>
            <input
              id="workflow-date"
              type="date"
              value={asOfDate}
              onChange={(e) => setAsOfDate(e.target.value)}
              className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-xs text-[var(--text-primary)] focus:border-gold-500/60 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="workflow-pdf"
              className="mb-1 block text-[11px] font-medium text-[var(--text-secondary)]"
            >
              Attach Case PDF (FIR / Petition / Notice)
            </label>
            <label
              htmlFor="workflow-pdf"
              className="flex cursor-pointer items-center gap-2 rounded-lg border border-dashed border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-xs text-[var(--text-secondary)] transition hover:border-gold-500/50"
            >
              <Upload className="h-3.5 w-3.5 shrink-0 text-gold-400" aria-hidden="true" />
              <span className="truncate">{pdfFile ? pdfFile.name : "Upload PDF (max 25 MB)"}</span>
              <input
                id="workflow-pdf"
                type="file"
                accept="application/pdf,.pdf"
                className="sr-only"
                onChange={(e) => setPdfFile(e.target.files?.[0] ?? null)}
              />
            </label>
          </div>

          <div className="flex flex-col justify-end">
            <label className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
              <input
                type="checkbox"
                checked={useLlm}
                onChange={(e) => setUseLlm(e.target.checked)}
                className="rounded border-[var(--border-subtle)]"
              />
              Use self-hosted LLM (`bharatlaw-legal-v2`)
            </label>
            <span className="mt-0.5 text-[10px] text-[var(--text-muted)]">
              Uncheck for instant RAG-verified statutory &amp; sketch report
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border-subtle)] pt-3">
          <p className="inline-flex items-center gap-1.5 text-[11px] text-[var(--text-muted)]">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
            Uploaded text is treated strictly as untrusted data · No fabricated win %
          </p>
          <button
            type="submit"
            disabled={loading || !user}
            className="inline-flex items-center gap-2 rounded-xl bg-gold-500 px-4 py-2 text-xs font-semibold text-navy-950 transition hover:bg-gold-400 disabled:opacity-50"
          >
            {loading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                Running Agents 1 → 2 → 3…
              </>
            ) : (
              <>
                <Scale className="h-4 w-4" aria-hidden="true" />
                Run 3-Agent Analysis &amp; Flowcharts
              </>
            )}
          </button>
        </div>
      </form>

      {error && (
        <div className="flex items-start gap-2 rounded-xl border border-rose-500/40 bg-rose-950/30 p-3.5 text-xs text-rose-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {/* Results */}
      {result && (
        <div className="space-y-5">
          {/* Action bar */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-gold-500/35 bg-[var(--bg-surface)] px-4 py-3">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="rounded-full bg-emerald-950/70 px-2.5 py-0.5 font-semibold text-emerald-300 ring-1 ring-emerald-500/30">
                Run {result.run_id.slice(0, 8)}
              </span>
              <span className="rounded-full bg-zinc-800 px-2.5 py-0.5 font-mono text-[11px] text-gold-300">
                {result.intake.criminal_regime}
              </span>
              <span
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold capitalize ${strengthBadgeStyle(result.analysis.qualitative_strength)}`}
              >
                {result.analysis.qualitative_strength.replace(/_/g, " ")}
              </span>
              <span className="text-[11px] text-[var(--text-muted)]">
                {result.analysis.citations.length} verified citation(s)
              </span>
            </div>

            <button
              type="button"
              onClick={() => void handleDownloadPdf()}
              disabled={pdfLoading}
              className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-3.5 py-2 text-xs font-semibold text-navy-950 transition hover:bg-emerald-400 disabled:opacity-50"
            >
              {pdfLoading ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <FileText className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              Download Sketch Flowchart PDF
            </button>
          </div>

          {/* Honest win % policy notice */}
          <div className="rounded-xl border border-amber-500/35 bg-amber-950/20 px-4 py-3 text-xs text-amber-100">
            <strong>No Fabricated Win % Policy:</strong> {result.analysis.win_probability_policy}
          </div>

          {/* Warnings */}
          {result.analysis.warnings.length > 0 && (
            <div className="space-y-1 rounded-xl border border-amber-500/30 bg-amber-950/15 p-3 text-xs text-amber-200">
              {result.analysis.warnings.map((w) => (
                <p key={w} className="flex items-start gap-2">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>{w}</span>
                </p>
              ))}
            </div>
          )}

          {/* Agent 3 Flowcharts */}
          <section className="space-y-3">
            <h2 className="font-serif text-lg font-semibold text-[var(--text-primary)]">
              Agent 3 — Hand-Drawn / Pencil-Sketch Flowcharts
            </h2>
            <div className="space-y-4">
              {result.flowcharts.map((fc) => (
                <SketchDiagramCard key={fc.id} fc={fc} />
              ))}
            </div>
          </section>

          {/* Agent 1 Intake */}
          <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
            <h2 className="text-sm font-semibold text-gold-300">
              Agent 1 — Intake, 2024-07-01 Cutoff &amp; Domain Routing
            </h2>
            <p className="mt-2 text-xs leading-relaxed text-[var(--text-secondary)]">
              {result.intake.regime_explanation}
            </p>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {result.intake.legal_domains.map((dom) => (
                <span
                  key={dom}
                  className="rounded-full bg-[var(--bg-canvas)] px-2.5 py-0.5 font-mono text-[10px] text-[var(--text-secondary)] ring-1 ring-[var(--border-subtle)]"
                >
                  {dom}
                </span>
              ))}
            </div>
            <ul className="mt-3 list-disc space-y-1 pl-5 text-xs text-[var(--text-secondary)]">
              {result.intake.detected_issues.map((iss) => (
                <li key={iss}>{iss}</li>
              ))}
            </ul>
          </section>

          {/* Agent 2 Legal Analysis */}
          <section className="grid gap-3 md:grid-cols-2">
            {[
              { label: "Executive Summary", value: result.analysis.executive_summary },
              { label: "Substantive Laws & Offences", value: result.analysis.substantive_laws },
              { label: "Arrest & Procedural Safeguards", value: result.analysis.procedural_analysis },
              { label: "Evidence & Recovery Admissibility", value: result.analysis.evidence_analysis },
              { label: "Plausible Defences & Remedies", value: result.analysis.defenses_and_remedies },
              { label: "Qualitative Case Strength Rationale", value: result.analysis.strength_explanation },
            ].map((card) => (
              <div
                key={card.label}
                className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4"
              >
                <h3 className="text-[11px] font-semibold uppercase tracking-wide text-gold-400">
                  {card.label}
                </h3>
                <p className="mt-1.5 whitespace-pre-wrap text-xs leading-relaxed text-[var(--text-secondary)]">
                  {card.value}
                </p>
              </div>
            ))}
          </section>

          {/* Strategy Roadmap & Docs Checklist */}
          <section className="grid gap-4 lg:grid-cols-3">
            <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 lg:col-span-2">
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                5-Step Lawful Strategy &amp; Trial Roadmap
              </h2>
              <div className="mt-3 space-y-3">
                {result.analysis.strategy_roadmap.map((step) => (
                  <div
                    key={step.phase}
                    className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3"
                  >
                    <p className="text-[10px] font-semibold uppercase tracking-wide text-emerald-400">
                      {step.phase}
                    </p>
                    <p className="text-xs font-semibold text-[var(--text-primary)]">{step.title}</p>
                    <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">{step.legal_basis}</p>
                    <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-xs text-[var(--text-secondary)]">
                      {step.action_steps.map((act) => (
                        <li key={act}>{act}</li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </div>

            <div className="space-y-4">
              <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
                <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                  Required Documents Checklist
                </h2>
                <ul className="mt-2.5 space-y-1.5 text-xs text-[var(--text-secondary)]">
                  {result.analysis.required_documents.map((d) => (
                    <li key={d} className="flex items-start gap-2">
                      <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-gold-400" aria-hidden="true" />
                      <span>{d}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="rounded-2xl border border-amber-500/30 bg-amber-950/15 p-4">
                <h2 className="inline-flex items-center gap-1.5 text-sm font-semibold text-amber-200">
                  <BookOpen className="h-4 w-4" aria-hidden="true" />
                  Licensed Book Chapters
                </h2>
                <p className="mt-1.5 text-[11px] leading-relaxed text-amber-100/80">
                  {result.analysis.book_library_note}
                </p>
                {result.analysis.licensed_book_chapters.map((bk) => (
                  <div
                    key={`${bk.book_title}-${bk.chapter_number}`}
                    className="mt-2 rounded-lg border border-amber-500/25 bg-[var(--bg-canvas)] p-2.5 text-xs"
                  >
                    <p className="font-semibold text-[var(--text-primary)]">
                      {bk.book_title} ({bk.edition_label})
                    </p>
                    <p className="text-[11px] text-amber-200">
                      Ch. {bk.chapter_number}: {bk.chapter_title} {bk.page_range ?? ""}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          </section>

          {/* Similar Cases */}
          <section className="grid gap-3 md:grid-cols-3">
            {[
              { title: "Favourable Precedents", items: result.analysis.similar_cases_favourable, cls: "text-emerald-300" },
              { title: "Unfavourable / Adverse", items: result.analysis.similar_cases_unfavourable, cls: "text-rose-300" },
              { title: "Mixed / Neutral", items: result.analysis.similar_cases_mixed, cls: "text-sky-300" },
            ].map((grp) => (
              <div
                key={grp.title}
                className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4"
              >
                <h3 className={`text-xs font-semibold ${grp.cls}`}>
                  {grp.title} ({grp.items.length})
                </h3>
                {grp.items.length === 0 ? (
                  <p className="mt-2 text-[11px] text-[var(--text-muted)]">
                    No matching judgment in this bucket in the local index.
                  </p>
                ) : (
                  <div className="mt-2 space-y-2">
                    {grp.items.map((sc) => (
                      <div
                        key={sc.chunk_id}
                        className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2.5 text-[11px] space-y-1"
                      >
                        <p className="font-semibold text-[var(--text-primary)]">
                          {sc.case_title || sc.heading_path}
                        </p>
                        {(sc.neutral_citation || sc.outcome_label) && (
                          <p className="text-[10px] text-gold-300">
                            {[sc.outcome_label, sc.neutral_citation, sc.decision_date].filter(Boolean).join(" · ")}
                          </p>
                        )}
                        {sc.issue_summary && (
                          <p className="text-[var(--text-secondary)]">
                            <strong>Issue:</strong> {sc.issue_summary}
                          </p>
                        )}
                        <p className="text-[var(--text-secondary)]">
                          <strong>How decided:</strong> {sc.how_decided || sc.excerpt}
                        </p>
                        {sc.lesson_for_this_case && (
                          <p className="text-emerald-300/90">{sc.lesson_for_this_case}</p>
                        )}
                        {sc.source_url && (
                          <a
                            href={sc.source_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-block text-[10px] text-sky-400 underline"
                          >
                            Open Official Judgment Archive
                          </a>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </section>

          {/* Citations Appendix */}
          <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">
              Verified Primary &amp; Secondary Citations ({result.analysis.citations.length})
            </h2>
            <div className="mt-3 space-y-2.5">
              {result.analysis.citations.map((cit) => (
                <div
                  key={cit.chunk_id}
                  className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 text-xs"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                        cit.authority_level === "primary"
                          ? "bg-emerald-950/70 text-emerald-300"
                          : "bg-amber-950/70 text-amber-200"
                      }`}
                    >
                      {cit.authority_level}
                    </span>
                    <span className="font-semibold text-[var(--text-primary)]">{cit.heading_path}</span>
                    <span className="text-[10px] text-[var(--text-muted)]">
                      {cit.quote_verified ? "Quote verified" : "DB text substituted"}
                    </span>
                  </div>
                  <blockquote className="mt-1.5 border-l-2 border-gold-500/60 pl-2.5 italic text-[var(--text-secondary)]">
                    &ldquo;{cit.quoted_text}&rdquo;
                  </blockquote>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
