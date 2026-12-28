import { FormEvent, KeyboardEvent, useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowUp,
  BookOpen,
  Calendar,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Copy,
  Download,
  ExternalLink,
  FileText,
  GitBranch,
  Loader2,
  PanelLeft,
  Paperclip,
  Scale,
  ShieldCheck,
  Sparkles,
  SquarePen,
  ThumbsDown,
  ThumbsUp,
  X,
} from "lucide-react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import {
  ApiClientError,
  askLegalQuestion,
  ChatMessageItem,
  downloadWorkflowPdf,
  fetchChatSessionDetail,
  fetchChatSessions,
  FlowchartDiagram,
  runThreeAgentWorkflow,
  StructuredLegalAnswer,
  submitTrainingFeedback,
  VerifiedCitation,
  WorkflowAnalysisResponse,
} from "../lib/api";
import { useAuth } from "../lib/useAuth";

const CHANDIGARH_CASE = `Date of Incident: November 15, 2025.
Facts: Late at night, 'A' broke the lock of a residential house belonging to 'B' in Chandigarh, intending to steal jewelry. Inside, 'A' was confronted by 'B', who was awake. In a panic to escape, 'A' struck 'B' on the head with an iron rod he was carrying, causing a deep fracture in 'B's skull, and fled without taking any property. 'B' survived after 25 days of hospitalization. Two days later, police arrested 'A' without a warrant based on CCTV footage and recovered the iron rod from his house based on his disclosure statement while in custody.`;

const MUMBAI_CASE = `Date of Incident: August 15, 2024.
Facts: A businessman in Mumbai issued a Rs. 45 lakh post-dated cheque toward a disputed textile supply contract. The cheque bounced on August 28, 2024 for insufficient funds. The complainant also alleges forged PDF invoices and WhatsApp confirmations and demands immediate warrantless arrest without serving written grounds of arrest. A pre-dispute defect email was already sent on August 10, 2024.`;

const QA_STARTERS = [
  "What does Article 21 protect regarding personal liberty?",
  "Compare Section 318 BNS with Section 420 IPC on 2024-08-15",
];

const BRIEF_STARTERS = [
  { label: "Chandigarh Case Brief (2025)", prompt: CHANDIGARH_CASE, date: "2025-11-15" },
  { label: "Mumbai ₹45L Cheque Brief (2024)", prompt: MUMBAI_CASE, date: "2024-08-15" },
];

type BriefEntry = {
  id: string;
  userPrompt: string;
  attachedFilename: string | null;
  result: WorkflowAnalysisResponse;
};

function friendlyRegime(regime: string): string {
  switch (regime) {
    case "BNS_BNSS_BSA_2023":
      return "BNS / BNSS / BSA 2023";
    case "IPC_CRPC_IEA_1872":
      return "IPC / CrPC / IEA 1872";
    case "MIXED_TRANSITION":
      return "Mixed: IPC (pre-Jul 2024) + BNS";
    case "UNSPECIFIED_DATE":
      return "Date Needed";
    default:
      return "Civil / Special Statute";
  }
}

