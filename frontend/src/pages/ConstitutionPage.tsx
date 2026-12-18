import { FormEvent, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BookMarked, Calendar, ExternalLink, Search } from "lucide-react";
import { ApiClientError, fetchConstitution, fetchConstitutionArticle } from "../lib/api";

export function ConstitutionPage() {
  const [searchInput, setSearchInput] = useState("");
  const [activeQuery, setActiveQuery] = useState("");
  const [asOfDate, setAsOfDate] = useState("");
  const [selectedArticle, setSelectedArticle] = useState<string | null>(null);

  const constitutionQuery = useQuery({
    queryKey: ["constitution", activeQuery, asOfDate],
    queryFn: () => fetchConstitution({ q: activeQuery, as_of: asOfDate || undefined }),
    retry: false,
  });

  const articleDetailQuery = useQuery({
    queryKey: ["constitutionArticle", selectedArticle, asOfDate],
    queryFn: () => fetchConstitutionArticle(selectedArticle ?? "", asOfDate || undefined),
    enabled: Boolean(selectedArticle),
    retry: false,
  });

  function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setActiveQuery(searchInput);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 font-serif text-3xl font-semibold text-navy-900">
            <BookMarked className="h-7 w-7 text-gold-500" aria-hidden="true" />
            Constitution of India Explorer
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Article-level verbatim text with historical version resolution and amendment timeline.
          </p>
        </div>
        {constitutionQuery.data?.act.official_source_url && (
          <a
            href={constitutionQuery.data.act.official_source_url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-lg border border-navy-800 bg-white px-3 py-2 text-xs font-medium text-navy-900 hover:bg-slate-50"
          >
            Official Source <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
          </a>
        )}
      </div>

      <form
        onSubmit={handleSearch}
        className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-4"
      >
        <div className="min-w-[220px] flex-1">
          <label htmlFor="const-search" className="block text-xs font-medium text-slate-700">
            Search Article Number, Heading, or Text
          </label>
          <input
            id="const-search"
            type="search"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder="e.g. 21 or personal liberty"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label htmlFor="const-date" className="flex items-center gap-1 text-xs font-medium text-slate-700">
            <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
            Law As On Date (Optional)
          </label>
          <input
            id="const-date"
            type="date"
            value={asOfDate}
            onChange={(e) => setAsOfDate(e.target.value)}
            className="mt-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <button
          type="submit"
          className="inline-flex items-center gap-2 rounded-lg bg-navy-900 px-4 py-2 text-sm font-semibold text-white hover:bg-navy-800"
        >
          <Search className="h-4 w-4" aria-hidden="true" />
          Lookup
        </button>
      </form>

      {constitutionQuery.isLoading && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
          Loading published Constitution records...
        </div>
      )}

      {constitutionQuery.isError && (
        <div
          role={
            constitutionQuery.error instanceof ApiClientError &&
            constitutionQuery.error.statusCode === 404
              ? "status"
              : "alert"
          }
          className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-600"
        >
          {constitutionQuery.error instanceof ApiClientError &&
          constitutionQuery.error.statusCode === 404
            ? "No published Constitution text is populated in the database yet. Administrators can ingest and parse official Legislative Department / India Code text."
            : "Failed to load Constitution records."}
        </div>
      )}

      {constitutionQuery.data && (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-2 lg:col-span-1">
            <h2 className="font-serif text-base font-semibold text-navy-900">
              Provisions ({constitutionQuery.data.provisions.length})
            </h2>
            <div className="max-h-[540px] space-y-2 overflow-y-auto pr-1">
              {constitutionQuery.data.provisions.map((prov) => (
                <button
                  key={prov.id}
                  type="button"
                  onClick={() => {
                    if (prov.kind === "article") {
                      setSelectedArticle(prov.number);
                    }
                  }}
                  className={`w-full rounded-xl border p-3 text-left transition ${
                    selectedArticle === prov.number && prov.kind === "article"
                      ? "border-gold-500 bg-gold-100/40"
                      : "border-slate-200 bg-white hover:border-navy-700"
                  }`}
                >
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold uppercase text-navy-900">
                      {prov.kind} {prov.number}
                    </span>
                    <span className="font-mono text-[11px] text-slate-500">
                      {prov.historical_status}
                    </span>
                  </div>
                  <p className="mt-1 text-sm font-medium text-slate-800">{prov.heading}</p>
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-4 lg:col-span-2">
            {articleDetailQuery.data ? (
              <article className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="font-serif text-2xl font-semibold text-navy-900">
                    Article {articleDetailQuery.data.article.number} —{" "}
                    {articleDetailQuery.data.article.heading}
                  </h2>
                  <span className="rounded-full bg-navy-900 px-3 py-0.5 font-mono text-xs text-gold-400">
                    {articleDetailQuery.data.article.historical_status}
                  </span>
                </div>

                {articleDetailQuery.data.article.date_warning && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950">
                    {articleDetailQuery.data.article.date_warning}
                  </div>
                )}

                {articleDetailQuery.data.article.resolved_version ? (
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
                    <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                      Verbatim Text (Version{" "}
                      {articleDetailQuery.data.article.resolved_version.version_number})
                    </p>
                    <p className="mt-2 whitespace-pre-wrap font-serif text-base leading-relaxed text-slate-900">
                      {articleDetailQuery.data.article.resolved_version.text}
                    </p>
                    <p className="mt-3 text-xs text-slate-500">
                      Effective From:{" "}
                      {articleDetailQuery.data.article.resolved_version.effective_from ?? "Unspecified"}{" "}
                      · Effective To:{" "}
                      {articleDetailQuery.data.article.resolved_version.effective_to ?? "In force"}
                    </p>
                  </div>
                ) : (
                  <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900">
                    No verified version recorded for the requested date.
                  </div>
                )}

                <div>
                  <h3 className="font-serif text-sm font-semibold text-navy-900">
                    Recorded Versions ({articleDetailQuery.data.all_versions.length})
                  </h3>
                  <ul className="mt-2 space-y-2 text-xs">
                    {articleDetailQuery.data.all_versions.map((v) => (
                      <li key={v.id} className="rounded border border-slate-100 bg-slate-50 p-2.5">
                        <strong>v{v.version_number}</strong> · {v.effective_from ?? "?"} &rarr;{" "}
                        {v.effective_to ?? "Current"}
                        {v.change_note && <span className="ml-2 text-slate-600">({v.change_note})</span>}
                      </li>
                    ))}
                  </ul>
                </div>
              </article>
            ) : (
              <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
                Select an Article on the left to inspect its verbatim text and historical versions.
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
