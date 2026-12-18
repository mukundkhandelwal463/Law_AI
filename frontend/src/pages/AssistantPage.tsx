import { FormEvent, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  MessageSquarePlus,
  Send,
  ShieldCheck,
} from "lucide-react";
import { Link } from "react-router-dom";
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

function CitationBlock({ citations }: { citations: VerifiedCitation[] }) {
  const [expanded, setExpanded] = useState(true);
  if (citations.length === 0) {
    return null;
  }

  const primary = citations.filter((c) => c.authority_level === "primary");
  const secondary = citations.filter((c) => c.authority_level !== "primary");

  return (
    <div className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-3">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="flex w-full items-center justify-between text-left text-xs font-semibold text-navy-900"
      >
        <span>
          Verified Source Citations ({primary.length} Primary · {secondary.length} Secondary)
        </span>
        {expanded ? (
          <ChevronUp className="h-4 w-4" aria-hidden="true" />
        ) : (
          <ChevronDown className="h-4 w-4" aria-hidden="true" />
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
                    ? "border-navy-200 bg-white"
                    : "border-amber-200 bg-amber-50/70"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                        isPrimary
                          ? "bg-navy-900 text-gold-400"
                          : "bg-amber-200 text-amber-950"
                      }`}
                    >
                      {isPrimary ? "Primary Authority" : "Secondary Source"}
                    </span>
                    <span className="font-semibold text-navy-900">{cit.title}</span>
                    {cit.citation_label && (
                      <span className="rounded bg-gold-100 px-1.5 py-0.5 font-mono text-[11px] text-navy-900">
                        {cit.citation_label}
                      </span>
                    )}
                  </div>
                  <span
                    className={`inline-flex items-center gap-1 font-medium ${
                      cit.quote_verified ? "text-emerald-700" : "text-amber-800"
                    }`}
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                    {cit.quote_verified ? "Quote Verified" : "Unverified Quote Replaced"}
                  </span>
                </div>
                <p className="mt-1 text-[11px] text-slate-500">{cit.heading_path}</p>
                <blockquote className="mt-2 border-l-2 border-gold-400 pl-2.5 italic text-slate-700">
                  &ldquo;{cit.quoted_text}&rdquo;
                </blockquote>
                <div className="mt-2 flex flex-wrap items-center gap-3 text-[11px] text-slate-500">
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
                      className="inline-flex items-center gap-1 text-navy-800 hover:underline"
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
        <div className="max-w-2xl rounded-2xl bg-navy-900 px-4 py-3 text-sm text-white shadow-sm">
          <p className="text-[11px] font-medium uppercase tracking-wide text-gold-400">Your Query</p>
          <p className="mt-1 whitespace-pre-wrap">{msg.content}</p>
        </div>
      </div>
    );
  }

  const structured: StructuredLegalAnswer | null = msg.structured_answer_json;
  const citations: VerifiedCitation[] = msg.citations_json ?? [];
  const warnings = msg.warnings_json ?? [];
  const isAbstained = msg.verification_status === "abstained" || structured?.abstained;

  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
        <div className="flex items-center gap-2 text-xs">
          <ShieldCheck className="h-4 w-4 text-navy-800" aria-hidden="true" />
          <span className="font-semibold text-navy-900">Verified Legal Research Assistant</span>
          {msg.model_name && (
            <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-600">
              {msg.model_name}
            </span>
          )}
        </div>
        <span
          className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
            isAbstained
              ? "bg-amber-100 text-amber-900"
              : msg.verification_status === "partial_unverified_stripped"
                ? "bg-amber-100 text-amber-900"
                : "bg-emerald-100 text-emerald-900"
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
        <div className="mt-3 space-y-1 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950">
          {warnings.map((w) => (
            <p key={w} className="flex items-start gap-2">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>{w}</span>
            </p>
          ))}
        </div>
      )}

      {structured ? (
        <div className="mt-4 space-y-3 text-sm text-slate-800">
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wide text-navy-800">
              Direct Answer
            </h3>
            <p className="mt-1 whitespace-pre-wrap leading-relaxed">{structured.direct_answer}</p>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            <div className="rounded-lg bg-slate-50 p-3">
              <h4 className="text-xs font-semibold uppercase tracking-wide text-navy-800">
                Applicable Provisions
              </h4>
              <p className="mt-1 text-xs leading-relaxed text-slate-700">
                {structured.applicable_provisions}
              </p>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <h4 className="text-xs font-semibold uppercase tracking-wide text-navy-800">
                Relevant Judgments
              </h4>
              <p className="mt-1 text-xs leading-relaxed text-slate-700">
                {structured.relevant_judgments}
              </p>
            </div>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            <div className="rounded-lg bg-slate-50 p-3">
              <h4 className="text-xs font-semibold uppercase tracking-wide text-navy-800">
                Current Legal Position
              </h4>
              <p className="mt-1 text-xs leading-relaxed text-slate-700">
                {structured.current_legal_position}
              </p>
            </div>
            <div className="rounded-lg border border-amber-200 bg-amber-50/50 p-3">
              <h4 className="text-xs font-semibold uppercase tracking-wide text-amber-950">
                Secondary Commentary (Supplementary Only)
              </h4>
              <p className="mt-1 text-xs leading-relaxed text-amber-950">
                {structured.secondary_commentary}
              </p>
            </div>
          </div>
          <p className="text-xs text-slate-500">
            <strong>Limitations &amp; Scope:</strong> {structured.limitations}
          </p>
        </div>
      ) : (
        <p className="mt-3 whitespace-pre-wrap text-sm text-slate-800">{msg.content}</p>
      )}

      <CitationBlock citations={citations} />
    </article>
  );
}

export function AssistantPage() {
  const { user, isLoading } = useAuth();
  const queryClient = useQueryClient();

  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [asOfDate, setAsOfDate] = useState("");
  const [authorityLevel, setAuthorityLevel] = useState("");
  const [useStream, setUseStream] = useState(false);
  const [streamPreview, setStreamPreview] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
      <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
        Loading legal AI assistant session...
      </div>
    );
  }

  if (!user) {
    return (
      <div className="mx-auto max-w-2xl rounded-2xl border border-navy-200 bg-white p-8 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-wider text-gold-600">
          Phase 6 · Verified AI Legal Assistant
        </p>
        <h1 className="mt-2 font-serif text-2xl font-semibold text-navy-900">
          Sign In to Start Private Legal Research Sessions
        </h1>
        <p className="mt-3 text-sm leading-relaxed text-slate-600">
          Conversations with the AI Legal Assistant are persisted strictly per user account and use
          operator-hosted open-weight models (never external commercial LLM APIs). Public statutory
          lookup remains open without sign-in on{" "}
          <Link to="/research" className="font-semibold text-navy-900 underline">
            Hybrid Search
          </Link>
          .
        </p>
        <div className="mt-6 flex gap-3">
          <Link
            to="/login"
            className="rounded-lg bg-navy-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-navy-800"
          >
            Sign In
          </Link>
          <Link
            to="/signup"
            className="rounded-lg border border-slate-300 px-5 py-2.5 text-sm font-semibold text-navy-900 hover:bg-slate-50"
          >
            Register Account
          </Link>
        </div>
      </div>
    );
  }

  async function handleAsk(e: FormEvent) {
    e.preventDefault();
    if (!query.trim()) return;
    setError(null);
    setIsSending(true);
    setStreamPreview("");

    try {
      const payload = {
        query: query.trim(),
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
        queryClient.invalidateQueries({ queryKey: ["chatSessionDetail", result.session_id] }),
      ]);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to generate grounded answer.");
    } finally {
      setIsSending(false);
    }
  }

  const messages = detailQuery.data?.messages ?? [];

  return (
    <div className="grid gap-6 lg:grid-cols-4">
      <aside
        aria-label="Conversation history"
        className="space-y-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm lg:col-span-1"
      >
        <div className="flex items-center justify-between">
          <h2 className="font-serif text-base font-semibold text-navy-900">Consultations</h2>
          <button
            type="button"
            onClick={() => setActiveSessionId(null)}
            className="inline-flex items-center gap-1 rounded-lg bg-navy-900 px-2.5 py-1.5 text-xs font-semibold text-gold-400 hover:bg-navy-800"
          >
            <MessageSquarePlus className="h-3.5 w-3.5" aria-hidden="true" />
            New Chat
          </button>
        </div>

        <div className="space-y-1.5">
          {sessionsQuery.data?.items.map((sess) => (
            <button
              key={sess.id}
              type="button"
              onClick={() => setActiveSessionId(sess.id)}
              className={`w-full rounded-lg border px-3 py-2 text-left text-xs transition ${
                activeSessionId === sess.id
                  ? "border-gold-500 bg-navy-900 text-white"
                  : "border-slate-200 bg-slate-50 text-slate-800 hover:bg-slate-100"
              }`}
            >
              <p className="truncate font-medium">{sess.title}</p>
              <p className="mt-0.5 text-[10px] opacity-75">
                {sess.as_of_date ? `As of ${sess.as_of_date}` : "Latest law"} · {sess.language}
              </p>
            </button>
          ))}
          {sessionsQuery.data && sessionsQuery.data.items.length === 0 && (
            <p className="text-xs text-slate-500">No saved consultations yet.</p>
          )}
        </div>
      </aside>

      <section className="space-y-5 lg:col-span-3">
        <div className="rounded-2xl border border-navy-800 bg-navy-900 p-6 text-white">
          <p className="text-xs uppercase tracking-wider text-gold-400">
            Phase 6 · Self-Hosted Open-Weight Legal Assistant
          </p>
          <h1 className="mt-1 font-serif text-2xl font-semibold">
            Citation-Verified Indian Legal AI Consultation
          </h1>
          <p className="mt-1 text-xs text-slate-300">
            Every citation and quoted span is verified against approved corpus passages before
            display. Fabricated citations are stripped and unanswerable questions are declined.
          </p>
        </div>

        {error && (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900">
            {error}
          </div>
        )}

        <div className="space-y-4">
          {messages.length === 0 && !isSending && (
            <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-600">
              Ask a multi-turn legal question below, optionally setting an incident/as-of date to
              resolve historical versions or the 1 July 2024 BNS/BNSS/BSA transition.
            </div>
          )}

          {messages.map((m) => (
            <AssistantMessageCard key={m.id} msg={m} />
          ))}

          {isSending && streamPreview && (
            <div className="rounded-xl border border-slate-200 bg-white p-4 font-mono text-xs text-slate-600">
              Streaming open-weight draft (awaiting post-generation verification): {streamPreview}
            </div>
          )}
        </div>

        <form
          onSubmit={(e) => void handleAsk(e)}
          className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
        >
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label htmlFor="ask-as-of" className="block text-xs font-medium text-slate-700">
                Incident / As-Of Date
              </label>
              <input
                id="ask-as-of"
                type="date"
                value={asOfDate}
                onChange={(e) => setAsOfDate(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
            </div>

            <div>
              <label htmlFor="ask-authority" className="block text-xs font-medium text-slate-700">
                Authority Scope
              </label>
              <select
                id="ask-authority"
                value={authorityLevel}
                onChange={(e) => setAuthorityLevel(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
              >
                <option value="">All (Primary Law First)</option>
                <option value="primary">Primary Authority Only</option>
              </select>
            </div>

            <label className="mt-5 flex items-center gap-2 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={useStream}
                onChange={(e) => setUseStream(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300"
              />
              Stream draft via SSE
            </label>
          </div>

          <div className="flex flex-col gap-3 sm:flex-row">
            <label htmlFor="ask-query-input" className="sr-only">
              Ask a legal question
            </label>
            <textarea
              id="ask-query-input"
              rows={2}
              required
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask about Articles, statutory provisions, BNS/IPC applicability on an incident date, or judgments..."
              className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-navy-900 focus:outline-none"
            />
            <button
              type="submit"
              disabled={isSending}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-navy-900 px-5 py-2.5 text-sm font-semibold text-gold-400 hover:bg-navy-800 disabled:opacity-60"
            >
              <Send className="h-4 w-4" aria-hidden="true" />
              {isSending ? "Verifying..." : "Ask Assistant"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
