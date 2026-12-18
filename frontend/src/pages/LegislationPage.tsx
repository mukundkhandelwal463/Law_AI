import { FormEvent, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Calendar, GitCompare, Scale, Search } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import {
  ActKind,
  checkCriminalCodeRegime,
  compareProvisionAcrossDates,
  fetchLegislation,
  fetchLegislationDetail,
  JurisdictionLevel,
} from "../lib/api";

export function LegislationPage() {
  const { actId } = useParams();

  if (actId) {
    return <LegislationDetailView actId={actId} />;
  }
  return <LegislationCatalogView />;
}

function LegislationCatalogView() {
  const [searchInput, setSearchInput] = useState("");
  const [activeQuery, setActiveQuery] = useState("");
  const [kind, setKind] = useState<ActKind | "">("");
  const [jurisdiction, setJurisdiction] = useState<JurisdictionLevel | "">("");
  const [eventDate, setEventDate] = useState("");

  const listQuery = useQuery({
    queryKey: ["legislationList", activeQuery, kind, jurisdiction],
    queryFn: () => fetchLegislation({ q: activeQuery, kind, jurisdiction, page: 1 }),
  });

  const regimeQuery = useQuery({
    queryKey: ["criminalCodeCheck", eventDate],
    queryFn: () => checkCriminalCodeRegime(eventDate || undefined),
  });

  function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setActiveQuery(searchInput);
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="flex items-center gap-2 font-serif text-3xl font-semibold text-navy-900">
          <Scale className="h-7 w-7 text-gold-500" aria-hidden="true" />
          Central &amp; State Legislation
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Browse verified Acts with separate enactment, assent, publication, commencement, and
          repeal dates.
        </p>
      </div>

      <section
        aria-labelledby="criminal-transition-heading"
        className="rounded-xl border border-gold-500/40 bg-gold-100/40 p-5"
      >
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 id="criminal-transition-heading" className="font-serif text-lg font-semibold text-navy-900">
              1 July 2024 Criminal Code Regime Checker (IPC/CrPC/IEA vs. BNS/BNSS/BSA)
            </h2>
            <p className="mt-1 text-xs text-slate-700">
              Select the incident/offence date to determine whether legacy or 2023 criminal codes
              apply.
            </p>
          </div>
          <div>
            <label htmlFor="regime-date" className="block text-xs font-medium text-navy-900">
              Incident / Event Date
            </label>
            <input
              id="regime-date"
              type="date"
              value={eventDate}
              onChange={(e) => setEventDate(e.target.value)}
              className="mt-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
            />
          </div>
        </div>
        {regimeQuery.data && (
          <div className="mt-4 rounded-lg border border-amber-200 bg-white p-4 text-xs text-slate-800">
            <p className="font-semibold text-navy-900">
              Regime:{" "}
              <span className="font-mono uppercase text-navy-800">{regimeQuery.data.regime}</span>
            </p>
            <p className="mt-1">{regimeQuery.data.guidance}</p>
            {regimeQuery.data.applicable_codes.length > 0 && (
              <p className="mt-2">
                <strong>Applicable Codes:</strong> {regimeQuery.data.applicable_codes.join(" · ")}
              </p>
            )}
          </div>
        )}
      </section>

      <form
        onSubmit={handleSearch}
        className="flex flex-wrap gap-3 rounded-xl border border-slate-200 bg-white p-4"
      >
        <input
          type="search"
          aria-label="Search Acts"
          value={searchInput}
          onChange={(e) => setSearchInput(e.target.value)}
          placeholder="Search Act title (e.g. Bharatiya Nyaya Sanhita, Contract Act)..."
          className="min-w-[220px] flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
        <select
          aria-label="Filter Act kind"
          value={kind}
          onChange={(e) => setKind(e.target.value as ActKind | "")}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">All Kinds</option>
          <option value="central_act">Central Act</option>
          <option value="state_act">State Act</option>
          <option value="rules">Rules</option>
          <option value="ordinance">Ordinance</option>
          <option value="constitution">Constitution</option>
        </select>
        <select
          aria-label="Filter jurisdiction"
          value={jurisdiction}
          onChange={(e) => setJurisdiction(e.target.value as JurisdictionLevel | "")}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">All Jurisdictions</option>
          <option value="central">Central</option>
          <option value="state">State / UT</option>
        </select>
        <button
          type="submit"
          className="inline-flex items-center gap-2 rounded-lg bg-navy-900 px-4 py-2 text-sm font-semibold text-white hover:bg-navy-800"
        >
          <Search className="h-4 w-4" aria-hidden="true" />
          Filter
        </button>
      </form>

      {listQuery.isLoading && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
          Loading published legislation...
        </div>
      )}

      {listQuery.data && (
        <div className="space-y-3">
          {listQuery.data.items.length === 0 ? (
            <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
              No published legislation matches your filters yet.
            </div>
          ) : (
            listQuery.data.items.map((act) => (
              <article
                key={act.id}
                className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
              >
                <div>
                  <h2 className="font-serif text-lg font-semibold text-navy-900">
                    {act.short_title} ({act.year})
                  </h2>
                  <p className="mt-1 text-xs text-slate-600">
                    {act.kind} · {act.jurisdiction}
                    {act.state ? ` (${act.state})` : ""} · Commencement:{" "}
                    {act.commencement_date ?? "Not recorded"}
                    {act.repeal_date ? ` · Repealed: ${act.repeal_date}` : ""}
                  </p>
                </div>
                <Link
                  to={`/legislation/${act.id}`}
                  className="rounded-lg border border-navy-800 px-4 py-2 text-xs font-semibold text-navy-900 hover:bg-slate-50"
                >
                  Open Sections &amp; Versions
                </Link>
              </article>
            ))
          )}
        </div>
      )}
    </div>
  );
}

