export function PrivacyPage() {
  return (
    <article className="max-w-3xl space-y-6 rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
      <h1 className="font-serif text-3xl font-semibold text-navy-900">
        Privacy, Online Processing &amp; DPDP Readiness
      </h1>
      <p className="text-sm leading-relaxed text-slate-700">
        <strong>Online Server Processing Notice:</strong> In the BharatLaw AI Online Edition,
        prompts, uploaded case documents, and generated reports are processed on servers controlled
        by the platform operator—not on your local device. Inference runs exclusively on
        self-hosted open-weight models inside a private network boundary and is never transmitted to
        external commercial LLM APIs.
      </p>
      <p className="text-sm leading-relaxed text-slate-700">
        <strong>Private Case Isolation:</strong> User case workspaces are logically isolated per{" "}
        <code>owner_id</code> (and reinforced with PostgreSQL Row-Level Security in Phase 8+). Admin
        access over official legal knowledge does not grant access to private user case files.
      </p>
      <p className="text-sm leading-relaxed text-slate-700">
        <strong>DPDP Act 2023 &amp; DPDP Rules 2025:</strong> Consent, data export, account/case
        deletion, and retention controls are being engineered to align with phased Indian
        data-protection obligations (including user-facing obligations scheduled for 13 May 2027),
        subject to qualified legal review before public launch.
      </p>
    </article>
  );
}
