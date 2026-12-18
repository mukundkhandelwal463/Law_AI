import { FormEvent, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Download,
  KeyRound,
  Lock,
  MessageSquare,
  Search,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  UserCheck,
} from "lucide-react";
import { Link, Navigate } from "react-router-dom";
import {
  ApiClientError,
  eraseMyDpdpAccount,
  exportMyDpdpData,
  fetchDpdpPrivacySummary,
  fetchSystemStatus,
  MFASetupResponse,
  setupMfa,
  verifyMfa,
} from "../lib/api";
import { useAuth } from "../lib/useAuth";

export function DashboardPage() {
  const { user, isLoading, refreshSession } = useAuth();
  const [mfaSecret, setMfaSecret] = useState<MFASetupResponse | null>(null);
  const [totpCode, setTotpCode] = useState("");
  const [mfaMessage, setMfaMessage] = useState<string | null>(null);
  const [mfaError, setMfaError] = useState<string | null>(null);
  const [dpdpMessage, setDpdpMessage] = useState<string | null>(null);
  const [dpdpError, setDpdpError] = useState<string | null>(null);
  const [isExporting, setIsExporting] = useState(false);
  const [showEraseForm, setShowEraseForm] = useState(false);
  const [erasePassword, setErasePassword] = useState("");
  const [erasePhrase, setErasePhrase] = useState("");
  const [isErasing, setIsErasing] = useState(false);

  const statusQuery = useQuery({
    queryKey: ["systemStatus"],
    queryFn: fetchSystemStatus,
  });

  const privacyQuery = useQuery({
    queryKey: ["dpdpPrivacySummary", user?.id],
    queryFn: fetchDpdpPrivacySummary,
    enabled: Boolean(user),
    retry: false,
  });

  if (isLoading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
        Loading workspace session...
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  async function handleStartMfa() {
    setMfaError(null);
    setMfaMessage(null);
    try {
      const res = await setupMfa();
      setMfaSecret(res);
    } catch (err) {
      setMfaError(err instanceof ApiClientError ? err.message : "MFA setup failed.");
    }
  }

  async function handleVerifyMfa(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMfaError(null);
    try {
      const res = await verifyMfa(totpCode);
      setMfaMessage(res.message);
      setMfaSecret(null);
      setTotpCode("");
      await refreshSession();
    } catch (err) {
      setMfaError(err instanceof ApiClientError ? err.message : "MFA verification failed.");
    }
  }

  async function handleExportDpdp() {
    setDpdpError(null);
    setDpdpMessage(null);
    setIsExporting(true);
    try {
      const payload = await exportMyDpdpData();
      if (typeof URL.createObjectURL === "function") {
        const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
        const url = URL.createObjectURL(blob);
        const anchor = document.createElement("a");
        anchor.href = url;
        anchor.download = "bharatlaw-dpdp-export.json";
        anchor.click();
        URL.revokeObjectURL(url);
      }
      setDpdpMessage(
        `DPDP export ready (${payload.cases.length} private cases, ${payload.chat_sessions.length} chat sessions). Credentials excluded.`
      );
    } catch (err) {
      setDpdpError(err instanceof ApiClientError ? err.message : "Failed to export DPDP data.");
    } finally {
      setIsExporting(false);
    }
  }

  async function handleEraseDpdp(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setDpdpError(null);
    setDpdpMessage(null);
    setIsErasing(true);
    try {
      const res = await eraseMyDpdpAccount({
        password: erasePassword,
        confirm_phrase: erasePhrase,
      });
      setDpdpMessage(res.message);
      setShowEraseForm(false);
      setErasePassword("");
      setErasePhrase("");
      await refreshSession();
    } catch (err) {
      setDpdpError(err instanceof ApiClientError ? err.message : "Account erasure failed.");
    } finally {
      setIsErasing(false);
    }
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-navy-800 bg-navy-900 p-6 text-white">
        <div>
          <p className="text-xs uppercase tracking-wider text-gold-400">User Workspace</p>
          <h1 className="mt-1 font-serif text-2xl font-semibold">{user.full_name}</h1>
          <p className="text-sm text-slate-300">{user.email}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <Link
            to="/cases"
            className="inline-flex items-center gap-1.5 rounded-lg bg-gold-500 px-3 py-1.5 font-semibold text-navy-950 hover:bg-gold-400"
          >
            <Lock className="h-3.5 w-3.5" aria-hidden="true" />
            My Cases
          </Link>
          <Link
            to="/assistant"
            className="inline-flex items-center gap-1.5 rounded-lg border border-gold-400 px-3 py-1.5 font-semibold text-gold-300 hover:bg-navy-800"
          >
            <MessageSquare className="h-3.5 w-3.5" aria-hidden="true" />
            AI Legal Assistant
          </Link>
          <Link
            to="/research"
            className="inline-flex items-center gap-1.5 rounded-lg border border-gold-400 px-3 py-1.5 font-semibold text-gold-300 hover:bg-navy-800"
          >
            <Search className="h-3.5 w-3.5" aria-hidden="true" />
            Hybrid Search
          </Link>
          <span className="inline-flex items-center gap-1 rounded-full bg-navy-800 px-3 py-1 text-gold-400 ring-1 ring-gold-500/40">
            <UserCheck className="h-3.5 w-3.5" aria-hidden="true" />
            Role: {user.role}
          </span>
          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-950 px-3 py-1 text-emerald-200 ring-1 ring-emerald-400/30">
            <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
            MFA: {user.mfa_enabled ? "Enabled" : "Not Enabled"}
          </span>
        </div>
      </div>

      <section aria-labelledby="mfa-heading" className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 id="mfa-heading" className="font-serif text-lg font-semibold text-navy-900">
              Account Security &amp; TOTP Multi-Factor Authentication
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              Protect your private workspace with a 6-digit authenticator code.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void handleStartMfa()}
            className="inline-flex items-center gap-2 rounded-lg border border-navy-800 px-4 py-2 text-sm font-medium text-navy-900 hover:bg-slate-50"
          >
            <KeyRound className="h-4 w-4" aria-hidden="true" />
            {user.mfa_enabled ? "Rotate TOTP Secret" : "Enable TOTP MFA"}
          </button>
        </div>

        {mfaError && (
          <div role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-900">
            {mfaError}
          </div>
        )}
        {mfaMessage && (
          <div role="status" className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">
            {mfaMessage}
          </div>
        )}

        {mfaSecret && (
          <form onSubmit={handleVerifyMfa} className="mt-4 space-y-3 rounded-lg border border-slate-200 bg-slate-50 p-4">
            <p className="text-xs text-slate-700">
              Add this secret to your authenticator app: <code className="font-mono font-semibold">{mfaSecret.secret}</code>
            </p>
            <p className="break-all text-xs text-slate-500">URI: {mfaSecret.provisioning_uri}</p>
            <div className="flex flex-wrap items-center gap-3">
              <input
                type="text"
                inputMode="numeric"
                required
                placeholder="Enter 6-digit code"
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              />
              <button
                type="submit"
                className="rounded-lg bg-navy-900 px-4 py-2 text-sm font-semibold text-white hover:bg-navy-800"
              >
                Confirm &amp; Enable MFA
              </button>
            </div>
          </form>
        )}
      </section>

      <section aria-labelledby="dpdp-privacy-heading" className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 id="dpdp-privacy-heading" className="font-serif text-lg font-semibold text-navy-900">
              DPDP Data Privacy, Portability Export &amp; Account Erasure
            </h2>
            <p className="mt-1 text-xs text-slate-600">
              Review your owner-isolated legal workspace footprint, export a machine-readable JSON
              copy, or permanently erase your account and private files.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={isExporting}
              onClick={() => void handleExportDpdp()}
              className="inline-flex items-center gap-2 rounded-lg border border-navy-800 bg-white px-4 py-2 text-xs font-semibold text-navy-900 hover:bg-slate-50 disabled:opacity-60"
            >
              <Download className="h-4 w-4" aria-hidden="true" />
              {isExporting ? "Preparing Export..." : "Download My Data (DPDP Export)"}
            </button>
            <button
              type="button"
              onClick={() => setShowEraseForm((prev) => !prev)}
              className="inline-flex items-center gap-2 rounded-lg border border-red-300 bg-red-50 px-4 py-2 text-xs font-semibold text-red-900 hover:bg-red-100"
            >
              <Trash2 className="h-4 w-4" aria-hidden="true" />
              Erase Account &amp; Data
            </button>
          </div>
        </div>

        {privacyQuery.data && (
          <div className="mt-4 grid gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs sm:grid-cols-3">
            <div>
              <span className="font-semibold text-navy-900">Private Cases:</span>{" "}
              {privacyQuery.data.cases_count}
            </div>
            <div>
              <span className="font-semibold text-navy-900">Uploaded Case Files:</span>{" "}
              {privacyQuery.data.case_documents_count}
            </div>
            <div>
              <span className="font-semibold text-navy-900">Generated PDF Reports:</span>{" "}
              {privacyQuery.data.case_reports_count}
            </div>
            <div>
              <span className="font-semibold text-navy-900">Chat Sessions:</span>{" "}
              {privacyQuery.data.chat_sessions_count} ({privacyQuery.data.chat_messages_count}{" "}
              messages)
            </div>
            <div>
              <span className="font-semibold text-navy-900">Audit Events:</span>{" "}
              {privacyQuery.data.audit_events_count}
            </div>
            <div>
              <span className="font-semibold text-navy-900">Online Notice Consent:</span>{" "}
              {privacyQuery.data.online_notice_accepted_at ? "Recorded" : "Not Recorded"}
            </div>
          </div>
        )}

        {dpdpError && (
          <div role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-900">
            {dpdpError}
          </div>
        )}
        {dpdpMessage && (
          <div role="status" className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
            {dpdpMessage}
          </div>
        )}

        {showEraseForm && (
          <form
            onSubmit={(e) => void handleEraseDpdp(e)}
            className="mt-4 space-y-3 rounded-lg border border-red-200 bg-red-50/70 p-4 text-xs"
          >
            <p className="flex items-center gap-2 font-semibold text-red-950">
              <ShieldAlert className="h-4 w-4 text-red-700" aria-hidden="true" />
              Irreversible Action: Deletes your account, private cases, uploaded documents, PDFs &amp;
              chat history.
            </p>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="dpdp-password" className="block font-medium text-red-950">
                  Confirm Current Password
                </label>
                <input
                  id="dpdp-password"
                  type="password"
                  required
                  value={erasePassword}
                  onChange={(e) => setErasePassword(e.target.value)}
                  className="mt-1 w-full rounded border border-red-300 bg-white px-3 py-1.5"
                />
              </div>
              <div>
                <label htmlFor="dpdp-phrase" className="block font-medium text-red-950">
                  Type <code>ERASE MY DATA</code>
                </label>
                <input
                  id="dpdp-phrase"
                  type="text"
                  required
                  placeholder="ERASE MY DATA"
                  value={erasePhrase}
                  onChange={(e) => setErasePhrase(e.target.value)}
                  className="mt-1 w-full rounded border border-red-300 bg-white px-3 py-1.5"
                />
              </div>
            </div>
            <button
              type="submit"
              disabled={isErasing}
              className="rounded-lg bg-red-800 px-4 py-2 font-semibold text-white hover:bg-red-700 disabled:opacity-60"
            >
              {isErasing ? "Erasing Account & Data..." : "Confirm Permanent Erasure"}
            </button>
          </form>
        )}
      </section>

      {statusQuery.data && (
        <section aria-labelledby="user-modules" className="space-y-3">
          <h2 id="user-modules" className="font-serif text-lg font-semibold text-navy-900">
            Platform Modules (Live Availability)
          </h2>
          <div className="grid gap-4 sm:grid-cols-2">
            {statusQuery.data.modules.map((mod) => (
              <div key={mod.key} className="rounded-xl border border-slate-200 bg-white p-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase text-slate-500">Phase {mod.phase}</span>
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
                <h3 className="mt-1 font-serif text-base font-semibold text-navy-900">{mod.name}</h3>
                <p className="mt-1 text-xs text-slate-600">{mod.summary}</p>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
