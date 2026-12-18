import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, ShieldAlert } from "lucide-react";
import { Link, Navigate } from "react-router-dom";
import {
  ApiClientError,
  adminRunRetrievalBenchmark,
  BenchmarkReportResponse,
  fetchAdminAuditLogs,
  fetchAdminOverview,
  fetchAdminUsers,
  updateAdminUser,
  UserRole,
  UserStatus,
} from "../lib/api";
import { useAuth } from "../lib/useAuth";

export function AdminPage() {
  const { user, isLoading, isAdminPanelUser } = useAuth();
  const queryClient = useQueryClient();
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [benchmarkReport, setBenchmarkReport] = useState<BenchmarkReportResponse | null>(null);
  const [isBenchmarkRunning, setIsBenchmarkRunning] = useState(false);

  const isFullAdmin = user?.role === "admin" || user?.role === "super_admin";

  const overviewQuery = useQuery({
    queryKey: ["adminOverview"],
    queryFn: fetchAdminOverview,
    enabled: Boolean(isAdminPanelUser),
    retry: false,
  });

  const usersQuery = useQuery({
    queryKey: ["adminUsers"],
    queryFn: () => fetchAdminUsers(1, 20),
    enabled: Boolean(isFullAdmin),
    retry: false,
  });

  const auditQuery = useQuery({
    queryKey: ["adminAuditLogs"],
    queryFn: () => fetchAdminAuditLogs(1, 20),
    enabled: Boolean(isFullAdmin),
    retry: false,
  });

  if (isLoading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
        Verifying administrative permissions...
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  if (!isAdminPanelUser) {
    return (
      <div
        role="alert"
        className="mx-auto max-w-xl rounded-2xl border border-red-200 bg-red-50 p-8 text-red-950"
      >
        <div className="flex items-center gap-3">
          <ShieldAlert className="h-6 w-6 text-red-700" aria-hidden="true" />
          <h1 className="font-serif text-xl font-semibold">403 — Access Denied</h1>
        </div>
        <p className="mt-2 text-sm">
          Administrator, Reviewer, or Super Admin permissions are required to view the Admin Control
          Centre. All administrative endpoints enforce role checks on the server.
        </p>
      </div>
    );
  }

  async function handleRoleChange(targetUserId: string, role: UserRole) {
    setActionError(null);
    setActionMessage(null);
    try {
      const updated = await updateAdminUser(targetUserId, {
        role,
        reason: `Role changed to ${role} via Admin Control Centre`,
      });
      setActionMessage(`Updated ${updated.email} role to ${updated.role}.`);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["adminUsers"] }),
        queryClient.invalidateQueries({ queryKey: ["adminAuditLogs"] }),
        queryClient.invalidateQueries({ queryKey: ["adminOverview"] }),
      ]);
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : "Failed to update user role.");
    }
  }

  async function handleStatusChange(targetUserId: string, status: UserStatus) {
    setActionError(null);
    setActionMessage(null);
    try {
      const updated = await updateAdminUser(targetUserId, {
        status,
        reason: `Account status set to ${status} via Admin Control Centre`,
      });
      setActionMessage(`Updated ${updated.email} status to ${updated.status}.`);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["adminUsers"] }),
        queryClient.invalidateQueries({ queryKey: ["adminAuditLogs"] }),
        queryClient.invalidateQueries({ queryKey: ["adminOverview"] }),
      ]);
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : "Failed to update user status.");
    }
  }

  async function handleRunBenchmark() {
    setActionError(null);
    setActionMessage(null);
    setIsBenchmarkRunning(true);
    try {
      const report = await adminRunRetrievalBenchmark({ top_k: 10 });
      setBenchmarkReport(report);
      setActionMessage(
        `Benchmark complete: ${report.passed_cases}/${report.total_cases} passed (Recall@10: ${(
          report.recall_at_10 * 100
        ).toFixed(1)}%).`
      );
    } catch (err) {
      setActionError(
        err instanceof ApiClientError ? err.message : "Retrieval benchmark failed."
      );
    } finally {
      setIsBenchmarkRunning(false);
    }
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-navy-800 bg-navy-900 p-6 text-white">
        <div>
          <p className="text-xs uppercase tracking-wider text-gold-400">Admin Control Centre</p>
          <h1 className="mt-1 font-serif text-2xl font-semibold">
            Governance, Roles &amp; Audit Logs
          </h1>
          <p className="mt-1 text-sm text-slate-300">
            Signed in as {user.email} ({user.role}).
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            to="/admin/ingestion"
            className="rounded-lg bg-gold-500 px-4 py-2 text-xs font-semibold text-navy-950 hover:bg-gold-400"
          >
            Ingestion &amp; Review Queue
          </Link>
          <Link
            to="/admin/legislation"
            className="rounded-lg border border-gold-400 px-4 py-2 text-xs font-semibold text-gold-300 hover:bg-navy-800"
          >
            Structured Legislation
          </Link>
          <Link
            to="/admin/judgments"
            className="rounded-lg border border-gold-400 px-4 py-2 text-xs font-semibold text-gold-300 hover:bg-navy-800"
          >
            Judgments &amp; SC Importer
          </Link>
          <Link
            to="/admin/books"
            className="rounded-lg border border-gold-400 px-4 py-2 text-xs font-semibold text-gold-300 hover:bg-navy-800"
          >
            Books &amp; Licences
          </Link>
          <Link
            to="/admin/updates"
            className="rounded-lg border border-gold-400 px-4 py-2 text-xs font-semibold text-gold-300 hover:bg-navy-800"
          >
            Updates &amp; Packages
          </Link>
          <Link
            to="/research"
            className="rounded-lg border border-slate-500 px-4 py-2 text-xs font-semibold text-slate-200 hover:bg-navy-800"
          >
            Hybrid Search Console
          </Link>
        </div>
      </div>

      {actionError && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900">
          {actionError}
        </div>
      )}
      {actionMessage && (
        <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
          {actionMessage}
        </div>
      )}

      {overviewQuery.data && (
        <section aria-labelledby="admin-metrics" className="grid gap-4 sm:grid-cols-3 lg:grid-cols-6">
          {[
            ["Total Users", overviewQuery.data.total_users],
            ["Active Users", overviewQuery.data.active_users],
            ["Pending Verify", overviewQuery.data.pending_verifications],
            ["Active Sessions", overviewQuery.data.active_sessions],
            ["Audit Events", overviewQuery.data.audit_events_count],
            ["Admin MFA", overviewQuery.data.admin_mfa_enabled_count],
          ].map(([label, val]) => (
            <div key={String(label)} className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs text-slate-500">{label}</p>
              <p className="mt-1 font-serif text-2xl font-semibold text-navy-900">{val}</p>
            </div>
          ))}
        </section>
      )}

      <section
        aria-labelledby="rag-benchmark-heading"
        className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 id="rag-benchmark-heading" className="font-serif text-lg font-semibold text-navy-900">
              Hybrid RAG Retrieval Benchmark
            </h2>
            <p className="text-xs text-slate-600">
              Evaluates Recall@10, MRR, primary-authority Top-1 ranking, and classified failure modes
              against <code>eval/benchmark/retrieval_eval_v1.json</code>.
            </p>
          </div>
          <button
            type="button"
            disabled={isBenchmarkRunning}
            onClick={() => void handleRunBenchmark()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-navy-900 px-4 py-2 text-xs font-semibold text-gold-400 hover:bg-navy-800 disabled:opacity-60"
          >
            <Activity className="h-4 w-4" aria-hidden="true" />
            {isBenchmarkRunning ? "Running Benchmark..." : "Run Retrieval Benchmark"}
          </button>
        </div>

        {benchmarkReport && (
          <div className="space-y-4 pt-2">
            <div className="grid gap-3 sm:grid-cols-4">
              <div className="rounded-lg bg-slate-50 p-3">
                <p className="text-xs text-slate-500">Recall@10</p>
                <p className="font-serif text-xl font-semibold text-navy-900">
                  {(benchmarkReport.recall_at_10 * 100).toFixed(1)}%
                </p>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <p className="text-xs text-slate-500">MRR</p>
                <p className="font-serif text-xl font-semibold text-navy-900">
                  {benchmarkReport.mrr.toFixed(3)}
                </p>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <p className="text-xs text-slate-500">Primary Authority Top-1</p>
                <p className="font-serif text-xl font-semibold text-navy-900">
                  {(benchmarkReport.primary_authority_top1_rate * 100).toFixed(1)}%
                </p>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <p className="text-xs text-slate-500">Cases Passed</p>
                <p className="font-serif text-xl font-semibold text-navy-900">
                  {benchmarkReport.passed_cases} / {benchmarkReport.total_cases}
                </p>
              </div>
            </div>

            {Object.keys(benchmarkReport.failures_by_type).length > 0 ? (
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950">
                <strong>Failures by Type:</strong>{" "}
                {Object.entries(benchmarkReport.failures_by_type)
                  .map(([k, v]) => `${k}: ${v}`)
                  .join(" · ")}
              </div>
            ) : (
              <p className="text-xs font-medium text-emerald-700">
                Failures by Type: None (0 failures recorded).
              </p>
            )}

            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead>
                  <tr className="uppercase text-slate-500">
                    <th className="py-2 pr-3">Case</th>
                    <th className="py-2 pr-3">Category</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">Rank</th>
                    <th className="py-2 pr-3">Top Authority</th>
                    <th className="py-2">Failure Type</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {benchmarkReport.results.map((r) => (
                    <tr key={r.case_id}>
                      <td className="py-2 pr-3 font-mono font-medium text-navy-900">{r.case_id}</td>
                      <td className="py-2 pr-3 text-slate-600">{r.category}</td>
                      <td className="py-2 pr-3">
                        <span
                          className={`rounded-full px-2 py-0.5 font-semibold ${
                            r.passed
                              ? "bg-emerald-100 text-emerald-800"
                              : "bg-red-100 text-red-800"
                          }`}
                        >
                          {r.passed ? "PASS" : "FAIL"}
                        </span>
                      </td>
                      <td className="py-2 pr-3">{r.rank_of_first_match ?? "—"}</td>
                      <td className="py-2 pr-3">{r.top_hit_authority ?? "—"}</td>
                      <td className="py-2 font-mono text-red-700">{r.failure_type ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>

      {isFullAdmin && usersQuery.data && (
        <section aria-labelledby="admin-users-heading" className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 id="admin-users-heading" className="font-serif text-lg font-semibold text-navy-900">
            User &amp; Role Management ({usersQuery.data.total})
          </h2>
          <div className="mt-4 overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead>
                <tr className="text-xs uppercase text-slate-500">
                  <th className="py-2 pr-4">Email</th>
                  <th className="py-2 pr-4">Role</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 pr-4">MFA</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {usersQuery.data.items.map((item) => (
                  <tr key={item.id}>
                    <td className="py-2.5 pr-4 font-medium text-navy-900">{item.email}</td>
                    <td className="py-2.5 pr-4">
                      <select
                        aria-label={`Role for ${item.email}`}
                        disabled={item.id === user.id}
                        value={item.role}
                        onChange={(e) => void handleRoleChange(item.id, e.target.value as UserRole)}
                        className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                      >
                        <option value="user">user</option>
                        <option value="advocate">advocate</option>
                        <option value="reviewer">reviewer</option>
                        <option value="admin">admin</option>
                        <option value="super_admin">super_admin</option>
                      </select>
                    </td>
                    <td className="py-2.5 pr-4 text-xs">{item.status}</td>
                    <td className="py-2.5 pr-4 text-xs">{item.mfa_enabled ? "On" : "Off"}</td>
                    <td className="py-2.5">
                      {item.id !== user.id && item.status !== "suspended" && (
                        <button
                          type="button"
                          onClick={() => void handleStatusChange(item.id, "suspended")}
                          className="rounded border border-red-300 px-2.5 py-1 text-xs text-red-700 hover:bg-red-50"
                        >
                          Suspend
                        </button>
                      )}
                      {item.id !== user.id && item.status === "suspended" && (
                        <button
                          type="button"
                          onClick={() => void handleStatusChange(item.id, "active")}
                          className="rounded border border-emerald-300 px-2.5 py-1 text-xs text-emerald-700 hover:bg-emerald-50"
                        >
                          Reactivate
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {isFullAdmin && auditQuery.data && (
        <section aria-labelledby="admin-audit-heading" className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 id="admin-audit-heading" className="font-serif text-lg font-semibold text-navy-900">
            Recent Audit Logs ({auditQuery.data.total})
          </h2>
          <div className="mt-4 overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead>
                <tr className="uppercase text-slate-500">
                  <th className="py-2 pr-4">Timestamp</th>
                  <th className="py-2 pr-4">Action</th>
                  <th className="py-2 pr-4">Entity</th>
                  <th className="py-2">Request ID</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {auditQuery.data.items.map((log) => (
                  <tr key={log.id}>
                    <td className="py-2 pr-4 text-slate-600">{log.created_at}</td>
                    <td className="py-2 pr-4 font-mono font-medium text-navy-900">{log.action}</td>
                    <td className="py-2 pr-4 text-slate-700">{log.entity}</td>
                    <td className="py-2 font-mono text-slate-500">{log.request_id}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
