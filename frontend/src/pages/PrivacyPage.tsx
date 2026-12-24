import { Building2, Shield, UserCheck } from "lucide-react";

export function PrivacyPage() {
  return (
    <article className="space-y-5">
      <div>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-950/40 px-3 py-1 text-[11px] font-medium text-emerald-300">
          <Shield className="h-3.5 w-3.5" aria-hidden="true" />
          Data Privacy &amp; Confidentiality
        </span>
        <h1 className="mt-2 font-serif text-2xl font-semibold text-[var(--text-primary)] sm:text-3xl">
          Privacy, Local Ownership &amp; DPDP Act Compliance
        </h1>
        <p className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">
          Designed for strict advocate-client confidentiality across both individual laptops and
          company / law-firm deployments.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
            <UserCheck className="h-4 w-4 text-gold-400" aria-hidden="true" />
            For Individual Users &amp; Advocates
          </h2>
          <ul className="mt-3 space-y-2 text-xs leading-relaxed text-[var(--text-secondary)]">
            <li>
              <strong className="text-[var(--text-primary)]">Offline Laptop Mode:</strong> All user
              accounts, chats, uploaded FIRs/PDFs, and generated briefs stay strictly on your own
              device using local storage and RAM.
            </li>
            <li>
              <strong className="text-[var(--text-primary)]">Never Used for Training:</strong> Your
              private case documents and chat logs are never shared with other users and never used
              to train AI models.
            </li>
            <li>
              <strong className="text-[var(--text-primary)]">Full Control:</strong> Rename, reorder,
              export, or permanently delete your chat threads and case workspaces at any time.
            </li>
          </ul>
        </section>

        <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
            <Building2 className="h-4 w-4 text-emerald-400" aria-hidden="true" />
            For Law Firms &amp; Companies
          </h2>
          <ul className="mt-3 space-y-2 text-xs leading-relaxed text-[var(--text-secondary)]">
            <li>
              <strong className="text-[var(--text-primary)]">Strict Workspace Isolation:</strong>{" "}
              Every matter, attachment, and report is scoped per account ID, and administrative
              library curation never grants access to private client matters.
            </li>
            <li>
              <strong className="text-[var(--text-primary)]">Self-Hosted Boundary:</strong> Online
              deployments run exclusively on operator-controlled infrastructure with zero hidden
              third-party commercial LLM API calls.
            </li>
            <li>
              <strong className="text-[var(--text-primary)]">Audit &amp; DPDP Readiness:</strong>{" "}
              Built around India&apos;s Digital Personal Data Protection Act, 2023 and Rules, 2025
              (audit logging, consent tracking, export, and deletion workflows), subject to legal
              sign-off prior to public production launch.
            </li>
          </ul>
        </section>
      </div>
    </article>
  );
}
