import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { BookOpen, Database, FileCheck2, Lock, Server, Shield, UserPlus } from "lucide-react";
import { Link } from "react-router-dom";
import { fetchHealth, fetchSystemStatus } from "../lib/api";
import { useAuth } from "../lib/useAuth";

const pillars = [
  {
    icon: Database,
    title: "Primary Legal Authority First",
    body: "Constitution, Central & State Acts, rules, Gazette notifications, and verified court judgments are prioritized separately from textbooks and commentaries.",
  },
  {
    icon: BookOpen,
    title: "Licence-Gated Legal Books",
    body: "Textbooks and academic commentaries are stored in a separate library requiring documented permission before ingestion and are always labeled as secondary authority.",
  },
  {
    icon: Lock,
    title: "Private Case Isolation",
    body: "Uploaded user case documents remain strictly isolated per owner_id and never enter the shared knowledge base or external commercial LLM APIs.",
  },
];

export function HomePage() {
  const { user } = useAuth();
  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
  });

  const statusQuery = useQuery({
    queryKey: ["systemStatus"],
    queryFn: fetchSystemStatus,
  });

  return (
    <div className="space-y-12">
      <motion.section
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.25 }}
        className="rounded-2xl border border-navy-800 bg-navy-900 p-8 text-white shadow-sm sm:p-10"
      >
        <div className="flex flex-wrap items-center justify-between gap-4">
          <span className="inline-flex items-center gap-2 rounded-full border border-gold-500/40 bg-navy-800 px-3 py-1 text-xs font-medium text-gold-400">
            <Server className="h-3.5 w-3.5" aria-hidden="true" />
            Online Edition v1.0 · Phases 0–12 Active (Offline-Ready Packages)
          </span>

          <div aria-live="polite" className="text-xs">
            {healthQuery.isLoading && (
              <span className="rounded-full bg-navy-800 px-3 py-1 text-slate-300">
                Checking API liveness...
              </span>
            )}
            {healthQuery.isError && (
              <span className="rounded-full bg-red-950 px-3 py-1 text-red-200 ring-1 ring-red-400/40">
                API Unreachable
              </span>
            )}
            {healthQuery.data && (
              <span className="rounded-full bg-emerald-950 px-3 py-1 text-emerald-200 ring-1 ring-emerald-400/40">
                API Online · v{healthQuery.data.version} ({healthQuery.data.environment})
              </span>
            )}
          </div>
        </div>

        <h1 className="mt-6 max-w-3xl font-serif text-3xl font-semibold leading-tight sm:text-4xl">
          Source-Grounded Indian Legal Research &amp; Case Intelligence
        </h1>
        <p className="mt-4 max-w-2xl text-base leading-relaxed text-slate-200">
          Built online-first with self-hosted open-weight AI and clean adapter boundaries so the
          same legal schemas, retrieval rules, and case-analysis engines can run offline on Windows
          later.
        </p>

        <div className="mt-8 flex flex-wrap gap-3">
          {user ? (
            <Link
              to="/dashboard"
              className="inline-flex items-center gap-2 rounded-lg bg-gold-500 px-5 py-2.5 text-sm font-semibold text-navy-950 transition hover:bg-gold-400"
            >
              <FileCheck2 className="h-4 w-4" aria-hidden="true" />
              Open Workspace
            </Link>
          ) : (
            <Link
              to="/signup"
              className="inline-flex items-center gap-2 rounded-lg bg-gold-500 px-5 py-2.5 text-sm font-semibold text-navy-950 transition hover:bg-gold-400"
            >
              <UserPlus className="h-4 w-4" aria-hidden="true" />
              Create Research Account
            </Link>
          )}
          <Link
            to="/status"
            className="inline-flex items-center gap-2 rounded-lg border border-slate-500 px-5 py-2.5 text-sm font-medium text-white transition hover:border-gold-400 hover:text-gold-400"
          >
            <FileCheck2 className="h-4 w-4" aria-hidden="true" />
            Live Infrastructure Readiness
          </Link>
          <Link
            to="/privacy"
            className="inline-flex items-center gap-2 rounded-lg border border-slate-500 px-5 py-2.5 text-sm font-medium text-white transition hover:border-gold-400 hover:text-gold-400"
          >
            <Shield className="h-4 w-4" aria-hidden="true" />
            Online Processing &amp; Privacy
          </Link>
        </div>
      </motion.section>

      <section aria-labelledby="architecture-pillars" className="space-y-4">
        <h2 id="architecture-pillars" className="font-serif text-2xl font-semibold text-navy-900">
          Non-Negotiable Architecture Principles
        </h2>
        <div className="grid gap-6 md:grid-cols-3">
          {pillars.map((pillar) => {
            const Icon = pillar.icon;
            return (
              <article
                key={pillar.title}
                className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
              >
                <Icon className="h-6 w-6 text-gold-500" aria-hidden="true" />
                <h3 className="mt-4 font-serif text-lg font-semibold text-navy-900">
                  {pillar.title}
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">{pillar.body}</p>
              </article>
            );
          })}
        </div>
      </section>

      <section aria-labelledby="roadmap-status" className="space-y-4">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="roadmap-status" className="font-serif text-2xl font-semibold text-navy-900">
            Live Module Status
          </h2>
          <p className="text-xs text-slate-500">
            Unimplemented modules are listed transparently by build phase—no placeholder buttons.
          </p>
        </div>

        {statusQuery.isLoading && (
          <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
            Loading module status from backend...
          </div>
        )}

        {statusQuery.isError && (
          <div
            role="alert"
            className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-900"
          >
            Could not load system status from <code>/api/v1/system/status</code>. Ensure the
            FastAPI backend is running.
          </div>
        )}

        {statusQuery.data && (
          <div className="grid gap-4 sm:grid-cols-2">
            {statusQuery.data.modules.map((mod) => (
              <div
                key={mod.key}
                className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                      Phase {mod.phase}
                    </span>
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                        mod.status === "active"
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-slate-100 text-slate-700"
                      }`}
                    >
                      {mod.status === "active" ? "Active" : "Scheduled"}
                    </span>
                  </div>
                  <h3 className="mt-2 font-serif text-base font-semibold text-navy-900">
                    {mod.name}
                  </h3>
                  <p className="mt-1 text-sm text-slate-600">{mod.summary}</p>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
