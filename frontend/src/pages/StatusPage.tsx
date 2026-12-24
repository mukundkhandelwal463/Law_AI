import { useQuery } from "@tanstack/react-query";
import { Activity, RefreshCw } from "lucide-react";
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
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1 text-[11px] font-medium text-gold-300">
            <Activity className="h-3.5 w-3.5" aria-hidden="true" />
            Service &amp; Library Health
          </span>
          <h1 className="mt-2 font-serif text-2xl font-semibold text-[var(--text-primary)] sm:text-3xl">
            System Readiness
          </h1>
          <p className="mt-1 text-xs text-[var(--text-secondary)]">
            Live status for advocates, teams, and firm IT verifying database, search, storage, and local AI availability.
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            void readinessQuery.refetch();
            void statusQuery.refetch();
          }}
          className="inline-flex items-center gap-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-2 text-xs font-medium text-[var(--text-primary)] transition hover:bg-[var(--bg-surface-hover)]"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Re-check Services
        </button>
      </div>

      {readinessQuery.isLoading && (
        <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 text-xs text-[var(--text-secondary)]">
          Checking connected services…
        </div>
      )}

      {readinessQuery.isError && (
        <div
          role="alert"
          className="rounded-2xl border border-rose-500/40 bg-rose-950/30 p-6 text-xs text-rose-200"
        >
          Unable to reach system health endpoint. Ensure the BharatLaw AI local server is running.
        </div>
      )}

      {readinessQuery.data && (
        <section aria-labelledby="dependency-checks" className="space-y-3">
          <div className="flex items-center gap-3">
            <h2 id="dependency-checks" className="text-sm font-semibold text-[var(--text-primary)]">
              Connected Services
            </h2>
            <span
              className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold uppercase ${
                readinessQuery.data.status === "ready"
                  ? "bg-emerald-950/70 text-emerald-300 ring-1 ring-emerald-500/30"
                  : "bg-amber-950/70 text-amber-200 ring-1 ring-amber-500/30"
              }`}
            >
              {readinessQuery.data.status}
            </span>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {Object.entries(readinessQuery.data.checks).map(([name, item]) => (
              <div
                key={name}
                className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold capitalize text-[var(--text-primary)]">
                    {name}
                  </span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                      item.status === "ok"
                        ? "bg-emerald-950/70 text-emerald-300"
                        : "bg-rose-950/70 text-rose-300"
                    }`}
                  >
                    {item.status}
                  </span>
                </div>
                <p className="mt-2 text-[11px] text-[var(--text-muted)]">Mode: {item.backend}</p>
                {item.detail && (
                  <p className="mt-1 text-xs text-[var(--text-secondary)]">{item.detail}</p>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {statusQuery.data && (
        <section aria-labelledby="corpus-counts" className="space-y-3">
          <h2 id="corpus-counts" className="text-sm font-semibold text-[var(--text-primary)]">
            Structured Legal Catalogue Counts
          </h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { label: "Constitution Articles", val: statusQuery.data.corpus_counts.constitution_articles },
              { label: "Legislation Acts", val: statusQuery.data.corpus_counts.legislation_acts },
              { label: "Published Judgments", val: statusQuery.data.corpus_counts.judgments },
              { label: "Licensed Books", val: statusQuery.data.corpus_counts.books },
            ].map((item) => (
              <div
                key={item.label}
                className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4"
              >
                <p className="text-[11px] uppercase tracking-wide text-[var(--text-muted)]">
                  {item.label}
                </p>
                <p className="mt-1 text-2xl font-semibold text-[var(--text-primary)]">
                  {item.val}
                </p>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
