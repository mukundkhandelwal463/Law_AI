export function TermsPage() {
  return (
    <article className="max-w-3xl space-y-6 rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
      <h1 className="font-serif text-3xl font-semibold text-navy-900">
        Legal Notice &amp; Platform Limitations
      </h1>
      <p className="text-sm leading-relaxed text-slate-700">
        BharatLaw AI is a legal research and case-preparation support tool. It does{" "}
        <strong>not</strong> provide legal advice, does <strong>not</strong> create an
        advocate-client relationship, and does <strong>not</strong> guarantee judicial outcomes.
      </p>
      <p className="text-sm leading-relaxed text-slate-700">
        Every substantive claim generated in future research phases must cite a verified stored
        source passage. Similarity analysis and qualitative case assessments never represent a
        percentage chance of winning. Always verify critical legal deadlines, statutory versions, and
        court strategies with a qualified advocate.
      </p>
    </article>
  );
}
