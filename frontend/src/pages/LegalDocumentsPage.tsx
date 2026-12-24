import { FormEvent, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  BookMarked,
  BookOpen,
  ExternalLink,
  FileText,
  Gavel,
  HardDrive,
  Library,
  Search,
} from "lucide-react";
import { Link } from "react-router-dom";
import { DocumentType, searchApprovedDocuments } from "../lib/api";

const LOCAL_TABS: Array<{
  id: DocumentType | "";
  label: string;
  icon: typeof Library;
  browsePath?: string;
  browseLabel?: string;
}> = [
  { id: "", label: "All Local", icon: Library },
  { id: "constitution", label: "Constitution", icon: BookMarked, browsePath: "/constitution", browseLabel: "Structured view" },
  { id: "legislation", label: "Acts & Codes", icon: FileText, browsePath: "/legislation", browseLabel: "Structured view" },
  { id: "judgment", label: "Judgments", icon: Gavel, browsePath: "/judgments", browseLabel: "Structured view" },
  { id: "commentary", label: "Reports & Books", icon: BookOpen, browsePath: "/books", browseLabel: "Book licences" },
];

export function LegalDocumentsPage() {
  const [queryInput, setQueryInput] = useState("");
  const [activeQuery, setActiveQuery] = useState("");
  const [docType, setDocType] = useState<DocumentType | "">("");
  const [page, setPage] = useState(1);

  const docsQuery = useQuery({
    queryKey: ["legalDocuments", activeQuery, docType, page],
    queryFn: () => searchApprovedDocuments({ q: activeQuery, doc_type: docType, page }),
  });

  function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPage(1);
    setActiveQuery(queryInput);
  }

  const activeTabMeta = LOCAL_TABS.find((t) => t.id === docType);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-950/40 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300">
            <HardDrive className="h-3 w-3" aria-hidden="true" />
            Local Offline Library
          </div>
          <h1 className="mt-2 font-serif text-2xl font-semibold tracking-tight text-[var(--text-primary)] sm:text-3xl">
            Indian Legal Library
          </h1>
          <p className="mt-1 text-xs text-[var(--text-secondary)]">
            Browse verified Constitution, Central Acts, Supreme Court judgments, and reference reports stored locally on this machine.
          </p>
        </div>

        {activeTabMeta?.browsePath && (
          <Link
            to={activeTabMeta.browsePath}
            className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs text-gold-300 transition hover:bg-[var(--bg-surface-hover)]"
          >
            {activeTabMeta.browseLabel} →
          </Link>
        )}
      </div>

      {/* Inline 4-Section Local Tabs */}
      <div className="flex flex-wrap gap-2">
        {LOCAL_TABS.map((tab) => {
          const Icon = tab.icon;
          const active = docType === tab.id;
          return (
            <button
              key={tab.label}
              type="button"
              onClick={() => {
                setDocType(tab.id);
                setPage(1);
              }}
              className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-xs font-medium transition ${
                active
                  ? "border-gold-500/50 bg-gold-500/15 text-gold-300"
                  : "border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)]"
              }`}
            >
              <Icon className="h-3.5 w-3.5" aria-hidden="true" />
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* Search Bar */}
      <form
        onSubmit={handleSearch}
        className="flex flex-wrap gap-2 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3"
      >
        <input
          type="search"
          aria-label="Search approved legal documents"
          value={queryInput}
          onChange={(e) => setQueryInput(e.target.value)}
          placeholder="Search local Constitution, BNS, BNSS, BSA, Acts, SC judgments, or Law Commission reports…"
          className="min-w-[240px] flex-1 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3.5 py-2 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-gold-500/50 focus:outline-none"
        />
        <button
          type="submit"
          className="inline-flex items-center gap-1.5 rounded-xl bg-gold-500 px-4 py-2 text-xs font-semibold text-navy-950 transition hover:bg-gold-400"
        >
          <Search className="h-3.5 w-3.5" aria-hidden="true" />
          Search
        </button>
      </form>

      {docsQuery.isLoading && (
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 text-xs text-[var(--text-secondary)]">
          Loading local documents…
        </div>
      )}
      {docsQuery.isError && (
        <div
          role="alert"
          className="rounded-xl border border-rose-500/40 bg-rose-950/30 p-6 text-xs text-rose-200"
        >
          Could not load local documents. Confirm backend is running.
        </div>
      )}

      {docsQuery.data && (
        <div className="space-y-3">
          <p className="text-[11px] text-[var(--text-muted)]">
            Showing {docsQuery.data.items.length} of {docsQuery.data.total} verified local document(s)
          </p>

          {docsQuery.data.items.length === 0 ? (
            <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-8 text-center text-xs text-[var(--text-muted)]">
              No local documents match this filter yet.
            </div>
          ) : (
            <div className="space-y-2.5">
              {docsQuery.data.items.map((doc) => (
                <article
                  key={doc.id}
                  className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 transition hover:border-gold-500/35"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-sm font-semibold text-[var(--text-primary)]">{doc.title}</h2>
                    <div className="flex gap-1.5 text-[10px]">
                      <span
                        className={`rounded-full px-2 py-0.5 font-semibold ${
                          doc.authority_level === "primary"
                            ? "bg-emerald-950/70 text-emerald-300 ring-1 ring-emerald-500/30"
                            : "bg-amber-950/70 text-amber-200 ring-1 ring-amber-500/30"
                        }`}
                      >
                        {doc.authority_level === "primary" ? "Primary Law" : "Secondary"}
                      </span>
                      <span className="rounded-full bg-[var(--bg-canvas)] px-2 py-0.5 capitalize text-[var(--text-secondary)]">
                        {doc.doc_type}
                      </span>
                    </div>
                  </div>
                  <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--text-muted)]">
                    <span>
                      Language: {doc.language.toUpperCase()} · v{doc.version}
                    </span>
                    <div className="flex items-center gap-3">
                      <Link
                        to={`/assistant?q=${encodeURIComponent(`Explain key provisions of ${doc.title}`)}`}
                        className="text-gold-400 hover:underline"
                      >
                        Ask in New chat →
                      </Link>
                      {doc.source_url && (
                        <a
                          href={doc.source_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-sky-400 hover:underline"
                        >
                          Official Source <ExternalLink className="h-3 w-3" aria-hidden="true" />
                        </a>
                      )}
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}

          {docsQuery.data.total > docsQuery.data.page_size && (
            <div className="flex items-center justify-between pt-2 text-xs text-[var(--text-secondary)]">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 disabled:opacity-40"
              >
                Previous
              </button>
              <span>Page {page}</span>
              <button
                type="button"
                disabled={page * docsQuery.data.page_size >= docsQuery.data.total}
                onClick={() => setPage((p) => p + 1)}
                className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
