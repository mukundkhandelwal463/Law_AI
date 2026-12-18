import { FormEvent, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldAlert } from "lucide-react";
import { Link, Navigate } from "react-router-dom";
import {
  adminCreateCourt,
  adminImportJudgmentsBatch,
  ApiClientError,
  CourtLevel,
  fetchCourts,
} from "../lib/api";
import { useAuth } from "../lib/useAuth";

export function AdminJudgmentsPage() {
  const { user, isLoading, isAdminPanelUser } = useAuth();
  const queryClient = useQueryClient();

  const [courtName, setCourtName] = useState("");
  const [shortCode, setShortCode] = useState("");
  const [level, setLevel] = useState<CourtLevel>("supreme_court");
  const [bindingScope, setBindingScope] = useState("Binding under Article 141");

  const [feedType, setFeedType] = useState<"local_dir" | "aws_sc">("local_dir");
  const [localDir, setLocalDir] = useState("");
  const [yearFilter, setYearFilter] = useState("2024");
  const [limit, setLimit] = useState(25);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const courtsQuery = useQuery({
    queryKey: ["courtsList"],
    queryFn: fetchCourts,
    enabled: Boolean(isAdminPanelUser),
  });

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
        <p className="mt-2 text-sm">Only authorized administrators can run judgment imports.</p>
      </div>
    );
  }

  async function handleCreateCourt(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setFeedback(null);
    try {
      const court = await adminCreateCourt({
        name: courtName,
        short_code: shortCode,
        level,
        binding_scope: bindingScope,
      });
      setCourtName("");
      setShortCode("");
      setFeedback(`Registered court "${court.name}".`);
      await queryClient.invalidateQueries({ queryKey: ["courtsList"] });
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create court.");
    }
  }

  async function handleImport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setFeedback(null);
    try {
      const res = await adminImportJudgmentsBatch({
        feed_type: feedType,
        local_directory: feedType === "local_dir" ? localDir : undefined,
        year_filter: yearFilter.trim() ? Number(yearFilter) : undefined,
        limit,
        resume: true,
        publish_verified: true,
      });
      setFeedback(
        `Import finished: processed=${res.processed_count}, skipped=${res.skipped_count}, failed=${res.failed_count}.`
      );
      await queryClient.invalidateQueries({ queryKey: ["courtsList"] });
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Batch import failed.");
    }
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-navy-800 bg-navy-900 p-6 text-white">
        <div>
          <p className="text-xs uppercase tracking-wider text-gold-400">Phase 4 · Judgments</p>
          <h1 className="mt-1 font-serif text-2xl font-semibold">
            Courts Registry &amp; Resumable SC Importer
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

      <div className="grid gap-8 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="font-serif text-lg font-semibold text-navy-900">
            Resumable Supreme Court Dataset Importer
          </h2>
          <p className="mt-1 text-xs text-slate-600">
            Idempotent SHA-256 + checkpoint import preserving CC BY 4.0 attribution.
          </p>
          <form onSubmit={handleImport} className="mt-4 space-y-3">
            <select
              aria-label="Feed source"
              value={feedType}
              onChange={(e) => setFeedType(e.target.value as "local_dir" | "aws_sc")}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="local_dir">Local Verified Archive Directory</option>
              <option value="aws_sc">AWS Open Data Indian SC Registry (S3)</option>
            </select>

            {feedType === "local_dir" && (
              <input
                type="text"
                required
                placeholder="Absolute directory path containing *.json + *.pdf"
                value={localDir}
                onChange={(e) => setLocalDir(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            )}

            <div className="grid gap-3 sm:grid-cols-2">
              <input
                type="number"
                placeholder="Year (e.g. 2024)"
                value={yearFilter}
                onChange={(e) => setYearFilter(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                type="number"
                min={1}
                max={500}
                value={limit}
                onChange={(e) => setLimit(Number(e.target.value))}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>

            <button
              type="submit"
              className="w-full rounded-lg bg-navy-900 px-4 py-2 text-xs font-semibold text-white hover:bg-navy-800"
            >
              Run Idempotent Import
            </button>
          </form>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="font-serif text-lg font-semibold text-navy-900">
            Courts Registry ({courtsQuery.data?.length ?? 0})
          </h2>
          <form onSubmit={handleCreateCourt} className="mt-4 space-y-3 border-b border-slate-200 pb-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <input
                type="text"
                required
                placeholder="Court Name"
                value={courtName}
                onChange={(e) => setCourtName(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                type="text"
                required
                placeholder="Short Code (e.g. DELHC)"
                value={shortCode}
                onChange={(e) => setShortCode(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <select
              value={level}
              onChange={(e) => setLevel(e.target.value as CourtLevel)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="supreme_court">Supreme Court</option>
              <option value="high_court">High Court</option>
              <option value="district_court">District Court</option>
              <option value="tribunal">Tribunal</option>
            </select>
            <input
              type="text"
              required
              value={bindingScope}
              onChange={(e) => setBindingScope(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <button
              type="submit"
              className="rounded-lg border border-navy-800 px-4 py-2 text-xs font-semibold text-navy-900 hover:bg-slate-50"
            >
              Register Court
            </button>
          </form>

          <ul className="mt-3 space-y-2 text-xs">
            {courtsQuery.data?.map((c) => (
              <li key={c.id} className="rounded bg-slate-50 p-2.5">
                <strong>{c.name}</strong> ({c.short_code} · {c.level}) — {c.binding_scope}
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