function downloadSvg(content: string, filename: string) {
  const blob = new Blob([content], { type: "image/svg+xml;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function SketchCard({ fc }: { fc: FlowchartDiagram }) {
  const src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(fc.svg)}`;
  return (
    <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
      <div className="mb-2 flex items-center justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-xs font-semibold text-[var(--text-primary)]">{fc.title}</p>
          <p className="truncate text-[10px] text-[var(--text-muted)]">{fc.subtitle}</p>
        </div>
        <button
          type="button"
          onClick={() => downloadSvg(fc.svg, `${fc.id}.svg`)}
          className="inline-flex shrink-0 items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-[10px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
        >
          <Download className="h-3 w-3" aria-hidden="true" />
          SVG
        </button>
      </div>
      <div className="overflow-hidden rounded-lg border border-amber-200/30 bg-[#FCF8EE] p-1">
        <img src={src} alt={fc.title} className="h-auto w-full rounded" />
      </div>
    </div>
  );
}

function CitationBlock({ citations }: { citations: VerifiedCitation[] }) {
  const [expanded, setExpanded] = useState(false);
  if (citations.length === 0) return null;

  const primary = citations.filter((c) => c.authority_level === "primary");
  const secondary = citations.filter((c) => c.authority_level !== "primary");

  return (
    <div className="mt-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]/70 p-3">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="flex w-full items-center justify-between text-left text-xs font-medium text-[var(--text-primary)]"
      >
        <span>
          Sources ({primary.length} Primary · {secondary.length} Secondary)
        </span>
        {expanded ? (
          <ChevronUp className="h-4 w-4 text-[var(--text-secondary)]" aria-hidden="true" />
        ) : (
          <ChevronDown className="h-4 w-4 text-[var(--text-secondary)]" aria-hidden="true" />
        )}
      </button>

      {expanded && (
        <div className="mt-2.5 space-y-2">
          {citations.map((cit) => {
            const isPrimary = cit.authority_level === "primary";
            return (
              <div
                key={cit.chunk_id}
                className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2.5 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-[var(--text-primary)]">{cit.heading_path}</span>
                  <span className={`text-[10px] font-medium ${isPrimary ? "text-emerald-400" : "text-amber-300"}`}>
                    {isPrimary ? "Primary" : "Secondary"}
                  </span>
                </div>
                <blockquote className="mt-1.5 border-l-2 border-gold-500/60 pl-2 italic text-[var(--text-secondary)]">
                  &ldquo;{cit.quoted_text}&rdquo;
                </blockquote>
                {cit.source_url && (
                  <a
                    href={cit.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-1 inline-flex items-center gap-1 text-[10px] text-gold-400 hover:underline"
                  >
                    Official Source <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </a>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

function MessageFeedbackBar({ msgId, textToCopy }: { msgId: string; textToCopy: string }) {
  const [copied, setCopied] = useState(false);
  const [rating, setRating] = useState<"up" | "down" | null>(null);
  const [showConsent, setShowConsent] = useState(false);
  const [consentChecked, setConsentChecked] = useState(false);
  const [saved, setSaved] = useState(false);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(textToCopy);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  const handleRate = (choice: "up" | "down") => {
    setRating(choice);
    setShowConsent(true);
    setSaved(false);
  };

  const handleSave = async () => {
    if (!rating) return;
    setBusy(true);
    try {
      await submitTrainingFeedback({
        message_id: msgId,
        rating,
        training_consent: consentChecked,
        correction_note: consentChecked && note.trim() ? note.trim() : undefined,
      });
      setSaved(true);
      setShowConsent(false);
    } catch {
      setSaved(false);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-1.5 pt-1">
      <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-[var(--text-muted)]">
        <button
          type="button"
          onClick={handleCopy}
          aria-label="Copy answer"
          className="inline-flex items-center gap-1 rounded-md px-2 py-1 hover:bg-[var(--bg-surface)] hover:text-[var(--text-primary)]"
        >
          {copied ? (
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
        <button
          type="button"
          onClick={() => handleRate("up")}
          aria-label="Helpful legal answer"
          className={`rounded-md p-1 hover:bg-[var(--bg-surface)] ${rating === "up" ? "text-emerald-400" : "hover:text-[var(--text-primary)]"}`}
        >
          <ThumbsUp className="h-3.5 w-3.5" aria-hidden="true" />
        </button>
        <button
          type="button"
          onClick={() => handleRate("down")}
          aria-label="Needs improvement"
          className={`rounded-md p-1 hover:bg-[var(--bg-surface)] ${rating === "down" ? "text-amber-400" : "hover:text-[var(--text-primary)]"}`}
        >
          <ThumbsDown className="h-3.5 w-3.5" aria-hidden="true" />
        </button>
        {saved && (
          <span className="text-[10px] text-emerald-400">
            {consentChecked ? "Saved (de-identified opt-in)" : "Rating saved (text not stored)"}
          </span>
        )}
      </div>

      {showConsent && (
        <div className="max-w-md space-y-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 text-[11px]">
          <label className="flex items-start gap-2 text-[var(--text-secondary)]">
            <input
              type="checkbox"
              checked={consentChecked}
              onChange={(e) => setConsentChecked(e.target.checked)}
              className="mt-0.5 rounded border-[var(--border-subtle)]"
            />
            <span>
              Optional: help improve future BharatLaw models with this{" "}
              <strong className="text-[var(--text-primary)]">PII-redacted</strong> Q&amp;A.
              Uploaded client PDFs are never included.
            </span>
          </label>
          {consentChecked && (
            <input
              type="text"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Optional: what section or ruling was missed?"
              className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-[11px] text-[var(--text-primary)]"
            />
          )}
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={handleSave}
              className="rounded-lg bg-gold-500 px-3 py-1 font-semibold text-navy-950 hover:bg-gold-400 disabled:opacity-60"
            >
              {busy ? "Saving..." : "Submit"}
            </button>
            <button
              type="button"
              onClick={() => setShowConsent(false)}
              className="px-2 py-1 text-[var(--text-muted)] hover:text-[var(--text-primary)]"
            >
              Cancel
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function AssistantMessageCard({ msg }: { msg: ChatMessageItem }) {
  if (msg.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[82%] rounded-2xl bg-[var(--bg-surface)] px-4 py-2.5 text-sm leading-relaxed text-[var(--text-primary)] ring-1 ring-[var(--border-subtle)]">
          <p className="whitespace-pre-wrap">{msg.content}</p>
        </div>
      </div>
    );
  }

  const rawJson = msg.structured_answer_json;
  if (rawJson && "__kind" in rawJson && rawJson.__kind === "workflow_brief" && rawJson.workflow) {
    const wf = rawJson.workflow as unknown as WorkflowAnalysisResponse;
    return (
      <CaseBriefBubble
        entry={{
          id: wf.run_id || msg.id,
          userPrompt: String(rawJson.user_prompt || ""),
          attachedFilename: rawJson.attached_filename ? String(rawJson.attached_filename) : null,
          result: wf,
        }}
        hideUserBubble
      />
    );
  }

  const structured: StructuredLegalAnswer | null =
    rawJson && !("__kind" in rawJson) ? rawJson : null;
  const citations: VerifiedCitation[] = msg.citations_json ?? [];
  const warnings = msg.warnings_json ?? [];
  const isAbstained = msg.verification_status === "abstained" || structured?.abstained;

  return (
    <article className="flex gap-3">
      <div className="mt-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-gold-400">
        <Scale className="h-3.5 w-3.5" aria-hidden="true" />
      </div>
      <div className="min-w-0 flex-1 space-y-2.5">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="font-medium text-[var(--text-primary)]">BharatLaw AI</span>
          <span
            className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
              isAbstained
                ? "bg-amber-950/70 text-amber-200 ring-1 ring-amber-500/30"
                : "bg-emerald-950/70 text-emerald-300 ring-1 ring-emerald-500/30"
            }`}
          >
            {isAbstained ? "Needs More Verified Sources" : "Verified"}
          </span>
        </div>

        {warnings.length > 0 && (
          <div className="rounded-xl border border-amber-500/30 bg-amber-950/20 px-3 py-2 text-xs text-amber-200">
            {warnings[0]}
          </div>
        )}

        {structured ? (
          <div className="space-y-2.5 text-sm leading-relaxed text-[var(--text-primary)]">
            <p className="whitespace-pre-wrap">{structured.direct_answer}</p>
            <div className="grid gap-2 sm:grid-cols-2">
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]/70 p-3">
                <h4 className="text-[10px] font-semibold uppercase tracking-wide text-gold-400">
                  Applicable Law
                </h4>
                <p className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">
                  {structured.applicable_provisions}
                </p>
              </div>
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]/70 p-3">
                <h4 className="text-[10px] font-semibold uppercase tracking-wide text-emerald-400">
                  Current Position
                </h4>
                <p className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">
                  {structured.current_legal_position}
                </p>
              </div>
            </div>
          </div>
        ) : (
          <p className="whitespace-pre-wrap text-sm leading-relaxed text-[var(--text-primary)]">
            {msg.content}
          </p>
        )}

        <CitationBlock citations={citations} />
        <MessageFeedbackBar
          msgId={msg.id}
          textToCopy={structured ? structured.direct_answer : msg.content}
        />
      </div>
    </article>
  );
}

