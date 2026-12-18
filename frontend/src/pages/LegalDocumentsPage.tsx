import { FormEvent, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { DocumentType, searchApprovedDocuments } from "../lib/api";

export function LegalDocumentsPage() {
  const [queryInput, setQueryInput] = useState("");
  const [activeQuery, setActiveQuery] = useState("");
  const [docType, setDocType] = useState<DocumentType | "">("");

  const docsQuery = useQuery({
    queryKey: ["legalDocuments", activeQuery, docType],
    queryFn: () => searchApprovedDocuments({ q: activeQuery, doc_type: docType, page: 1 }),
  });

  function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setActiveQuery(queryInput);
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-3xl font-semibold text-navy-900">
          Verified Legal Corpus Library
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Displays only administrator-approved and published records. Primary authorities are
          labeled separately from secondary commentary.
        </p>
      </div>

      <form onSubmit={handleSearch} className="flex flex-wrap gap-3 rounded-xl border border-slate-200 bg-white p-4">
        <input
          type="search"
          aria-label="Search approved legal documents"
          value={queryInput}
          onChange={(e) => setQueryInput(e.target.value)}
          placeholder="Search approved titles or legal text..."
          className="min-w-[240px] flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
        <select
          aria-label="Filter by document type"
          value={docType}
          onChange={(e) => setDocType(e.target.value as DocumentType | "")}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">All Document Types</option>
          <option value="constitution">Constitution</option>
          <option value="legislation">Legislation / Acts</option>
          <option value="judgment">Judgments</option>
          <option value="notification">Gazette Notifications</option>
          <option value="book">Books (Secondary)</option>
          <option value="commentary">Commentaries (Secondary)</option>
        </select>
        <button
          type="submit"
          className="inline-flex items-center gap-2 rounded-lg bg-navy-900 px-4 py-2 text-sm font-semibold text-white hover:bg-navy-800"
        >
          <Search className="h-4 w-4" aria-hidden="true" />
          Search
        </button>
      </form>

      {docsQuery.isLoading && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
          Searching verified corpus...
        </div>
      )}
      {docsQuery.isError && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-900">
          Failed to search legal documents.
        </div>
      )}

      {docsQuery.data && (
        <div className="space-y-3">
          {docsQuery.data.items.length === 0 ? (
            <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
              No approved documents match your query yet.
            </div>
          ) : (
            docsQuery.data.items.map((doc) => (
              <article key={doc.id} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="font-serif text-lg font-semibold text-navy-900">{doc.title}</h2>
                  <div className="flex gap-2 text-xs">
                    <span
                      className={`rounded-full px-2.5 py-0.5 font-semibold ${
                        doc.authority_level === "primary"
                          ? "bg-navy-900 text-gold-400"
                          : "bg-amber-100 text-amber-900"
                      }`}
                    >
                      {doc.authority_level === "primary" ? "Primary Authority" : "Secondary Source"}
                    </span>
                    <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 font-medium text-emerald-800">
                      {doc.status} · v{doc.version}
                    </span>
                  </div>
                </div>
                <p className="mt-2 text-xs text-slate-600">
                  Type: {doc.doc_type} · Language: {doc.language} · SHA-256:{" "}
                  <code className="font-mono">{doc.sha256.slice(0, 12)}…</code>
                </p>
                {doc.source_url && (
                  <p className="mt-1 text-xs text-slate-500">Official Reference: {doc.source_url}</p>
                )}
              </article>
            ))
          )}
        </div>
      )}
    </div>
  );
}