function LegislationDetailView({ actId }: { actId: string }) {
  const [asOfDate, setAsOfDate] = useState("");
  const [sectionFilter, setSectionFilter] = useState("");
  const [compareProvId, setCompareProvId] = useState("");
  const [fromDate, setFromDate] = useState("2000-01-01");
  const [toDate, setToDate] = useState("2025-01-01");

  const detailQuery = useQuery({
    queryKey: ["legislationDetail", actId, asOfDate, sectionFilter],
    queryFn: () =>
      fetchLegislationDetail({
        actId,
        as_of: asOfDate || undefined,
        q: sectionFilter || undefined,
      }),
  });

  const compareQuery = useQuery({
    queryKey: ["provisionCompare", actId, compareProvId, fromDate, toDate],
    queryFn: () =>
      compareProvisionAcrossDates({
        actId,
        provisionId: compareProvId,
        fromDate,
        toDate,
      }),
    enabled: Boolean(compareProvId && fromDate && toDate),
  });

  const data = detailQuery.data;

  return (
    <div className="space-y-6">
      <Link to="/legislation" className="text-xs font-medium text-navy-800 hover:underline">
        &larr; Back to Legislation Catalog
      </Link>

      {detailQuery.isLoading && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
          Loading Act sections and version history...
        </div>
      )}

      {data && (
        <>
          <div className="rounded-2xl border border-navy-800 bg-navy-900 p-6 text-white">
            <h1 className="font-serif text-2xl font-semibold">
              {data.act.short_title} ({data.act.year})
            </h1>
            <div className="mt-3 grid gap-2 text-xs text-slate-300 sm:grid-cols-3">
              <p>Enactment: {data.act.enactment_date ?? "N/A"}</p>
              <p>Assent: {data.act.assent_date ?? "N/A"}</p>
              <p>Publication: {data.act.publication_date ?? "N/A"}</p>
              <p>Commencement: {data.act.commencement_date ?? "N/A"}</p>
              <p>Repeal: {data.act.repeal_date ?? "In force"}</p>
              <p>Status: {data.act.status}</p>
            </div>
          </div>

          <div className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-4">
            <div className="min-w-[200px] flex-1">
              <label htmlFor="act-sec-search" className="block text-xs font-medium text-slate-700">
                Filter Section / Heading / Text
              </label>
              <input
                id="act-sec-search"
                type="search"
                value={sectionFilter}
                onChange={(e) => setSectionFilter(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="act-as-of" className="flex items-center gap-1 text-xs font-medium text-slate-700">
                <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
                Law As On Date
              </label>
              <input
                id="act-as-of"
                type="date"
                value={asOfDate}
                onChange={(e) => setAsOfDate(e.target.value)}
                className="mt-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div className="space-y-3">
            {data.provisions.map((prov) => (
              <article key={prov.id} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="font-serif text-base font-semibold text-navy-900">
                    {prov.kind.toUpperCase()} {prov.number} — {prov.heading}
                  </h2>
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs text-slate-700">
                      {prov.historical_status}
                    </span>
                    <button
                      type="button"
                      onClick={() => setCompareProvId(prov.id)}
                      className="inline-flex items-center gap-1 rounded border border-navy-800 px-2.5 py-1 text-xs font-medium text-navy-900 hover:bg-slate-50"
                    >
                      <GitCompare className="h-3.5 w-3.5" aria-hidden="true" />
                      Compare Versions
                    </button>
                  </div>
                </div>
                {prov.date_warning && (
                  <p className="mt-2 text-xs text-amber-800">{prov.date_warning}</p>
                )}
                {prov.resolved_version && (
                  <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-slate-800">
                    {prov.resolved_version.text}
                  </p>
                )}
              </article>
            ))}
          </div>

          {compareProvId && (
            <section className="space-y-4 rounded-xl border border-gold-500/50 bg-white p-6 shadow-sm">
              <h2 className="font-serif text-lg font-semibold text-navy-900">
                Historical Version Comparison
              </h2>
              <div className="flex flex-wrap gap-4 text-xs">
                <label>
                  From Date:
                  <input
                    type="date"
                    value={fromDate}
                    onChange={(e) => setFromDate(e.target.value)}
                    className="ml-2 rounded border border-slate-300 px-2 py-1"
                  />
                </label>
                <label>
                  To Date:
                  <input
                    type="date"
                    value={toDate}
                    onChange={(e) => setToDate(e.target.value)}
                    className="ml-2 rounded border border-slate-300 px-2 py-1"
                  />
                </label>
              </div>
              {compareQuery.data && (
                <div className="grid gap-4 md:grid-cols-2">
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs">
                    <p className="font-semibold text-navy-900">As of {compareQuery.data.from_date}</p>
                    <p className="mt-2 whitespace-pre-wrap text-sm text-slate-800">
                      {compareQuery.data.from_resolution.resolved_version?.text ??
                        compareQuery.data.from_resolution.date_warning ??
                        "No recorded version"}
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs">
                    <p className="font-semibold text-navy-900">As of {compareQuery.data.to_date}</p>
                    <p className="mt-2 whitespace-pre-wrap text-sm text-slate-800">
                      {compareQuery.data.to_resolution.resolved_version?.text ??
                        compareQuery.data.to_resolution.date_warning ??
                        "No recorded version"}
                    </p>
                  </div>
                </div>
              )}
            </section>
          )}
        </>
      )}
    </div>
  );
}
