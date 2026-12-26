import { FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import { ApiClientError, signupAccount } from "../lib/api";

export function SignupPage() {
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"user" | "advocate">("user");
  const [acceptedNotice, setAcceptedNotice] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [isLocalAutoVerified, setIsLocalAutoVerified] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSuccessMessage(null);
    setIsLocalAutoVerified(false);
    setSubmitting(true);
    try {
      const res = await signupAccount({
        email,
        full_name: fullName,
        password,
        role,
        accepted_online_notice: acceptedNotice,
      });
      setSuccessMessage(res.message);
      setIsLocalAutoVerified(!res.email_verification_sent || res.delivery_mode === "local_offline");
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.message);
      } else {
        setError("Failed to register account.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-lg rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
      <h1 className="font-serif text-2xl font-semibold text-navy-900">Create Account</h1>
      <p className="mt-1 text-sm text-slate-600">
        Register for BharatLaw AI Online Edition. Administrative roles are provisioned separately via
        CLI and server governance.
      </p>

      {error && (
        <div
          role="alert"
          className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900"
        >
          {error}
        </div>
      )}

      {successMessage && (
        <div
          role="status"
          className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900"
        >
          <p>{successMessage}</p>
          {isLocalAutoVerified ? (
            <p className="mt-2">
              No email or verification token is needed offline.{" "}
              <Link to="/login" className="font-semibold underline">
                Sign In Now
              </Link>
            </p>
          ) : (
            <p className="mt-2">
              Already have your verification token?{" "}
              <Link to="/verify-email" className="font-semibold underline">
                Verify Email
              </Link>
            </p>
          )}
        </div>
      )}

      <form onSubmit={handleSubmit} className="mt-6 space-y-4">
        <div>
          <label htmlFor="signup-name" className="block text-sm font-medium text-navy-900">
            Full Name
          </label>
          <input
            id="signup-name"
            type="text"
            required
            minLength={2}
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label htmlFor="signup-email" className="block text-sm font-medium text-navy-900">
            Email Address
          </label>
          <input
            id="signup-email"
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label htmlFor="signup-password" className="block text-sm font-medium text-navy-900">
            Password (min 12 characters, including a letter and digit)
          </label>
          <input
            id="signup-password"
            type="password"
            required
            minLength={12}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label htmlFor="signup-role" className="block text-sm font-medium text-navy-900">
            Account Profile
          </label>
          <select
            id="signup-role"
            value={role}
            onChange={(e) => setRole(e.target.value === "advocate" ? "advocate" : "user")}
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            <option value="user">Citizen / Law Student / Researcher</option>
            <option value="advocate">Advocate / Legal Team</option>
          </select>
        </div>

        <label className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-gold-100/50 p-3 text-xs text-navy-900">
          <input
            type="checkbox"
            checked={acceptedNotice}
            onChange={(e) => setAcceptedNotice(e.target.checked)}
            className="mt-0.5 h-4 w-4 rounded border-slate-400"
          />
          <span>
            I understand that Online Edition processes prompts and case documents on operator-owned
            servers (never external commercial LLM APIs) and provides legal research assistance—not
            legal advice or guaranteed outcomes.
          </span>
        </label>

        <button
          type="submit"
          disabled={submitting}
          className="w-full rounded-lg bg-navy-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-navy-800 disabled:opacity-60"
        >
          {submitting ? "Creating account..." : "Create Account"}
        </button>
      </form>

      <p className="mt-6 text-center text-xs text-slate-600">
        Already registered?{" "}
        <Link to="/login" className="font-medium text-navy-900 hover:underline">
          Sign in
        </Link>
      </p>
    </div>
  );
}
