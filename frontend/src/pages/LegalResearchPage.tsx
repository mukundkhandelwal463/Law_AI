import { FormEvent, useState } from "react";
import { AlertTriangle, BookOpen, ExternalLink, Scale, Search } from "lucide-react";
import { ApiClientError, LegalSearchResponse, RetrievalHit, searchLegalHybrid } from "../lib/api";

function HitCard({ hit }: { hit: RetrievalHit }) {
  const isPrimary = hit.authority_level === "primary";
  return (
    <article
      className={`rounded-xl border p-5 shadow-sm ${
        isPrimary
          ? "border-navy-200 bg-white"
          : "border-amber-200 bg-amber-50/40"
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span
              className={`rounded-full px-2.5 py-0.5 font-semibold uppercase ${
                isPrimary
                  ? "bg-navy-900 text-gold-400"
                  : "bg-amber-200 text-amber-950"
              }`}
            >
              {isPrimary ? "Primary Authority" : "Secondary Commentary"}
            </span>
            <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-slate-700">
              {hit.source_type}
            </span>
            {hit.court_level && (
              <span className="rounded bg-slate-100 px-2 py-0.5 text-slate-700">
                {hit.court_level}
              </span>
            )}
            {hit.state && (
              <span className="rounded bg-slate-100 px-2 py-0.5 text-slate-700">
                {hit.state}
              </span>
            )}
            {hit.citation_label && (
              <span className="rounded bg-gold-100 px-2 py-0.5 font-mono text-navy-900">
                {hit.citation_label}
              </span>
            )}
          </div>
          <h3 className="mt-2 font-serif text-lg font-semibold text-navy-900">{hit.title}</h3>
          <p className="text-xs font-medium text-slate-600">{hit.heading_path}</p>
        </div>

        <div className="text-right text-xs">
          <div className="font-mono font-semibold text-navy-900">
            Score {hit.score.toFixed(3)}
          </div>
          <div className="mt-1 flex flex-wrap justify-end gap-1">
            {hit.match_sources.map((src) => (
              <span
                key={src}
                className="rounded border border-slate-300 bg-white px-1.5 py-0.5 font-mono text-[11px] text-slate-700"
              >
                {src}
              </span>
            ))}
          </div>
        </div>
      </div>

      <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-slate-800">{hit.text}</p>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs text-slate-500">
        <div className="flex flex-wrap gap-3">
          {hit.para_from !== null && hit.para_to !== null && (
            <span>
              Paras {hit.para_from}–{hit.para_to}
            </span>
          )}
          {hit.page_from !== null && hit.page_to !== null && (
            <span>
              Pages {hit.page_from}–{hit.page_to}
            </span>
          )}
          {(hit.effective_from || hit.effective_to) && (
            <span>
              Effective: {hit.effective_from ?? "start"} to {hit.effective_to ?? "present"}
            </span>
          )}
          {hit.decision_date && <span>Decided: {hit.decision_date}</span>}
          <span>Status: {hit.status}</span>
        </div>

        {hit.source_url && (
          <a
            href={hit.source_url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 font-medium text-navy-800 hover:underline"
          >
            Official Source <ExternalLink className="h-3 w-3" aria-hidden="true" />
          </a>
        )}
      </div>
    </article>
  );
}

export function LegalResearchPage() {
  const [query, setQuery] = useState("");
  const [asOfDate, setAsOfDate] = useState("");
  const [authorityLevel, setAuthorityLevel] = useState("");
  const [sourceType, setSourceType] = useState("");
  const [courtLevel, setCourtLevel] = useState("");
  const [stateFilter, setStateFilter] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<LegalSearchResponse | null>(null);

  async function handleSearch(e: FormEvent) {
    e.preventDefault();
    if (!query.trim()) {
      return;
    }
    setIsLoading(true);
    setError(null);
    try {
      const res = await searchLegalHybrid({
        query: query.trim(),
        as_of_date: asOfDate || undefined,
        authority_level: authorityLevel || undefined,
        source_type: sourceType || undefined,
        court_level: courtLevel || undefined,
        state: stateFilter.trim() || undefined,
        top_k: 12,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Hybrid legal search failed.");
    } finally {
      setIsLoading(false);
    }
  }

  const primaryHits = result?.hits.filter((h) => h.authority_level === "primary") ?? [];
  const secondaryHits = result?.hits.filter((h) => h.authority_level !== "primary") ?? [];

  return (
    <div className="space-y-8">
      <div className="rounded-2xl border border-navy-800 bg-navy-900 p-6 text-white shadow-sm">
        <p className="text-xs uppercase tracking-wider text-gold-400">
          Phase 5 · Hybrid Legal Retrieval Engine
        </p>
        <h1 className="mt-1 font-serif text-2xl font-semibold">
          Global Legal Research (Exact Citation + FTS + Vector RRF)
        </h1>
        <p className="mt-2 max-w-3xl text-sm text-slate-300">
          Searches only verified and published sources using reciprocal rank fusion and authority
          reranking. Primary legislation and binding judgments are always separated from secondary
          books and commentaries.
        </p>

        <form onSubmit={(e) => void handleSearch(e)} className="mt-6 space-y-4">
          <div className="flex flex-col gap-3 sm:flex-row">
            <label htmlFor="hybrid-search-input" className="sr-only">
              Legal research query
            </label>
            <input
              id="hybrid-search-input"
              type="text"
              required
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask or search: Article 21 personal liberty, Section 318 BNS, 2017 INSC 801..."
              className="flex-1 rounded-lg border border-navy-700 bg-navy-950 px-4 py-2.5 text-sm text-white placeholder:text-slate-400 focus:border-gold-400 focus:outline-none"
            />
            <button
              type="submit"
              disabled={isLoading}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-gold-500 px-5 py-2.5 text-sm font-semibold text-navy-950 hover:bg-gold-400 disabled:opacity-60"
            >
              <Search className="h-4 w-4" aria-hidden="true" />
              {isLoading ? "Searching..." : "Search Legal Corpus"}
            </button>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <div>
              <label htmlFor="filter-as-of" className="block text-xs text-slate-300">
                As-of Date (Temporal Resolution)
              </label>
              <input
                id="filter-as-of"
                type="date"
                value={asOfDate}
                onChange={(e) => setAsOfDate(e.target.value)}
                className="mt-1 w-full rounded-lg border border-navy-700 bg-navy-950 px-2.5 py-1.5 text-xs text-white"
              />
            </div>

            <div>
              <label htmlFor="filter-authority" className="block text-xs text-slate-300">
                Authority Priority
              </label>
              <select
                id="filter-authority"
                value={authorityLevel}
                onChange={(e) => setAuthorityLevel(e.target.value)}
                className="mt-1 w-full rounded-lg border border-navy-700 bg-navy-950 px-2.5 py-1.5 text-xs text-white"
              >
                <option value="">All (Primary First)</option>
                <option value="primary">Primary Authority Only</option>
                <option value="secondary">Secondary Works Only</option>
              </select>
            </div>

            <div>
              <label htmlFor="filter-source-type" className="block text-xs text-slate-300">
                Source Category
              </label>
              <select
                id="filter-source-type"
                value={sourceType}
                onChange={(e) => setSourceType(e.target.value)}
                className="mt-1 w-full rounded-lg border border-navy-700 bg-navy-950 px-2.5 py-1.5 text-xs text-white"
              >
                <option value="">All Sources</option>
                <option value="constitution">Constitution</option>
                <option value="legislation">Legislation</option>
                <option value="judgment">Judgment</option>
                <option value="court_order">Court Order</option>
                <option value="notification">Notification</option>
                <option value="book">Book</option>
                <option value="commentary">Commentary</option>
                <option value="academic_paper">Academic Paper</option>
              </select>
            </div>

            <div>
              <label htmlFor="filter-court" className="block text-xs text-slate-300">
                Court Level
              </label>
              <select
                id="filter-court"
                value={courtLevel}
                onChange={(e) => setCourtLevel(e.target.value)}
                className="mt-1 w-full rounded-lg border border-navy-700 bg-navy-950 px-2.5 py-1.5 text-xs text-white"
              >
                <option value="">Any Court</option>
                <option value="supreme_court">Supreme Court</option>
                <option value="high_court">High Court</option>
                <option value="district_court">District Court</option>
                <option value="tribunal">Tribunal</option>
              </select>
            </div>

            <div>
              <label htmlFor="filter-state" className="block text-xs text-slate-300">
                State Jurisdiction
              </label>
              <input
                id="filter-state"
                type="text"
                value={stateFilter}
                onChange={(e) => setStateFilter(e.target.value)}
                placeholder="e.g. Maharashtra"
                className="mt-1 w-full rounded-lg border border-navy-700 bg-navy-950 px-2.5 py-1.5 text-xs text-white placeholder:text-slate-500"
              />
            </div>
          </div>
        </form>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900">
          {error}
        </div>
      )}

      {result && (
        <div className="space-y-6">
          <section
            aria-label="Query understanding signals"
            className="rounded-xl border border-slate-200 bg-white p-4 text-xs text-slate-700 shadow-sm"
          >
            <div className="flex flex-wrap items-center gap-3">
              <span>
                <strong>Detected Language:</strong> {result.analysis.language}
              </span>
              {result.analysis.detected_event_date && (
                <span>
                  <strong>Active As-Of Date:</strong> {result.analysis.detected_event_date}
                </span>
              )}
              {result.analysis.articles.length > 0 && (
                <span>
                  <strong>Articles:</strong> {result.analysis.articles.join(", ")}
                </span>
              )}
              {result.analysis.sections.length > 0 && (
                <span>
                  <strong>Sections:</strong> {result.analysis.sections.join(", ")}
                </span>
              )}
              {result.analysis.citations.length > 0 && (
                <span>
                  <strong>Citations:</strong> {result.analysis.citations.join(", ")}
                </span>
              )}
            </div>

            {result.warnings.length > 0 && (
              <div className="mt-3 space-y-1 rounded-lg border border-amber-300 bg-amber-50 p-3 text-amber-950">
                {result.warnings.map((w) => (
                  <p key={w} className="flex items-start gap-2">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>{w}</span>
                  </p>
                ))}
              </div>
            )}
          </section>

          {result.hits.length === 0 ? (
            <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-600">
              No verified primary or secondary passages matched those filters. Verify that target
              documents are approved and indexed or adjust the as-of date.
            </div>
          ) : (
            <div className="space-y-8">
              {primaryHits.length > 0 && (
                <section aria-labelledby="primary-authority-heading" className="space-y-4">
                  <div className="flex items-center gap-2 border-b border-navy-200 pb-2">
                    <Scale className="h-5 w-5 text-navy-900" aria-hidden="true" />
                    <h2
                      id="primary-authority-heading"
                      className="font-serif text-xl font-semibold text-navy-900"
                    >
                      Primary Legal Authority ({primaryHits.length})
                    </h2>
                  </div>
                  <div className="space-y-4">
                    {primaryHits.map((hit) => (
                      <HitCard key={hit.chunk_id} hit={hit} />
                    ))}
                  </div>
                </section>
              )}

              {secondaryHits.length > 0 && (
                <section aria-labelledby="secondary-sources-heading" className="space-y-4">
                  <div className="flex items-center gap-2 border-b border-amber-200 pb-2">
                    <BookOpen className="h-5 w-5 text-amber-800" aria-hidden="true" />
                    <h2
                      id="secondary-sources-heading"
                      className="font-serif text-xl font-semibold text-amber-950"
                    >
                      Secondary Books &amp; Commentary ({secondaryHits.length})
                    </h2>
                    <span className="ml-auto text-xs text-amber-900">
                      Supplementary explanation only — not binding statute or precedent
                    </span>
                  </div>
                  <div className="space-y-4">
                    {secondaryHits.map((hit) => (
                      <HitCard key={hit.chunk_id} hit={hit} />
                    ))}
                  </div>
                </section>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
