import { FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ApiClientError, loginAccount } from "../lib/api";
import { useAuth } from "../lib/useAuth";

export function LoginPage() {
  const navigate = useNavigate();
  const { applySession } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [mfaRequired, setMfaRequired] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const session = await loginAccount({
        email,
        password,
        totp_code: totpCode.trim() ? totpCode.trim() : undefined,
      });
      applySession(session);
      const isAdmin =
        session.user.role === "admin" ||
        session.user.role === "super_admin" ||
        session.user.role === "reviewer";
      navigate(isAdmin ? "/admin" : "/dashboard");
    } catch (err) {
      if (err instanceof ApiClientError) {
        if (err.code === "mfa_required") {
          setMfaRequired(true);
        }
        setError(err.message);
      } else {
        setError("Unable to reach authentication service.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
      <h1 className="font-serif text-2xl font-semibold text-navy-900">Sign In</h1>
      <p className="mt-1 text-sm text-slate-600">
        Access your BharatLaw AI legal research workspace.
      </p>

      {error && (
        <div
          role="alert"
          className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900"
        >
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="mt-6 space-y-4">
        <div>
          <label htmlFor="login-email" className="block text-sm font-medium text-navy-900">
            Email Address
          </label>
          <input
            id="login-email"
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-navy-800"
          />
        </div>

        <div>
          <label htmlFor="login-password" className="block text-sm font-medium text-navy-900">
            Password
          </label>
          <input
            id="login-password"
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-navy-800"
          />
        </div>

        {mfaRequired && (
          <div>
            <label htmlFor="login-totp" className="block text-sm font-medium text-navy-900">
              Authenticator 6-Digit Code (MFA)
            </label>
            <input
              id="login-totp"
              type="text"
              inputMode="numeric"
              required
              value={totpCode}
              onChange={(e) => setTotpCode(e.target.value)}
              placeholder="123456"
              className="mt-1 w-full rounded-lg border border-gold-500 px-3 py-2 text-sm tracking-widest"
            />
          </div>
        )}

        <button
          type="submit"
          disabled={submitting}
          className="w-full rounded-lg bg-navy-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-navy-800 disabled:opacity-60"
        >
          {submitting ? "Signing in..." : "Sign In"}
        </button>
      </form>

      <div className="mt-6 flex items-center justify-between text-xs text-slate-600">
        <Link to="/forgot-password" className="hover:text-navy-900 hover:underline">
          Forgot password?
        </Link>
        <Link to="/signup" className="font-medium text-navy-900 hover:underline">
          Create an account
        </Link>
      </div>
    </div>
  );
}
