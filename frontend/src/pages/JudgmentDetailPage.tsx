import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink, FileText, GitFork } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { fetchJudgmentDetail, fetchSimilarJudgments, getJudgmentPdfUrl } from "../lib/api";

export function JudgmentDetailPage() {
  const { judgmentId = "" } = useParams();
  const [viewMode, setViewMode] = useState<"paragraphs" | "pdf">("paragraphs");

  const detailQuery = useQuery({
    queryKey: ["judgmentDetail", judgmentId],
    queryFn: () => fetchJudgmentDetail(judgmentId),
    enabled: Boolean(judgmentId),
  });

  const similarQuery = useQuery({
    queryKey: ["similarJudgments", judgmentId],
    queryFn: () => fetchSimilarJudgments({ judgment_id: judgmentId, limit: 5 }),
    enabled: Boolean(judgmentId && detailQuery.data),
  });

  const data = detailQuery.data;
  const pdfUrl = getJudgmentPdfUrl(judgmentId);

  return (
    <div className="space-y-6">
      <Link to="/judgments" className="text-xs font-medium text-navy-800 hover:underline">
        &larr; Back to Judgment Search
      </Link>

      {detailQuery.isLoading && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
          Loading judgment viewer...
        </div>
      )}

      {detailQuery.isError && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-900">
          Published judgment not found.
        </div>
      )}

      {data && (
        <>
          <header className="space-y-3 rounded-2xl border border-navy-800 bg-navy-900 p-6 text-white">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="rounded-full border border-gold-500/40 bg-navy-800 px-3 py-0.5 text-xs font-medium text-gold-400">
                {data.court.name} · {data.record_type}
              </span>
              {data.disposal && (
                <span className="rounded-full bg-emerald-950 px-3 py-0.5 text-xs font-semibold text-emerald-200">
                  Disposal: {data.disposal}
                </span>
              )}
            </div>

            <h1 className="font-serif text-2xl font-semibold">{data.case_title}</h1>
            <div className="grid gap-2 text-xs text-slate-300 sm:grid-cols-2 lg:grid-cols-3">
              <p>Case No: {data.case_number}</p>
              <p>Neutral Citation: {data.neutral_citation ?? "N/A"}</p>
              <p>Reported Citation: {data.reported_citation ?? "N/A"}</p>
              <p>Decision Date: {data.decision_date ?? "N/A"}</p>
              <p>Judges: {data.judges.length ? data.judges.join(", ") : "N/A"}</p>
              <p>Bench: {data.bench ?? "N/A"}</p>
            </div>
            <p className="text-xs text-gold-300">{data.court.binding_scope}</p>
            {data.attribution && (
              <p className="text-[11px] text-slate-300">Source Attribution: {data.attribution}</p>
            )}
          </header>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setViewMode("paragraphs")}
                className={`rounded-lg px-4 py-2 text-xs font-semibold ${
                  viewMode === "paragraphs"
                    ? "bg-navy-900 text-white"
                    : "border border-slate-300 bg-white text-navy-900"
                }`}
              >
                Paragraph Reader ({data.paragraphs.length})
              </button>
              <button
                type="button"
                onClick={() => setViewMode("pdf")}
                className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-xs font-semibold ${
                  viewMode === "pdf"
                    ? "bg-navy-900 text-white"
                    : "border border-slate-300 bg-white text-navy-900"
                }`}
              >
                <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                Original PDF Viewer
              </button>
            </div>
            <a
              href={pdfUrl}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-xs font-medium text-navy-900 hover:underline"
            >
              Open Original PDF <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
            </a>
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <div className="space-y-4 lg:col-span-2">
              {viewMode === "paragraphs" ? (
                <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
                  {data.paragraphs.map((para) => (
                    <div
                      key={para.id}
                      id={`para-${para.para_number}`}
                      className="scroll-mt-8 rounded-lg border border-slate-100 p-3 hover:bg-slate-50"
                    >
                      <div className="flex items-center justify-between text-[11px] text-slate-500">
                        <a
                          href={`#para-${para.para_number}`}
                          className="font-mono font-semibold text-navy-900 hover:underline"
                        >
                          Para {para.para_number}
                        </a>
                        {para.page_number !== null && <span>Page {para.page_number}</span>}
                      </div>
                      <p className="mt-1 font-serif text-sm leading-relaxed text-slate-900">
                        {para.text}
                      </p>
                    </div>
                  ))}
                </section>
              ) : (
                <iframe
                  title={`PDF Viewer for ${data.case_title}`}
                  src={pdfUrl}
                  className="h-[640px] w-full rounded-xl border border-slate-200 bg-slate-100"
                />
              )}
            </div>

            <aside className="space-y-4">
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <h2 className="font-serif text-base font-semibold text-navy-900">
                  AI Summary (Labeled)
                </h2>
                <p className="mt-2 text-xs text-slate-600">
                  {data.ai_summary ??
                    "AI-generated summary is not populated yet (activated in Phase 6 with strict citation verification)."}
                </p>
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <h2 className="flex items-center gap-1.5 font-serif text-base font-semibold text-navy-900">
                  <GitFork className="h-4 w-4 text-gold-500" aria-hidden="true" />
                  Verified Precedent Treatment
                </h2>
                {data.treatments_received.length === 0 && data.treatments_given.length === 0 ? (
                  <p className="mt-2 text-xs text-slate-500">
                    No verified subsequent treatment records linked yet.
                  </p>
                ) : (
                  <ul className="mt-3 space-y-2 text-xs">
                    {data.treatments_received.map((t) => (
                      <li key={t.id} className="rounded border border-slate-100 bg-slate-50 p-2.5">
                        <span className="font-mono font-semibold uppercase text-navy-900">
                          {t.relation}
                        </span>{" "}
                        by{" "}
                        <Link
                          to={`/judgments/${t.judgment_id}`}
                          className="font-medium text-navy-800 hover:underline"
                        >
                          {t.related_case_title ?? t.judgment_id}
                        </Link>{" "}
                        (Para {t.evidence_para})
                      </li>
                    ))}
                    {data.treatments_given.map((t) => (
                      <li key={t.id} className="rounded border border-slate-100 bg-slate-50 p-2.5">
                        This judgment <strong className="uppercase">{t.relation}</strong>{" "}
                        <Link
                          to={`/judgments/${t.earlier_judgment_id}`}
                          className="font-medium text-navy-800 hover:underline"
                        >
                          {t.related_case_title ?? t.earlier_judgment_id}
                        </Link>{" "}
                        (Para {t.evidence_para})
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <h2 className="font-serif text-base font-semibold text-navy-900">
                  Provisions &amp; Citations Referenced
                </h2>
                <p className="mt-2 text-xs text-slate-700">
                  <strong>Articles:</strong>{" "}
                  {data.articles_referenced.length ? data.articles_referenced.join(", ") : "None"}
                </p>
                <p className="mt-1 text-xs text-slate-700">
                  <strong>Sections:</strong>{" "}
                  {data.sections_referenced.length ? data.sections_referenced.join(", ") : "None"}
                </p>
                <p className="mt-1 text-xs text-slate-700">
                  <strong>Citations:</strong>{" "}
                  {data.citations.length
                    ? data.citations.map((c) => c.cited_label).join(", ")
                    : "None"}
                </p>
              </div>

              {similarQuery.data && similarQuery.data.items.length > 0 && (
                <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                  <h2 className="font-serif text-base font-semibold text-navy-900">
                    Comparable Judgments (Metadata Overlap)
                  </h2>
                  <ul className="mt-2 space-y-2 text-xs">
                    {similarQuery.data.items.map((sim) => (
                      <li key={sim.judgment.id} className="rounded border border-slate-100 p-2">
                        <Link
                          to={`/judgments/${sim.judgment.id}`}
                          className="font-medium text-navy-900 hover:underline"
                        >
                          {sim.judgment.case_title}
                        </Link>
                        <p className="mt-0.5 text-[11px] text-slate-500">
                          {sim.comparison_factors.join(" · ")}
                        </p>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </aside>
          </div>
        </>
      )}
    </div>
  );
}
