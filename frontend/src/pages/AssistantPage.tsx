import { FormEvent, KeyboardEvent, useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowUp,
  Calendar,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  PanelLeft,
  Plus,
  Scale,
  ShieldCheck,
  SquarePen,
} from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import {
  ApiClientError,
  askLegalQuestion,
  askLegalQuestionStream,
  ChatMessageItem,
  fetchChatSessionDetail,
  fetchChatSessions,
  StructuredLegalAnswer,
  VerifiedCitation,
} from "../lib/api";
import { useAuth } from "../lib/useAuth";

const STARTERS = [
  "What does Article 21 protect regarding personal liberty?",
  "Does BNS 2023 or IPC 1860 apply on 2024-08-15?",
  "Compare Section 318 BNS with Section 420 IPC",
  "Summarize verified bail precedents in the corpus",
];

function CitationBlock({ citations }: { citations: VerifiedCitation[] }) {
  const [expanded, setExpanded] = useState(true);
  if (citations.length === 0) {
    return null;
  }

  const primary = citations.filter((c) => c.authority_level === "primary");
  const secondary = citations.filter((c) => c.authority_level !== "primary");

  return (
    <div className="mt-4 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]/70 p-3">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="flex w-full items-center justify-between text-left text-xs font-medium text-[var(--text-primary)]"
      >
        <span>
          Verified Source Citations ({primary.length} Primary · {secondary.length} Secondary)
        </span>
        {expanded ? (
          <ChevronUp className="h-4 w-4 text-[var(--text-secondary)]" aria-hidden="true" />
        ) : (
          <ChevronDown className="h-4 w-4 text-[var(--text-secondary)]" aria-hidden="true" />
        )}
      </button>

      {expanded && (
        <div className="mt-3 space-y-2.5">
          {citations.map((cit) => {
            const isPrimary = cit.authority_level === "primary";
            return (
              <div
                key={cit.chunk_id}
                className={`rounded-lg border p-3 text-xs ${
                  isPrimary
                    ? "border-[var(--border-subtle)] bg-[var(--bg-canvas)]"
                    : "border-gold-500/35 bg-amber-950/20"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                        isPrimary
                          ? "bg-emerald-950/80 text-emerald-300 ring-1 ring-emerald-500/30"
                          : "bg-amber-900/50 text-amber-200 ring-1 ring-amber-500/30"
                      }`}
                    >
                      {isPrimary ? "Primary Authority" : "Secondary Source"}
                    </span>
                    <span className="font-semibold text-[var(--text-primary)]">{cit.title}</span>
                    {cit.citation_label && (
                      <span className="rounded bg-zinc-800 px-1.5 py-0.5 font-mono text-[11px] text-gold-300">
                        {cit.citation_label}
                      </span>
                    )}
                  </div>
                  <span
                    className={`inline-flex items-center gap-1 font-medium ${
                      cit.quote_verified ? "text-emerald-400" : "text-amber-300"
                    }`}
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                    {cit.quote_verified ? "Quote Verified" : "Unverified Quote Replaced"}
                  </span>
                </div>
                <p className="mt-1 text-[11px] text-[var(--text-muted)]">{cit.heading_path}</p>
                <blockquote className="mt-2 border-l-2 border-gold-500/60 pl-2.5 italic text-[var(--text-secondary)]">
                  &ldquo;{cit.quoted_text}&rdquo;
                </blockquote>
                <div className="mt-2 flex flex-wrap items-center gap-3 text-[11px] text-[var(--text-muted)]">
                  {cit.para_from !== null && cit.para_to !== null && (
                    <span>
                      Paras {cit.para_from}–{cit.para_to}
                    </span>
                  )}
                  {cit.page_from !== null && cit.page_to !== null && (
                    <span>
                      Pages {cit.page_from}–{cit.page_to}
                    </span>
                  )}
                  {cit.source_url && (
                    <a
                      href={cit.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-gold-400 hover:underline"
                    >
                      Official Source <ExternalLink className="h-3 w-3" aria-hidden="true" />
                    </a>
                  )}
                </div>
              </div>
            );
          })}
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

  const structured: StructuredLegalAnswer | null = msg.structured_answer_json;
  const citations: VerifiedCitation[] = msg.citations_json ?? [];
  const warnings = msg.warnings_json ?? [];
  const isAbstained = msg.verification_status === "abstained" || structured?.abstained;

  return (
    <article className="flex gap-3">
      <div className="mt-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-gold-400">
        <Scale className="h-3.5 w-3.5" aria-hidden="true" />
      </div>
      <div className="min-w-0 flex-1 space-y-3">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="font-medium text-[var(--text-primary)]">BharatLaw AI</span>
          {msg.model_name && (
            <span className="rounded-full bg-[var(--bg-surface)] px-2 py-0.5 font-mono text-[10px] text-[var(--text-muted)]">
              {msg.model_name}
            </span>
          )}
          <span
            className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
              isAbstained || msg.verification_status === "partial_unverified_stripped"
                ? "bg-amber-950/70 text-amber-200 ring-1 ring-amber-500/30"
                : "bg-emerald-950/70 text-emerald-300 ring-1 ring-emerald-500/30"
            }`}
          >
            {isAbstained
              ? "Abstained — Insufficient Authority"
              : msg.verification_status === "partial_unverified_stripped"
                ? "Verified (Unverified Claims Stripped)"
                : "Citations Verified"}
          </span>
        </div>

        {warnings.length > 0 && (
          <div className="space-y-1 rounded-xl border border-amber-500/35 bg-amber-950/25 p-3 text-xs text-amber-200">
            {warnings.map((w) => (
              <p key={w} className="flex items-start gap-2">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>{w}</span>
              </p>
            ))}
          </div>
        )}

        {structured ? (
          <div className="space-y-3 text-sm leading-relaxed text-[var(--text-primary)]">
            <p className="whitespace-pre-wrap">{structured.direct_answer}</p>

            <div className="grid gap-2.5 md:grid-cols-2">
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]/70 p-3">
                <h4 className="text-[10px] font-semibold uppercase tracking-wide text-gold-400">
                  Applicable Provisions
                </h4>
                <p className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">
                  {structured.applicable_provisions}
                </p>
              </div>
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]/70 p-3">
                <h4 className="text-[10px] font-semibold uppercase tracking-wide text-gold-400">
                  Relevant Judgments
                </h4>
                <p className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">
                  {structured.relevant_judgments}
                </p>
              </div>
            </div>

            <div className="grid gap-2.5 md:grid-cols-2">
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]/70 p-3">
                <h4 className="text-[10px] font-semibold uppercase tracking-wide text-emerald-400">
                  Current Legal Position
                </h4>
                <p className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">
                  {structured.current_legal_position}
                </p>
              </div>
              <div className="rounded-xl border border-amber-500/30 bg-amber-950/15 p-3">
                <h4 className="text-[10px] font-semibold uppercase tracking-wide text-amber-300">
                  Secondary Commentary
                </h4>
                <p className="mt-1 text-xs leading-relaxed text-amber-100/80">
                  {structured.secondary_commentary}
                </p>
              </div>
            </div>

            <p className="text-[11px] text-[var(--text-muted)]">
              <ShieldCheck className="mr-1 inline h-3 w-3 text-gold-500/70" aria-hidden="true" />
              {structured.limitations}
            </p>
          </div>
        ) : (
          <p className="whitespace-pre-wrap text-sm leading-relaxed text-[var(--text-primary)]">
            {msg.content}
          </p>
        )}

        <CitationBlock citations={citations} />
      </div>
    </article>
  );
}

export function AssistantPage() {
  const { user, isLoading } = useAuth();
  const queryClient = useQueryClient();
  const [searchParams] = useSearchParams();

  const [activeSessionId, setActiveSessionId] = useState<string | null>(
    searchParams.get("session")
  );
  const [showHistory, setShowHistory] = useState(false);
  const [query, setQuery] = useState(searchParams.get("q") ?? "");
  const [asOfDate, setAsOfDate] = useState(searchParams.get("as_of_date") ?? "");
  const [authorityLevel, setAuthorityLevel] = useState("");
  const [useStream, setUseStream] = useState(false);
  const [streamPreview, setStreamPreview] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const sessParam = searchParams.get("session");
    if (sessParam) setActiveSessionId(sessParam);
    const qParam = searchParams.get("q");
    if (qParam) setQuery(qParam);
    const dateParam = searchParams.get("as_of_date");
    if (dateParam) setAsOfDate(dateParam);
  }, [searchParams]);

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
    return (
      <div className="py-20 text-center text-sm text-[var(--text-secondary)]">
        Loading legal AI assistant session...
      </div>
    );
  }

  if (!user) {
    return (
      <div className="mx-auto mt-16 max-w-lg rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-8 text-center shadow-lg">
        <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-gold-400">
          <Scale className="h-6 w-6" aria-hidden="true" />
        </div>
        <h1 className="text-xl font-medium text-[var(--text-primary)]">
          Sign in to start private legal chats
        </h1>
        <p className="mt-2 text-xs leading-relaxed text-[var(--text-secondary)]">
          Conversations are saved strictly per account using self-hosted open-weight models. You
          can still browse laws publicly via{" "}
          <Link to="/research" className="text-gold-400 underline">
            Hybrid Search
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

  async function submitPrompt(promptOverride?: string) {
    const text = (promptOverride ?? query).trim();
    if (!text) return;
    setError(null);
    setIsSending(true);
    setStreamPreview("");

    try {
      const payload = {
        query: text,
        session_id: activeSessionId ?? undefined,
        as_of_date: asOfDate || undefined,
        authority_level: authorityLevel || undefined,
      };
      const result = useStream
        ? await askLegalQuestionStream(payload, {
            onToken: (tok) => setStreamPreview((prev) => prev + tok),
          })
        : await askLegalQuestion(payload);

      setQuery("");
      setStreamPreview("");
      setActiveSessionId(result.session_id);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["chatSessions"] }),
        queryClient.invalidateQueries({ queryKey: ["sidebarChats"] }),
        queryClient.invalidateQueries({ queryKey: ["chatSessionDetail", result.session_id] }),
      ]);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to generate grounded answer.");
    } finally {
      setIsSending(false);
    }
  }

  function handleFormSubmit(e: FormEvent) {
    e.preventDefault();
    void submitPrompt();
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void submitPrompt();
    }
  }

  const messages = detailQuery.data?.messages ?? [];

  return (
    <div className="flex min-h-[calc(100vh-8rem)] flex-col">
      {/* Compact Session Controls Strip */}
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
            onClick={() => setActiveSessionId(null)}
            className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs text-[var(--text-primary)] hover:bg-[var(--bg-surface-hover)]"
          >
            <SquarePen className="h-3.5 w-3.5 text-gold-400" aria-hidden="true" />
            New Chat
          </button>
        </div>
        <span className="hidden text-[11px] text-[var(--text-muted)] sm:inline">
          Primary authority ranked first · Unverified claims stripped
        </span>
      </div>

      {showHistory && (
        <aside
          aria-label="Conversation history"
          className="mb-4 flex flex-wrap gap-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3"
        >
          {sessionsQuery.data?.items.map((sess) => (
            <button
              key={sess.id}
              type="button"
              onClick={() => {
                setActiveSessionId(sess.id);
                setShowHistory(false);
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
          {sessionsQuery.data && sessionsQuery.data.items.length === 0 && (
            <span className="text-xs text-[var(--text-muted)]">No saved consultations yet.</span>
          )}
        </aside>
      )}

      {error && (
        <div
          role="alert"
          className="mx-auto mb-4 w-full max-w-3xl rounded-xl border border-red-400/40 bg-red-950/40 p-3.5 text-xs text-red-200"
        >
          {error}
        </div>
      )}

      {/* Centered Reading Thread */}
      <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col space-y-6 pb-6">
        {messages.length === 0 && !isSending ? (
          <div className="flex flex-1 flex-col items-center justify-center py-12 text-center">
            <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-gold-400">
              <Scale className="h-6 w-6" aria-hidden="true" />
            </div>
            <h1 className="text-2xl font-medium tracking-tight text-[var(--text-primary)] sm:text-3xl">
              What legal question should we research?
            </h1>
            <p className="mt-2 max-w-md text-xs text-[var(--text-secondary)]">
              Every answer verifies exact quotes against approved Constitution, Act, judgment, and
              licensed book records.
            </p>
            <div className="mt-6 flex flex-wrap justify-center gap-2">
              {STARTERS.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => void submitPrompt(s)}
                  className="rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3.5 py-1.5 text-xs text-[var(--text-secondary)] transition hover:border-gold-500/40 hover:text-[var(--text-primary)]"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((m) => <AssistantMessageCard key={m.id} msg={m} />)
        )}

        {isSending && (
          <div className="flex items-center gap-3 text-xs text-[var(--text-secondary)]">
            <div className="flex h-7 w-7 items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-gold-400">
              <Scale className="h-3.5 w-3.5 animate-pulse" aria-hidden="true" />
            </div>
            <span>
              {streamPreview
                ? `Drafting (awaiting verification): ${streamPreview}`
                : "Searching verified corpus & checking citations..."}
            </span>
          </div>
        )}
      </div>

      {/* Sticky Bottom ChatGPT / Codex Floating Composer */}
      <form
        onSubmit={handleFormSubmit}
        className="sticky bottom-3 mx-auto w-full max-w-3xl rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 shadow-2xl"
      >
        <label htmlFor="ask-query-input" className="sr-only">
          Ask a legal question
        </label>
        <textarea
          id="ask-query-input"
          rows={2}
          required
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Message BharatLaw AI — press Enter to send, Shift+Enter for new line..."
          className="w-full resize-none border-0 bg-transparent px-2 py-1 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus:ring-0"
        />

        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 pt-1">
          <div className="flex flex-wrap items-center gap-2">
            <Link
              to="/cases"
              aria-label="Upload private case document"
              title="Open Private Case Workspace"
              className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-[var(--border-subtle)] text-[var(--text-secondary)] transition hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)]"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
            </Link>

            <label className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1 text-[11px] text-[var(--text-secondary)]">
              <Calendar className="h-3 w-3" aria-hidden="true" />
              <span className="sr-only">Incident / As-Of Date</span>
              <input
                id="ask-as-of"
                type="date"
                value={asOfDate}
                onChange={(e) => setAsOfDate(e.target.value)}
                className="border-0 bg-transparent p-0 text-[11px] text-[var(--text-secondary)] focus:outline-none"
              />
            </label>

            <select
              id="ask-authority"
              aria-label="Authority Scope"
              value={authorityLevel}
              onChange={(e) => setAuthorityLevel(e.target.value)}
              className="rounded-full border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1 text-[11px] text-[var(--text-secondary)] focus:outline-none"
            >
              <option value="">All (Primary First)</option>
              <option value="primary">Primary Only</option>
            </select>

            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1 text-[11px] text-[var(--text-secondary)]">
              <input
                type="checkbox"
                checked={useStream}
                onChange={(e) => setUseStream(e.target.checked)}
                className="h-3 w-3 rounded accent-emerald-500"
              />
              Stream SSE
            </label>
          </div>

          <button
            type="submit"
            disabled={isSending}
            aria-label="Ask Assistant"
            className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-emerald-600 text-white transition hover:bg-emerald-500 disabled:opacity-60"
          >
            <ArrowUp className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </form>
    </div>
  );
}
