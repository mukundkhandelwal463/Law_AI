import { FormEvent, useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import {
  ApiClientError,
  fetchOfflineStatus,
  resendVerificationEmail,
  verifyEmailToken,
} from "../lib/api";

export function VerifyEmailPage() {
  const [searchParams] = useSearchParams();
  const offlineQuery = useQuery({
    queryKey: ["offlineStatus"],
    queryFn: fetchOfflineStatus,
    retry: false,
  });
  const isOffline = offlineQuery.data?.app_mode === "offline";
  const initialToken = searchParams.get("token") ?? "";
  const [token, setToken] = useState(initialToken);
  const [resendEmail, setResendEmail] = useState("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!initialToken || isOffline) {
      return;
    }
    let active = true;
    setSubmitting(true);
    verifyEmailToken(initialToken)
      .then((res) => {
        if (active) {
          setStatusMessage(res.message);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setError(err instanceof ApiClientError ? err.message : "Verification failed.");
        }
      })
      .finally(() => {
        if (active) {
          setSubmitting(false);
        }
      });
    return () => {
      active = false;
    };
  }, [initialToken, isOffline]);

  async function handleVerify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setStatusMessage(null);
    setSubmitting(true);
    try {
      const res = await verifyEmailToken(token.trim());
      setStatusMessage(res.message);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Verification failed.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResend(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    try {
      const res = await resendVerificationEmail(resendEmail.trim());
      setStatusMessage(res.message);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Resend failed.");
    }
  }

  if (isOffline) {
    return (
      <div className="mx-auto max-w-md space-y-5 rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <div>
          <h1 className="font-serif text-2xl font-semibold text-navy-900">
            No Verification Token Needed Offline
          </h1>
          <p className="mt-2 text-sm text-slate-600">
            Offline Windows Edition runs completely locally without internet or an email server.
            Accounts activate automatically when created — just sign in with your email and password.
          </p>
        </div>
        <div className="flex flex-col gap-2.5 sm:flex-row">
          <Link
            to="/login"
            className="flex-1 rounded-lg bg-navy-900 px-4 py-2.5 text-center text-sm font-semibold text-white hover:bg-navy-800"
          >
            Sign In
          </Link>
          <Link
            to="/signup"
            className="flex-1 rounded-lg border border-navy-800 px-4 py-2.5 text-center text-sm font-medium text-navy-900 hover:bg-slate-50"
          >
            Create Account
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-md space-y-6 rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
      <div>
        <h1 className="font-serif text-2xl font-semibold text-navy-900">Verify Email</h1>
        <p className="mt-1 text-sm text-slate-600">
          Confirm your email address to activate your account.
        </p>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900"
        >
          {error}
        </div>
      )}

      {statusMessage && (
        <div
          role="status"
          className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900"
        >
          <p>{statusMessage}</p>
          <Link to="/login" className="mt-2 inline-block font-semibold underline">
            Proceed to Sign In
          </Link>
        </div>
      )}

      <form onSubmit={handleVerify} className="space-y-3">
        <label htmlFor="verify-token" className="block text-sm font-medium text-navy-900">
          Verification Token
        </label>
        <input
          id="verify-token"
          type="text"
          required
          value={token}
          onChange={(e) => setToken(e.target.value)}
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
        <button
          type="submit"
          disabled={submitting}
          className="w-full rounded-lg bg-navy-900 px-4 py-2 text-sm font-semibold text-white hover:bg-navy-800 disabled:opacity-60"
        >
          {submitting ? "Verifying..." : "Verify Email"}
        </button>
      </form>

      <form onSubmit={handleResend} className="border-t border-slate-200 pt-4 space-y-3">
        <label htmlFor="resend-email" className="block text-xs font-medium text-slate-700">
          Need a fresh link? Enter your registered email
        </label>
        <input
          id="resend-email"
          type="email"
          required
          value={resendEmail}
          onChange={(e) => setResendEmail(e.target.value)}
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
        <button
          type="submit"
          className="w-full rounded-lg border border-navy-800 px-4 py-2 text-sm font-medium text-navy-900 hover:bg-slate-50"
        >
          Resend Verification Link
        </button>
      </form>
    </div>
  );
}
