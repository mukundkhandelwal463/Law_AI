import { FormEvent, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldAlert } from "lucide-react";
import { Link, Navigate } from "react-router-dom";
import {
  ActKind,
  adminCreateAct,
  adminParseDocumentToAct,
  ApiClientError,
  fetchLegislation,
  fetchReviewQueue,
  JurisdictionLevel,
} from "../lib/api";
import { useAuth } from "../lib/useAuth";

export function AdminLegislationPage() {
  const { user, isLoading, isAdminPanelUser } = useAuth();
  const queryClient = useQueryClient();

  const approvedDocsQuery = useQuery({
    queryKey: ["approvedDocsForParsing"],
    queryFn: () => fetchReviewQueue("published", 1, 50),
    enabled: Boolean(isAdminPanelUser),
  });

  const actsQuery = useQuery({
    queryKey: ["adminActsList"],
    queryFn: () => fetchLegislation({ page: 1 }),
    enabled: Boolean(isAdminPanelUser),
  });

  const [documentId, setDocumentId] = useState("");
  const [shortTitle, setShortTitle] = useState("");
  const [actNumber, setActNumber] = useState("");
  const [year, setYear] = useState(2023);
  const [kind, setKind] = useState<ActKind>("central_act");
  const [jurisdiction, setJurisdiction] = useState<JurisdictionLevel>("central");
  const [commencementDate, setCommencementDate] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (isLoading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
        Verifying permissions...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  if (!isAdminPanelUser) {
    return (
      <div role="alert" className="mx-auto max-w-xl rounded-2xl border border-red-200 bg-red-50 p-8 text-red-950">
        <div className="flex items-center gap-3">
          <ShieldAlert className="h-6 w-6 text-red-700" aria-hidden="true" />
          <h1 className="font-serif text-xl font-semibold">403 — Access Denied</h1>
        </div>
        <p className="mt-2 text-sm">Only authorized reviewers and admins can structure legislation.</p>
      </div>
    );
  }

  const effectiveDocId = documentId || approvedDocsQuery.data?.items[0]?.id || "";

  async function handleParseDocument(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!effectiveDocId) {
      setError("Publish a Constitution or Act document in Phase 2 review first.");
      return;
    }
    setError(null);
    setFeedback(null);
    try {
      const res = await adminParseDocumentToAct(effectiveDocId, {
        short_title: shortTitle,
        act_number: actNumber.trim() || undefined,
        year,
        kind,
        jurisdiction,
        commencement_date: commencementDate || undefined,
        publish: true,
      });
      const warnSuffix = res.warnings.length > 0 ? ` Warnings: ${res.warnings.join(", ")}` : "";
      setFeedback(
        `Structured "${res.act.short_title}" with ${res.provisions_created} provisions.${warnSuffix}`
      );
      setShortTitle("");
      await queryClient.invalidateQueries({ queryKey: ["adminActsList"] });
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to parse document.");
    }
  }

  async function handleCreateEmptyAct(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setFeedback(null);
    try {
      const act = await adminCreateAct({
        short_title: shortTitle,
        act_number: actNumber.trim() || undefined,
        year,
        kind,
        jurisdiction,
        commencement_date: commencementDate || undefined,
      });
      setFeedback(`Created Act "${act.short_title}" (${act.id}).`);
      setShortTitle("");
      await queryClient.invalidateQueries({ queryKey: ["adminActsList"] });
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create Act.");
    }
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-navy-800 bg-navy-900 p-6 text-white">
        <div>
          <p className="text-xs uppercase tracking-wider text-gold-400">
            Phase 3 · Structured Legislation
          </p>
          <h1 className="mt-1 font-serif text-2xl font-semibold">
            Constitution &amp; Acts Parser &amp; Versioning
          </h1>
        </div>
        <Link
          to="/admin"
          className="rounded-lg border border-slate-500 px-4 py-2 text-xs font-medium text-white hover:border-gold-400"
        >
          Back to Admin Governance
        </Link>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900">
          {error}
        </div>
      )}
      {feedback && (
        <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
          {feedback}
        </div>
      )}

      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="font-serif text-lg font-semibold text-navy-900">
          Parse Approved Document into Structured Provisions
        </h2>
        <form onSubmit={handleParseDocument} className="mt-4 grid gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <label htmlFor="leg-doc-id" className="block text-xs font-medium text-navy-900">
              Published Source Document
            </label>
            <select
              id="leg-doc-id"
              value={effectiveDocId}
              onChange={(e) => setDocumentId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              {approvedDocsQuery.data?.items.map((doc) => (
                <option key={doc.id} value={doc.id}>
                  {doc.title} ({doc.doc_type})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="leg-title" className="block text-xs font-medium text-navy-900">
              Act / Constitution Short Title
            </label>
            <input
              id="leg-title"
              type="text"
              required
              value={shortTitle}
              onChange={(e) => setShortTitle(e.target.value)}
              placeholder="e.g. Bharatiya Nyaya Sanhita, 2023"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="leg-num" className="block text-xs font-medium text-navy-900">
              Act Number (Optional)
            </label>
            <input
              id="leg-num"
              type="text"
              value={actNumber}
              onChange={(e) => setActNumber(e.target.value)}
              placeholder="Act 45 of 2023"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="leg-kind" className="block text-xs font-medium text-navy-900">
              Instrument Kind
            </label>
            <select
              id="leg-kind"
              value={kind}
              onChange={(e) => setKind(e.target.value as ActKind)}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="constitution">Constitution</option>
              <option value="central_act">Central Act</option>
              <option value="state_act">State Act</option>
              <option value="rules">Rules</option>
              <option value="ordinance">Ordinance</option>
            </select>
          </div>
          <div>
            <label htmlFor="leg-jurisdiction" className="block text-xs font-medium text-navy-900">
              Jurisdiction
            </label>
            <select
              id="leg-jurisdiction"
              value={jurisdiction}
              onChange={(e) => setJurisdiction(e.target.value as JurisdictionLevel)}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="central">Central</option>
              <option value="state">State / UT</option>
            </select>
          </div>
          <div>
            <label htmlFor="leg-year" className="block text-xs font-medium text-navy-900">
              Year
            </label>
            <input
              id="leg-year"
              type="number"
              min={1800}
              max={2100}
              value={year}
              onChange={(e) => setYear(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="leg-commence" className="block text-xs font-medium text-navy-900">
              Commencement Date
            </label>
            <input
              id="leg-commence"
              type="date"
              value={commencementDate}
              onChange={(e) => setCommencementDate(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div className="flex flex-wrap gap-3 sm:col-span-2">
            <button
              type="submit"
              className="rounded-lg bg-navy-900 px-4 py-2 text-xs font-semibold text-white hover:bg-navy-800"
            >
              Parse Approved Document into Provisions
            </button>
            <button
              type="button"
              onClick={(e) => void handleCreateEmptyAct(e as unknown as FormEvent<HTMLFormElement>)}
              className="rounded-lg border border-navy-800 px-4 py-2 text-xs font-semibold text-navy-900 hover:bg-slate-50"
            >
              Create Act Metadata Only
            </button>
          </div>
        </form>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="font-serif text-lg font-semibold text-navy-900">
          Published Acts ({actsQuery.data?.total ?? 0})
        </h2>
        <div className="mt-3 space-y-2 text-sm">
          {actsQuery.data?.items.map((act) => (
            <div key={act.id} className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 p-3">
              <div>
                <p className="font-medium text-navy-900">{act.short_title}</p>
                <p className="text-xs text-slate-600">
                  {act.kind} · Commencement: {act.commencement_date ?? "N/A"}
                </p>
              </div>
              <Link to={`/legislation/${act.id}`} className="text-xs font-semibold text-navy-900 hover:underline">
                View
              </Link>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