function CaseBriefBubble({
  entry,
  hideUserBubble = false,
}: {
  entry: BriefEntry;
  hideUserBubble?: boolean;
}) {
  const { result } = entry;
  const [downloading, setDownloading] = useState(false);
  const [dlError, setDlError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<"strategy" | "cases" | "flowcharts" | "docs">("strategy");
  const allCases = [
    ...result.analysis.similar_cases_favourable,
    ...result.analysis.similar_cases_unfavourable,
    ...result.analysis.similar_cases_mixed,
  ];

  async function handlePdf() {
    setDownloading(true);
    setDlError(null);
    try {
      const blob = await downloadWorkflowPdf(result);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `bharatlaw-case-brief-${result.run_id.slice(0, 8)}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setDlError(err instanceof Error ? err.message : "PDF download failed.");
    } finally {
      setDownloading(false);
    }
  }

  return (
    <div className="space-y-3">
      {/* User Bubble */}
      {!hideUserBubble && (
        <div className="flex justify-end">
          <div className="max-w-[85%] rounded-2xl bg-[var(--bg-surface)] px-4 py-2.5 text-sm text-[var(--text-primary)] ring-1 ring-[var(--border-subtle)]">
            {entry.attachedFilename && (
              <div className="mb-1.5 inline-flex items-center gap-1.5 rounded-full bg-gold-500/15 px-2.5 py-0.5 text-[11px] text-gold-300">
                <Paperclip className="h-3 w-3" aria-hidden="true" />
                {entry.attachedFilename}
              </div>
            )}
            <p className="whitespace-pre-wrap text-xs leading-relaxed">
              {entry.userPrompt || "Analyze attached case PDF and build strategy brief + flowcharts."}
            </p>
          </div>
        </div>
      )}

      {/* Assistant Brief Bubble */}
      <article className="flex gap-3">
        <div className="mt-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-gold-400">
          <Scale className="h-3.5 w-3.5" aria-hidden="true" />
        </div>
        <div className="min-w-0 flex-1 space-y-3 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-[var(--text-primary)]">{result.intake.title}</h3>
              <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[10px]">
                <span className="rounded-full bg-[var(--bg-canvas)] px-2 py-0.5 text-gold-300 ring-1 ring-[var(--border-subtle)]">
                  {friendlyRegime(result.intake.criminal_regime)}
                </span>
                <span className="rounded-full bg-[var(--bg-canvas)] px-2 py-0.5 capitalize text-[var(--text-secondary)] ring-1 ring-[var(--border-subtle)]">
                  {result.analysis.qualitative_strength.replace(/_/g, " ")}
                </span>
                <span className="rounded-full bg-emerald-950/70 px-2 py-0.5 text-emerald-300">
                  {result.analysis.citations.length} verified extracts
                </span>
                <span className="rounded-full bg-sky-950/70 px-2 py-0.5 text-sky-300">
                  {result.flowcharts.length} sketch flowcharts
                </span>
              </div>
            </div>

            <button
              type="button"
              onClick={() => void handlePdf()}
              disabled={downloading}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-navy-950 transition hover:bg-emerald-400 disabled:opacity-50"
            >
              {downloading ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <FileText className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              Download Brief PDF
            </button>
          </div>

          {dlError && <p className="text-xs text-rose-300">{dlError}</p>}

          <p className="rounded-lg border border-amber-500/25 bg-amber-950/20 px-3 py-2 text-[11px] text-amber-100/90">
            <strong>Honest strength note:</strong> {result.analysis.strength_explanation} (No fabricated win %.)
          </p>

          {(result.intake.prompt_injection_warning || (result.analysis.flagged_input_citations ?? []).length > 0) && (
            <div className="space-y-1 rounded-lg border border-rose-500/35 bg-rose-950/25 px-3 py-2 text-[11px] text-rose-100">
              {result.intake.prompt_injection_warning && (
                <p>
                  <strong>Ignored planted instruction(s):</strong>{" "}
                  {(result.intake.planted_instructions ?? []).join(" | ")}
                </p>
              )}
              {(result.analysis.flagged_input_citations ?? []).length > 0 && (
                <p>
                  <strong>Flagged unverifiable citation(s):</strong>{" "}
                  {(result.analysis.flagged_input_citations ?? []).join("; ")}
                </p>
              )}
            </div>
          )}

          {(result.analysis.question_answers ?? []).length > 0 && (
            <div className="space-y-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
              <h4 className="text-xs font-semibold text-gold-300">
                Direct Answers to Case Questions ({result.analysis.question_answers?.length})
              </h4>
              {(result.analysis.question_answers ?? []).map((qa) => (
                <div key={qa.number} className="border-l-2 border-gold-500/50 pl-2.5 text-xs">
                  <p className="font-semibold text-[var(--text-primary)]">
                    Q{qa.number}. {qa.question}
                  </p>
                  <p className="mt-0.5 leading-relaxed text-[var(--text-secondary)]">{qa.answer}</p>
                </div>
              ))}
            </div>
          )}

          {(result.analysis.statutory_deadlines ?? []).length > 0 && (
            <div className="space-y-1.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
              <h4 className="text-xs font-semibold text-sky-300">
                Calculated Statutory Deadlines &amp; Custody Limits
              </h4>
              {(result.analysis.statutory_deadlines ?? []).map((dl) => (
                <div key={dl.label} className="text-xs text-[var(--text-secondary)]">
                  <span className="font-semibold text-[var(--text-primary)]">{dl.label}:</span>{" "}
                  {dl.window_description}{" "}
                  <span className="text-[10px] text-amber-300">({dl.legal_basis})</span>
                </div>
              ))}
            </div>
          )}

          {/* Clean View Tabs */}
          <div className="flex flex-wrap gap-1.5 border-b border-[var(--border-subtle)] pb-2">
            {[
              { id: "strategy", label: "Winning Strategy" },
              { id: "cases", label: `Similar Cases (${allCases.length})` },
              { id: "flowcharts", label: `Flowcharts (${result.flowcharts.length})` },
              { id: "docs", label: `Docs & Reports (${result.analysis.required_documents.length})` },
            ].map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setActiveTab(t.id as typeof activeTab)}
                className={`rounded-full px-3 py-1 text-xs font-medium transition ${
                  activeTab === t.id
                    ? "bg-gold-500/20 text-gold-300 ring-1 ring-gold-500/40"
                    : "text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)]"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          {activeTab === "strategy" && (
            <div className="space-y-2.5">
              {result.analysis.strategy_roadmap.map((step) => (
                <div
                  key={step.phase}
                  className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 text-xs"
                >
                  <p className="font-semibold text-[var(--text-primary)]">
                    {step.phase} — {step.title}
                  </p>
                  <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">{step.legal_basis}</p>
                  <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-[var(--text-secondary)]">
                    {step.action_steps.map((a) => (
                      <li key={a}>{a}</li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          )}

          {activeTab === "cases" && (
            <div className="space-y-2.5">
              {allCases.length === 0 ? (
                <p className="text-xs text-[var(--text-muted)]">
                  No directly matching judgment in the local corpus yet. Download the PDF or browse official{" "}
                  <a href="https://scr.sci.gov.in/" target="_blank" rel="noreferrer" className="text-gold-400 underline">
                    Supreme Court e-SCR
                  </a>
                  .
                </p>
              ) : (
                allCases.map((sc) => (
                  <div
                    key={sc.chunk_id}
                    className="space-y-1.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-[var(--text-primary)]">
                        {sc.case_title || sc.heading_path}
                      </span>
                      <span className="rounded-full bg-gold-500/15 px-2 py-0.5 text-[10px] text-gold-300">
                        {sc.outcome_label || sc.bucket}
                      </span>
                    </div>
                    <p className="text-[11px] text-[var(--text-muted)]">
                      {[sc.neutral_citation, sc.decision_date, sc.bench].filter(Boolean).join(" · ")}
                    </p>
                    {sc.issue_summary && (
                      <p className="text-[var(--text-secondary)]">
                        <strong>Issue:</strong> {sc.issue_summary}
                      </p>
                    )}
                    <p className="text-[var(--text-secondary)]">
                      <strong>How Decided:</strong> {sc.how_decided || sc.excerpt}
                    </p>
                    {sc.lesson_for_this_case && (
                      <p className="text-emerald-300/90">{sc.lesson_for_this_case}</p>
                    )}
                    {sc.source_url && (
                      <a
                        href={sc.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-[11px] text-sky-400 underline"
                      >
                        Open Official Judgment Archive <ExternalLink className="h-3 w-3" aria-hidden="true" />
                      </a>
                    )}
                  </div>
                ))
              )}
            </div>
          )}

          {activeTab === "flowcharts" && (
            <div className="space-y-3">
              {result.flowcharts.map((fc) => (
                <SketchCard key={fc.id} fc={fc} />
              ))}
            </div>
          )}

          {activeTab === "docs" && (
            <div className="grid gap-3 md:grid-cols-2">
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
                <h4 className="text-xs font-semibold text-[var(--text-primary)]">Required Documents</h4>
                <ul className="mt-2 space-y-1.5 text-xs text-[var(--text-secondary)]">
                  {result.analysis.required_documents.map((d) => (
                    <li key={d} className="flex items-start gap-2">
                      <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-gold-400" aria-hidden="true" />
                      <span>{d}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div className="space-y-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
                <h4 className="inline-flex items-center gap-1.5 text-xs font-semibold text-amber-200">
                  <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
                  Reference Reports &amp; Books
                </h4>
                {(result.analysis.reference_reports ?? []).map((rep) => (
                  <div key={rep.chunk_id} className="rounded-lg border border-[var(--border-subtle)] p-2 text-[11px]">
                    <p className="font-semibold text-[var(--text-primary)]">{rep.title}</p>
                    <p className="mt-0.5 text-[var(--text-secondary)]">{rep.quoted_text}</p>
                  </div>
                ))}
                <p className="text-[11px] text-[var(--text-muted)]">{result.analysis.book_library_note}</p>
              </div>
            </div>
          )}
        </div>
      </article>
    </div>
  );
}

export function AssistantPage() {
  const { user, isLoading } = useAuth();
  const queryClient = useQueryClient();
  const location = useLocation();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [activeSessionId, setActiveSessionId] = useState<string | null>(searchParams.get("session"));
  const [showHistory, setShowHistory] = useState(false);
  const [query, setQuery] = useState(searchParams.get("q") ?? "");
  const [asOfDate, setAsOfDate] = useState(searchParams.get("as_of_date") ?? "");
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [caseBriefMode, setCaseBriefMode] = useState(false);
  const [useLlm, setUseLlm] = useState(false);
  const [briefEntries, setBriefEntries] = useState<BriefEntry[]>([]);
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const sessParam = searchParams.get("session");
    if (sessParam) {
      setActiveSessionId(sessParam);
      setBriefEntries([]);
      setError(null);
    } else if (location.state && typeof location.state === "object" && "resetChat" in location.state) {
      setActiveSessionId(null);
      setBriefEntries([]);
      setPdfFile(null);
      setCaseBriefMode(false);
      setError(null);
    }
    const qParam = searchParams.get("q");
    if (qParam) setQuery(qParam);
    const dateParam = searchParams.get("as_of_date");
    if (dateParam) setAsOfDate(dateParam);
  }, [searchParams, location.state]);

  const sessionsQuery = useQuery({
    queryKey: ["chatSessions"],
    queryFn: () => fetchChatSessions(1, 25),
    enabled: Boolean(user),
  });

  const detailQuery = useQuery({
    queryKey: ["chatSessionDetail", activeSessionId],
    queryFn: () => fetchChatSessionDetail(activeSessionId ?? ""),
    enabled: Boolean(user && activeSessionId),
  });

  if (isLoading) {
    return <div className="py-20 text-center text-sm text-[var(--text-secondary)]">Loading workspace…</div>;
  }

  if (!user) {
    return (
      <div className="mx-auto mt-16 max-w-lg rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-8 text-center shadow-lg">
        <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-gold-400">
          <Scale className="h-6 w-6" aria-hidden="true" />
        </div>
        <h1 className="text-xl font-medium text-[var(--text-primary)]">
          Sign in to start private legal research
        </h1>
        <p className="mt-2 text-xs leading-relaxed text-[var(--text-secondary)]">
          Your chats, case PDFs, and strategy reports stay local on this computer. Browse public laws anytime in{" "}
          <Link to="/library" className="text-gold-400 underline">
            Library
          </Link>
          .
        </p>
        <div className="mt-6 flex justify-center gap-3">
          <Link
            to="/login"
            className="rounded-full bg-gold-500 px-5 py-2 text-xs font-semibold text-navy-950 hover:bg-gold-400"
          >
            Sign In
          </Link>
          <Link
            to="/signup"
            className="rounded-full border border-[var(--border-subtle)] px-5 py-2 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-surface-hover)]"
          >
            Create Account
          </Link>
        </div>
      </div>
    );
  }

  async function submitMessage(opts?: { prompt?: string; date?: string; forceBrief?: boolean }) {
    const text = (opts?.prompt ?? query).trim();
    const effectiveDate = (opts?.date ?? asOfDate).trim();
    const shouldBrief = Boolean(opts?.forceBrief || pdfFile || caseBriefMode);

    if (!text && !pdfFile) return;
    setError(null);
    setIsSending(true);

    try {
      if (shouldBrief) {
        const fd = new FormData();
        fd.append("prompt", text);
        if (effectiveDate) fd.append("as_of_date", effectiveDate);
        fd.append("use_llm", String(useLlm));
        if (activeSessionId) fd.append("session_id", activeSessionId);
        if (pdfFile) fd.append("file", pdfFile);
        const result = await runThreeAgentWorkflow(fd);
        setQuery("");
        setPdfFile(null);
        if (fileInputRef.current) fileInputRef.current.value = "";
        if (result.session_id) {
          setActiveSessionId(result.session_id);
          setBriefEntries([]);
          navigate(`/assistant?session=${result.session_id}`, { replace: true });
          await Promise.all([
            queryClient.invalidateQueries({ queryKey: ["chatSessions"] }),
            queryClient.invalidateQueries({ queryKey: ["sidebarChats"] }),
            queryClient.invalidateQueries({ queryKey: ["chatSessionDetail", result.session_id] }),
          ]);
        } else {
          setBriefEntries((prev) => [
            ...prev,
            {
              id: result.run_id,
              userPrompt: text,
              attachedFilename: pdfFile?.name ?? null,
              result,
            },
          ]);
        }
      } else {
        const res = await askLegalQuestion({
          query: text,
          session_id: activeSessionId ?? undefined,
          as_of_date: effectiveDate || undefined,
        });
        setQuery("");
        setActiveSessionId(res.session_id);
        navigate(`/assistant?session=${res.session_id}`, { replace: true });
        await Promise.all([
          queryClient.invalidateQueries({ queryKey: ["chatSessions"] }),
          queryClient.invalidateQueries({ queryKey: ["sidebarChats"] }),
          queryClient.invalidateQueries({ queryKey: ["chatSessionDetail", res.session_id] }),
        ]);
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not process request.");
    } finally {
      setIsSending(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void submitMessage();
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void submitMessage();
    }
  }

  function startNewChat() {
    setActiveSessionId(null);
    setBriefEntries([]);
    setPdfFile(null);
    setCaseBriefMode(false);
    setError(null);
    navigate("/assistant", { replace: true });
  }

  const messages = detailQuery.data?.messages ?? [];
  const loadError =
    detailQuery.error instanceof ApiClientError
      ? detailQuery.error.message
      : detailQuery.error instanceof Error
        ? detailQuery.error.message
        : null;
  const displayError = error ?? loadError;
  const isLoadingSession = Boolean(activeSessionId && detailQuery.isLoading);
  const hasContent = messages.length > 0 || briefEntries.length > 0 || isSending || isLoadingSession;

  return (
    <div className="flex min-h-[calc(100vh-8rem)] flex-col">
      {/* Minimal Header Strip */}
      <div className="mb-4 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setShowHistory((prev) => !prev)}
            className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            <PanelLeft className="h-3.5 w-3.5" aria-hidden="true" />
            History ({sessionsQuery.data?.items.length ?? 0})
          </button>
          <button
            type="button"
            onClick={startNewChat}
            className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs text-[var(--text-primary)] hover:bg-[var(--bg-surface-hover)]"
          >
            <SquarePen className="h-3.5 w-3.5 text-gold-400" aria-hidden="true" />
            New chat
          </button>
        </div>
        <span className="inline-flex items-center gap-1.5 text-[11px] text-emerald-400">
          <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
          Local &amp; Private
        </span>
      </div>

      {showHistory && (
        <aside className="mb-4 flex flex-wrap gap-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3">
          {sessionsQuery.data?.items.map((sess) => (
            <button
              key={sess.id}
              type="button"
              onClick={() => {
                setActiveSessionId(sess.id);
                setBriefEntries([]);
                setShowHistory(false);
                navigate(`/assistant?session=${sess.id}`, { replace: true });
              }}
              className={`rounded-full border px-3 py-1 text-xs transition ${
                activeSessionId === sess.id
                  ? "border-gold-500/60 bg-gold-500/15 text-gold-300"
                  : "border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              {sess.title}
            </button>
          ))}
        </aside>
      )}

      {displayError && (
        <div
          role="alert"
          className="mb-4 flex w-full items-start gap-2 rounded-xl border border-rose-500/40 bg-rose-950/30 p-3 text-xs text-rose-200"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{displayError}</span>
        </div>
      )}

      {/* Conversation Thread (Full width with 5% shell margin) */}
      <div className="flex w-full flex-1 flex-col space-y-6 pb-6">
        {!hasContent ? (
          <div className="flex flex-1 flex-col items-center justify-center py-10 text-center">
            <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-gold-400">
              <Scale className="h-6 w-6" aria-hidden="true" />
            </div>
            <h1 className="text-2xl font-medium tracking-tight text-[var(--text-primary)] sm:text-3xl">
              Ask a question or upload a case PDF
            </h1>
            <p className="mt-2 max-w-md text-xs leading-relaxed text-[var(--text-secondary)]">
              Get verified Indian laws, similar Supreme Court rulings, step-by-step lawful strategy,
              and hand-drawn sketch flowcharts — all inside one local chat.
            </p>

            <div className="mt-6 grid w-full max-w-xl gap-2 sm:grid-cols-2">
              {QA_STARTERS.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => void submitMessage({ prompt: s, forceBrief: false })}
                  className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3.5 py-2.5 text-left text-xs text-[var(--text-secondary)] transition hover:border-gold-500/40 hover:text-[var(--text-primary)]"
                >
                  {s}
                </button>
              ))}
              {BRIEF_STARTERS.map((b) => (
                <button
                  key={b.label}
                  type="button"
                  onClick={() =>
                    void submitMessage({ prompt: b.prompt, date: b.date, forceBrief: true })
                  }
                  className="inline-flex items-center gap-2 rounded-xl border border-gold-500/30 bg-gold-500/10 px-3.5 py-2.5 text-left text-xs font-medium text-gold-200 transition hover:bg-gold-500/15"
                >
                  <Sparkles className="h-3.5 w-3.5 shrink-0 text-gold-400" aria-hidden="true" />
                  <span>{b.label}</span>
                </button>
              ))}
            </div>
          </div>
        ) : (
          <>
            {isLoadingSession && messages.length === 0 && briefEntries.length === 0 && (
              <div className="flex items-center gap-2.5 py-8 text-xs text-[var(--text-secondary)]">
                <Loader2 className="h-4 w-4 animate-spin text-gold-400" aria-hidden="true" />
                <span>Loading saved conversation…</span>
              </div>
            )}
            {messages.map((m) => (
              <AssistantMessageCard key={m.id} msg={m} />
            ))}
            {briefEntries.map((entry) => (
              <CaseBriefBubble key={entry.id} entry={entry} />
            ))}
          </>
        )}

        {isSending && (
          <div className="flex items-center gap-2.5 text-xs text-[var(--text-secondary)]">
            <Loader2 className="h-4 w-4 animate-spin text-gold-400" aria-hidden="true" />
            <span>
              {pdfFile || caseBriefMode
                ? "Building verified case strategy, precedents & sketch flowcharts…"
                : "Searching local legal library & verifying citations…"}
            </span>
          </div>
        )}
      </div>

      {/* Unified Floating Composer (Full width with 5% shell margin) */}
      <form
        onSubmit={handleSubmit}
        className="sticky bottom-3 w-full rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 shadow-2xl"
      >
        {pdfFile && (
          <div className="mb-2 flex items-center justify-between gap-2 rounded-lg border border-gold-500/30 bg-gold-500/10 px-3 py-1.5 text-xs text-gold-200">
            <span className="inline-flex items-center gap-1.5 truncate">
              <FileText className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span className="truncate">{pdfFile.name}</span>
              <span className="text-[10px] text-gold-300/80">(Case Brief &amp; Flowcharts ON)</span>
            </span>
            <button
              type="button"
              aria-label="Remove attached PDF"
              onClick={() => {
                setPdfFile(null);
                if (fileInputRef.current) fileInputRef.current.value = "";
              }}
              className="rounded p-0.5 hover:bg-gold-500/20"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        )}

        <label htmlFor="ask-query-input" className="sr-only">
          Ask a legal question or describe your case
        </label>
        <textarea
          id="ask-query-input"
          rows={2}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Message BharatLaw AI, paste case facts, or attach a PDF…"
          className="w-full resize-none border-0 bg-transparent px-2 py-1 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus:ring-0"
        />

        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 pt-1">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              title="Attach Case PDF (FIR, Petition, Notice)"
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1 text-[11px] text-[var(--text-secondary)] transition hover:text-[var(--text-primary)]"
            >
              <Paperclip className="h-3.5 w-3.5 text-gold-400" aria-hidden="true" />
              Attach PDF
            </button>
            <input
              ref={fileInputRef}
              type="file"
              accept="application/pdf,.pdf"
              className="sr-only"
              onChange={(e) => {
                const picked = e.target.files?.[0] ?? null;
                setPdfFile(picked);
                if (picked) setCaseBriefMode(true);
              }}
            />

            <button
              type="button"
              onClick={() => setCaseBriefMode((p) => !p)}
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] transition ${
                caseBriefMode || pdfFile
                  ? "border-gold-500/50 bg-gold-500/15 text-gold-300"
                  : "border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              <GitBranch className="h-3 w-3" aria-hidden="true" />
              Brief &amp; Flowcharts
            </button>

            <label className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1 text-[11px] text-[var(--text-secondary)]">
              <Calendar className="h-3 w-3" aria-hidden="true" />
              <span className="sr-only">Incident Date</span>
              <input
                type="date"
                value={asOfDate}
                onChange={(e) => setAsOfDate(e.target.value)}
                className="border-0 bg-transparent p-0 text-[11px] text-[var(--text-secondary)] focus:outline-none"
              />
            </label>

            {(caseBriefMode || pdfFile) && (
              <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1 text-[11px] text-[var(--text-secondary)]">
                <input
                  type="checkbox"
                  checked={useLlm}
                  onChange={(e) => setUseLlm(e.target.checked)}
                  className="h-3 w-3 rounded accent-gold-500"
                />
                Local AI
              </label>
            )}
          </div>

          <button
            type="submit"
            disabled={isSending || (!query.trim() && !pdfFile)}
            aria-label="Send message"
            className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-emerald-600 text-white transition hover:bg-emerald-500 disabled:opacity-50"
          >
            <ArrowUp className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </form>
    </div>
  );
}
