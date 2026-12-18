import { FormEvent, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Briefcase, FolderPlus, Lock, Trash2 } from "lucide-react";
import { Link, Navigate } from "react-router-dom";
import {
  ApiClientError,
  createPrivateCase,
  deletePrivateCase,
  fetchMyCases,
} from "../lib/api";
import { useAuth } from "../lib/useAuth";

export function CasesPage() {
  const { user, isLoading } = useAuth();
  const queryClient = useQueryClient();

  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("criminal");
  const [userRole, setUserRole] = useState("petitioner");
  const [courtName, setCourtName] = useState("");
  const [stateName, setStateName] = useState("");
  const [incidentDate, setIncidentDate] = useState("");
  const [opposingParty, setOpposingParty] = useState("");
  const [summary, setSummary] = useState("");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const casesQuery = useQuery({
    queryKey: ["myPrivateCases"],
    queryFn: () => fetchMyCases(1, 25),
    enabled: Boolean(user),
  });

  if (isLoading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
        Loading private case workspaces...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;

  async function handleCreateCase(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const created = await createPrivateCase({
        title,
        category,
        user_role: userRole,
        court_name: courtName || undefined,
        state: stateName || undefined,
        incident_date: incidentDate || undefined,
        opposing_party: opposingParty || undefined,
        summary: summary || undefined,
      });
      setStatusMsg(`Created private workspace "${created.case.title}".`);
      setTitle("");
      setSummary("");
      await queryClient.invalidateQueries({ queryKey: ["myPrivateCases"] });
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Failed to create case.");
    }
  }

  async function handleDeleteCase(caseId: string) {
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await deletePrivateCase(caseId);
      setStatusMsg(res.message);
      await queryClient.invalidateQueries({ queryKey: ["myPrivateCases"] });
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Failed to delete case.");
    }
  }

  return (
    <div className="space-y-8">
      <div className="rounded-2xl border border-navy-800 bg-navy-900 p-6 text-white">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-xs uppercase tracking-wider text-gold-400">
              Phase 8 · Confidential Case Workspaces
            </p>
            <h1 className="mt-1 font-serif text-2xl font-semibold">
              My Private Case Workspaces
            </h1>
            <p className="mt-1 text-xs text-slate-300">
              Files and facts uploaded here are strictly isolated to your account (
              <code>{user.email}</code>) and never enter public search or shared corpora.
            </p>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-navy-800 px-3 py-1 text-xs text-gold-400 ring-1 ring-gold-500/40">
            <Lock className="h-3.5 w-3.5" aria-hidden="true" />
            Owner-Isolated + RLS
          </span>
        </div>
      </div>

      {errorMsg && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900">
          {errorMsg}
        </div>
      )}
      {statusMsg && (
        <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
          {statusMsg}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <form
          onSubmit={(e) => void handleCreateCase(e)}
          className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-1"
        >
          <h2 className="flex items-center gap-2 font-serif text-lg font-semibold text-navy-900">
            <FolderPlus className="h-5 w-5 text-navy-800" aria-hidden="true" />
            Create Private Case
          </h2>

          <div>
            <label htmlFor="case-title-input" className="block text-xs font-medium text-slate-700">
              Case Title
            </label>
            <input
              id="case-title-input"
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g., Fictional Petitioner Bail Application"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="grid gap-2 sm:grid-cols-2">
            <div>
              <label htmlFor="case-cat" className="block text-xs font-medium text-slate-700">
                Category
              </label>
              <select
                id="case-cat"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs"
              >
                <option value="criminal">Criminal</option>
                <option value="civil">Civil</option>
                <option value="constitutional">Constitutional</option>
                <option value="corporate">Corporate</option>
                <option value="property">Property</option>
                <option value="family">Family</option>
                <option value="consumer">Consumer</option>
              </select>
            </div>
            <div>
              <label htmlFor="case-role" className="block text-xs font-medium text-slate-700">
                Your Role
              </label>
              <select
                id="case-role"
                value={userRole}
                onChange={(e) => setUserRole(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs"
              >
                <option value="petitioner">Petitioner</option>
                <option value="respondent">Respondent</option>
                <option value="accused">Accused</option>
                <option value="complainant">Complainant</option>
                <option value="appellant">Appellant</option>
                <option value="plaintiff">Plaintiff</option>
                <option value="defendant">Defendant</option>
              </select>
            </div>
          </div>

          <div className="grid gap-2 sm:grid-cols-2">
            <input
              type="text"
              value={courtName}
              onChange={(e) => setCourtName(e.target.value)}
              placeholder="Court (optional)"
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
            <input
              type="text"
              value={stateName}
              onChange={(e) => setStateName(e.target.value)}
              placeholder="State (optional)"
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>

          <div className="grid gap-2 sm:grid-cols-2">
            <div>
              <label htmlFor="case-incident-date" className="block text-xs text-slate-600">
                Incident Date
              </label>
              <input
                id="case-incident-date"
                type="date"
                value={incidentDate}
                onChange={(e) => setIncidentDate(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
            </div>
            <div>
              <label htmlFor="case-opposing" className="block text-xs text-slate-600">
                Opposing Party
              </label>
              <input
                id="case-opposing"
                type="text"
                value={opposingParty}
                onChange={(e) => setOpposingParty(e.target.value)}
                placeholder="Opposing side"
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
            </div>
          </div>

          <textarea
            rows={3}
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
            placeholder="Brief factual summary (saved explicitly as user-alleged summary)..."
            className="w-full rounded-lg border border-slate-300 p-2.5 text-xs"
          />

          <button
            type="submit"
            className="w-full rounded-lg bg-navy-900 px-4 py-2 text-xs font-semibold text-gold-400 hover:bg-navy-800"
          >
            Create Confidential Workspace
          </button>
        </form>

        <section className="space-y-4 lg:col-span-2">
          <h2 className="font-serif text-xl font-semibold text-navy-900">
            Active Workspaces ({casesQuery.data?.total ?? 0})
          </h2>

          {casesQuery.data && casesQuery.data.items.length === 0 && (
            <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-600">
              No private case workspaces created yet.
            </div>
          )}

          <div className="space-y-3">
            {casesQuery.data?.items.map((item) => (
              <article
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
              >
                <div>
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className="rounded-full bg-navy-900 px-2.5 py-0.5 font-semibold uppercase text-gold-400">
                      {item.category}
                    </span>
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-slate-700">
                      Role: {item.user_role}
                    </span>
                    {item.incident_date && (
                      <span className="rounded bg-gold-100 px-2 py-0.5 font-mono text-navy-900">
                        Incident: {item.incident_date}
                      </span>
                    )}
                  </div>
                  <h3 className="mt-2 font-serif text-lg font-semibold text-navy-900">
                    {item.title}
                  </h3>
                  <p className="text-xs text-slate-500">
                    {item.court_name ?? "Forum pending"}
                    {item.state ? ` · ${item.state}` : ""}
                  </p>
                </div>

                <div className="flex items-center gap-2">
                  <Link
                    to={`/cases/${item.id}`}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-navy-900 px-3.5 py-2 text-xs font-semibold text-gold-400 hover:bg-navy-800"
                  >
                    <Briefcase className="h-3.5 w-3.5" aria-hidden="true" />
                    Open Workspace
                  </Link>
                  <button
                    type="button"
                    aria-label={`Delete case ${item.title}`}
                    onClick={() => void handleDeleteCase(item.id)}
                    className="rounded-lg border border-red-200 p-2 text-red-700 hover:bg-red-50"
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                  </button>
                </div>
              </article>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
