import { Scale } from "lucide-react";

export function TermsPage() {
  return (
    <article className="space-y-5">
      <div>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-gold-500/35 bg-gold-500/10 px-3 py-1 text-[11px] font-medium text-gold-300">
          <Scale className="h-3.5 w-3.5" aria-hidden="true" />
          Legal Notice &amp; Usage Policy
        </span>
        <h1 className="mt-2 font-serif text-2xl font-semibold text-[var(--text-primary)] sm:text-3xl">
          Terms of Use &amp; Responsible Legal Research
        </h1>
      </div>

      <div className="space-y-4 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 text-xs leading-relaxed text-[var(--text-secondary)] sm:text-sm">
        <p>
          <strong className="text-[var(--text-primary)]">Research Aid Only — Not Legal Advice:</strong>{" "}
          BharatLaw AI helps individuals, law students, advocates, and corporate legal teams organize
          facts, locate official laws, compare court precedents, and prepare checklists. It does{" "}
          <strong>not</strong> provide formal legal advice or create an advocate-client relationship.
        </p>
        <p>
          <strong className="text-[var(--text-primary)]">Honest Case-Strength Policy:</strong>{" "}
          Language models never fabricate numeric <em>&ldquo;% chance of winning&rdquo;</em>{" "}
          predictions. Assessments reflect verified statutory rules, documented gaps, and both
          favourable and adverse precedents so decisions stay transparent.
        </p>
        <p>
          <strong className="text-[var(--text-primary)]">Copyright &amp; Data Licensing:</strong>{" "}
          Primary Indian statutes and public court archives (e.g., AWS Open Data SC/HC archives, CC
          BY 4.0) are indexed with attribution. Commercial books and paid legal databases may only
          be added by users or organizations holding valid written permission or an open licence.
        </p>
        <p>
          <strong className="text-[var(--text-primary)]">Verify Before Filing:</strong> Always
          cross-check sections, effective dates (such as the 1 July 2024 IPC/CrPC/IEA to
          BNS/BNSS/BSA transition), limitation deadlines, and official PDFs with a qualified
          advocate before submitting any filing to a court or tribunal.
        </p>
      </div>
    </article>
  );
}
