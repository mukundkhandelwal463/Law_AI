import { useQuery } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { fetchReadiness, fetchSystemStatus } from "../lib/api";

export function StatusPage() {
  const readinessQuery = useQuery({
    queryKey: ["readiness"],
    queryFn: fetchReadiness,
    retry: false,
  });

  const statusQuery = useQuery({
    queryKey: ["systemStatus"],
    queryFn: fetchSystemStatus,
    retry: false,
  });

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-serif text-3xl font-semibold text-navy-900">
            Infrastructure &amp; Corpus Readiness
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Live probes against PostgreSQL, Redis, Qdrant, and Object Storage adapters.
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            void readinessQuery.refetch();
            void statusQuery.refetch();
          }}
          className="inline-flex items-center gap-2 rounded-lg border border-navy-800 bg-white px-4 py-2 text-sm font-medium text-navy-900 transition hover:bg-slate-100"
        >
          <RefreshCw className="h-4 w-4" aria-hidden="true" />
          Re-check Services
        </button>
      </div>

      {readinessQuery.isLoading && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
          Probing backend dependencies...
        </div>
      )}

      {readinessQuery.isError && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-900"
        >
          Failed to reach readiness endpoint (<code>/api/v1/ready</code>). Start the FastAPI server
          or Docker Compose stack.
        </div>
      )}

      {readinessQuery.data && (
        <section aria-labelledby="dependency-checks" className="space-y-4">
          <div className="flex items-center gap-3">
            <h2 id="dependency-checks" className="font-serif text-xl font-semibold text-navy-900">
              Dependency Probes
            </h2>
            <span
              className={`rounded-full px-3 py-0.5 text-xs font-semibold uppercase ${
                readinessQuery.data.status === "ready"
                  ? "bg-emerald-100 text-emerald-800"
                  : "bg-amber-100 text-amber-900"
              }`}
            >
              {readinessQuery.data.status}
            </span>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {Object.entries(readinessQuery.data.checks).map(([name, item]) => (
              <div
                key={name}
                className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold capitalize text-navy-900">{name}</span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                      item.status === "ok"
                        ? "bg-emerald-100 text-emerald-800"
                        : "bg-red-100 text-red-800"
                    }`}
                  >
                    {item.status}
                  </span>
                </div>
                <p className="mt-2 text-xs text-slate-500">Adapter: {item.backend}</p>
                {item.detail && <p className="mt-1 text-xs text-slate-700">{item.detail}</p>}
              </div>
            ))}
          </div>
        </section>
      )}

      {statusQuery.data && (
        <section aria-labelledby="corpus-counts" className="space-y-4">
          <h2 id="corpus-counts" className="font-serif text-xl font-semibold text-navy-900">
            Published Corpus Counts (Database-Backed)
          </h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <p className="text-xs uppercase tracking-wide text-slate-500">Constitution Articles</p>
              <p className="mt-1 font-serif text-2xl font-semibold text-navy-900">
                {statusQuery.data.corpus_counts.constitution_articles}
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <p className="text-xs uppercase tracking-wide text-slate-500">Legislation Acts</p>
              <p className="mt-1 font-serif text-2xl font-semibold text-navy-900">
                {statusQuery.data.corpus_counts.legislation_acts}
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <p className="text-xs uppercase tracking-wide text-slate-500">Published Judgments</p>
              <p className="mt-1 font-serif text-2xl font-semibold text-navy-900">
                {statusQuery.data.corpus_counts.judgments}
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <p className="text-xs uppercase tracking-wide text-slate-500">Licensed Books</p>
              <p className="mt-1 font-serif text-2xl font-semibold text-navy-900">
                {statusQuery.data.corpus_counts.books}
              </p>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
