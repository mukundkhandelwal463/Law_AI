import { FormEvent, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Gavel, Search } from "lucide-react";
import { Link } from "react-router-dom";
import { CourtLevel, JudgmentRecordType, searchJudgments } from "../lib/api";

export function JudgmentSearchPage() {
  const [queryText, setQueryText] = useState("");
  const [courtLevel, setCourtLevel] = useState<CourtLevel | "">("");
  const [citation, setCitation] = useState("");
  const [judge, setJudge] = useState("");
  const [article, setArticle] = useState("");
  const [section, setSection] = useState("");
  const [disposal, setDisposal] = useState("");
  const [recordType, setRecordType] = useState<JudgmentRecordType | "">("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [searchTrigger, setSearchTrigger] = useState(0);

  const searchQuery = useQuery({
    queryKey: [
      "judgmentSearch",
      searchTrigger,
      courtLevel,
      recordType,
    ],
    queryFn: () =>
      searchJudgments({
        q: queryText,
        court_level: courtLevel,
        citation,
        judge,
        article,
        section,
        disposal,
        record_type: recordType,
        date_from: dateFrom,
        date_to: dateTo,
        page: 1,
        page_size: 20,
      }),
  });

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSearchTrigger((n) => n + 1);
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 font-serif text-3xl font-semibold text-navy-900">
          <Gavel className="h-7 w-7 text-gold-500" aria-hidden="true" />
          Judgment &amp; Precedent Search
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Search verified Supreme Court, High Court, and tribunal records with exact phrase{" "}
          (<code>"quoted phrase"</code>), Boolean (<code>AND</code> / <code>OR</code>), citation,
          statute, and judge filters.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="grid gap-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:grid-cols-2 lg:grid-cols-4"
      >
        <div className="sm:col-span-2 lg:col-span-4">
          <label htmlFor="j-q" className="block text-xs font-medium text-slate-700">
            Keywords, Exact Phrase, or Boolean Query
          </label>
          <input
            id="j-q"
            type="search"
            value={queryText}
            onChange={(e) => setQueryText(e.target.value)}
            placeholder='e.g. "reasonable nexus" AND proportionality'
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label htmlFor="j-level" className="block text-xs font-medium text-slate-700">
            Court Level
          </label>
          <select
            id="j-level"
            value={courtLevel}
            onChange={(e) => setCourtLevel(e.target.value as CourtLevel | "")}
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            <option value="">All Courts</option>
            <option value="supreme_court">Supreme Court of India</option>
            <option value="high_court">High Courts</option>
            <option value="district_court">District Courts</option>
            <option value="tribunal">Tribunals</option>
          </select>
        </div>

        <div>
          <label htmlFor="j-cit" className="block text-xs font-medium text-slate-700">
            Citation (INSC / SCC / AIR)
          </label>
          <input
            id="j-cit"
            type="text"
            value={citation}
            onChange={(e) => setCitation(e.target.value)}
            placeholder="2024 INSC ..."
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label htmlFor="j-judge" className="block text-xs font-medium text-slate-700">
            Judge Name
          </label>
          <input
            id="j-judge"
            type="text"
            value={judge}
            onChange={(e) => setJudge(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label htmlFor="j-disposal" className="block text-xs font-medium text-slate-700">
            Disposal / Outcome
          </label>
          <input
            id="j-disposal"
            type="text"
            value={disposal}
            onChange={(e) => setDisposal(e.target.value)}
            placeholder="Allowed / Dismissed"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label htmlFor="j-art" className="block text-xs font-medium text-slate-700">
            Constitutional Article
          </label>
          <input
            id="j-art"
            type="text"
            value={article}
            onChange={(e) => setArticle(e.target.value)}
            placeholder="21"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label htmlFor="j-sec" className="block text-xs font-medium text-slate-700">
            Act Section
          </label>
          <input
            id="j-sec"
            type="text"
            value={section}
            onChange={(e) => setSection(e.target.value)}
            placeholder="318"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label htmlFor="j-from" className="block text-xs font-medium text-slate-700">
            Decision From
          </label>
          <input
            id="j-from"
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label htmlFor="j-to" className="block text-xs font-medium text-slate-700">
            Decision To
          </label>
          <input
            id="j-to"
            type="date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div className="flex items-end justify-between gap-3 sm:col-span-2 lg:col-span-4">
          <select
            aria-label="Filter record type"
            value={recordType}
            onChange={(e) => setRecordType(e.target.value as JudgmentRecordType | "")}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            <option value="">All Record Types</option>
            <option value="final_judgment">Final Judgments</option>
            <option value="interim_order">Interim Orders</option>
            <option value="daily_order">Daily Orders</option>
          </select>

          <button
            type="submit"
            className="inline-flex items-center gap-2 rounded-lg bg-navy-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-navy-800"
          >
            <Search className="h-4 w-4" aria-hidden="true" />
            Search Judgments
          </button>
        </div>
      </form>

      {searchQuery.isLoading && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
          Searching published judicial records...
        </div>
      )}

      {searchQuery.isError && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-900">
          Failed to search judgments.
        </div>
      )}

      {searchQuery.data && (
        <div className="space-y-3">
          <p className="text-xs text-slate-600">
            Showing {searchQuery.data.items.length} of {searchQuery.data.total} verified records.
          </p>
          {searchQuery.data.items.length === 0 ? (
            <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
              No published judgments match your filters yet.
            </div>
          ) : (
            searchQuery.data.items.map((item) => (
              <article key={item.id} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <Link
                      to={`/judgments/${item.id}`}
                      className="font-serif text-lg font-semibold text-navy-900 hover:underline"
                    >
                      {item.case_title}
                    </Link>
                    <p className="mt-1 text-xs text-slate-600">
                      {item.court.name} · {item.case_number}
                      {item.neutral_citation ? ` · ${item.neutral_citation}` : ""}
                      {item.decision_date ? ` · Decided ${item.decision_date}` : ""}
                    </p>
                  </div>
                  {item.disposal && (
                    <span className="rounded-full bg-navy-900 px-3 py-0.5 text-xs font-medium text-gold-400">
                      {item.disposal}
                    </span>
                  )}
                </div>

                {item.snippet && (
                  <p className="mt-3 rounded-lg bg-slate-50 p-3 text-xs leading-relaxed text-slate-800">
                    {item.matching_para !== null && (
                      <strong className="mr-1.5 text-navy-900">[Para {item.matching_para}]</strong>
                    )}
                    {item.snippet}
                  </p>
                )}

                <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
                  <span>{item.attribution ?? item.court.binding_scope}</span>
                  <Link
                    to={`/judgments/${item.id}`}
                    className="font-semibold text-navy-900 hover:underline"
                  >
                    Open Full Judgment &amp; PDF &rarr;
                  </Link>
                </div>
              </article>
            ))
          )}
        </div>
      )}
    </div>
  );
}
