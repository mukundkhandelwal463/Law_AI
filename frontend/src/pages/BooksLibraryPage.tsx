import { FormEvent, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, BookOpen, FileText, Lock, Search, ShieldCheck } from "lucide-react";
import {
  ApiClientError,
  fetchAcademicPublications,
  fetchBookDetail,
  fetchBooksCatalog,
  LegalSearchResponse,
  searchBooksLibrary,
} from "../lib/api";

const SUBJECT_OPTIONS = [
  { value: "", label: "All Subjects" },
  { value: "constitutional_law", label: "Constitutional Law" },
  { value: "criminal_law", label: "Criminal Law (BNS / BNSS / BSA)" },
  { value: "civil_law", label: "Civil Law" },
  { value: "evidence_law", label: "Evidence Law" },
  { value: "corporate_law", label: "Corporate & Insolvency" },
  { value: "family_law", label: "Family Law" },
  { value: "administrative_law", label: "Administrative Law" },
  { value: "jurisprudence", label: "Jurisprudence" },
  { value: "legal_commentary", label: "Legal Commentaries" },
  { value: "case_law_book", label: "Case Law Books" },
  { value: "academic_research", label: "Academic Research" },
];

export function BooksLibraryPage() {
  const [subject, setSubject] = useState("");
  const [catalogQuery, setCatalogQuery] = useState("");
  const [selectedBookId, setSelectedBookId] = useState<string | null>(null);
  const [passageQuery, setPassageQuery] = useState("");
  const [searchResult, setSearchResult] = useState<LegalSearchResponse | null>(null);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [isSearching, setIsSearching] = useState(false);

  const booksQuery = useQuery({
    queryKey: ["booksCatalog", subject, catalogQuery],
    queryFn: () =>
      fetchBooksCatalog({
        subject_category: subject || undefined,
        query: catalogQuery.trim() || undefined,
      }),
  });

  const academicQuery = useQuery({
    queryKey: ["academicPublications", subject],
    queryFn: () => fetchAcademicPublications(subject || undefined),
  });

  const detailQuery = useQuery({
    queryKey: ["bookDetail", selectedBookId],
    queryFn: () => fetchBookDetail(selectedBookId ?? ""),
    enabled: Boolean(selectedBookId),
  });

  async function handlePassageSearch(e: FormEvent) {
    e.preventDefault();
    if (!passageQuery.trim()) return;
    setIsSearching(true);
    setSearchError(null);
    try {
      const res = await searchBooksLibrary({ query: passageQuery.trim(), top_k: 10 });
      setSearchResult(res);
    } catch (err) {
      setSearchError(err instanceof ApiClientError ? err.message : "Book search failed.");
    } finally {
      setIsSearching(false);
    }
  }

  return (
    <div className="space-y-8">
      <div className="rounded-2xl border border-amber-300 bg-amber-50 p-5 text-amber-950">
        <div className="flex items-start gap-3">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-800" aria-hidden="true" />
          <div className="text-xs leading-relaxed">
            <p className="font-semibold uppercase tracking-wide text-amber-900">
              Secondary Legal Authority Notice
            </p>
            <p className="mt-1">
              Books, legal commentaries, and academic research papers are{" "}
              <strong>supplementary secondary explanations only</strong>. Older editions may
              predate statutory amendments (such as BNS/BNSS/BSA 2023). Primary legislation and
              binding court judgments always supersede commentary text. Restricted works without
              uploaded copyright permission remain catalogued as metadata-only.
            </p>
          </div>
        </div>
      </div>

      <section className="rounded-2xl border border-navy-800 bg-navy-900 p-6 text-white shadow-sm">
        <p className="text-xs uppercase tracking-wider text-gold-400">
          Phase 7 · Legal Books &amp; Academic Knowledge Library
        </p>
        <h1 className="mt-1 font-serif text-2xl font-semibold">
          Licensed Legal Textbooks, Commentaries &amp; Research Papers
        </h1>

        <form onSubmit={(e) => void handlePassageSearch(e)} className="mt-5 flex flex-col gap-3 sm:flex-row">
          <label htmlFor="books-passage-query" className="sr-only">
            Search published book passages
          </label>
          <input
            id="books-passage-query"
            type="text"
            value={passageQuery}
            onChange={(e) => setPassageQuery(e.target.value)}
            placeholder="Search chapters and commentary passages inside licensed published books..."
            className="flex-1 rounded-lg border border-navy-700 bg-navy-950 px-4 py-2 text-sm text-white placeholder:text-slate-400"
          />
          <button
            type="submit"
            disabled={isSearching}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-gold-500 px-5 py-2 text-sm font-semibold text-navy-950 hover:bg-gold-400 disabled:opacity-60"
          >
            <Search className="h-4 w-4" aria-hidden="true" />
            {isSearching ? "Searching..." : "Search Secondary Books"}
          </button>
        </form>
      </section>

      {searchError && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900">
          {searchError}
        </div>
      )}

      {searchResult && (
        <section className="space-y-3 rounded-xl border border-amber-200 bg-white p-5 shadow-sm">
          <h2 className="font-serif text-lg font-semibold text-navy-900">
            Published Secondary Passage Matches ({searchResult.hits.length})
          </h2>
          {searchResult.hits.length === 0 ? (
            <p className="text-sm text-slate-600">
              No published secondary passages matched (restricted metadata-only works are excluded).
            </p>
          ) : (
            <div className="space-y-3">
              {searchResult.hits.map((hit) => (
                <article
                  key={hit.chunk_id}
                  className="rounded-lg border border-amber-200 bg-amber-50/40 p-4 text-sm"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="rounded-full bg-amber-200 px-2 py-0.5 font-semibold uppercase text-amber-950">
                      Secondary Commentary · {hit.source_type}
                    </span>
                    <span className="font-mono text-slate-600">
                      {hit.page_from !== null ? `pp. ${hit.page_from}–${hit.page_to}` : "Paged"}
                    </span>
                  </div>
                  <h3 className="mt-1 font-serif font-semibold text-navy-900">{hit.title}</h3>
                  <p className="text-xs text-slate-500">{hit.heading_path}</p>
                  <p className="mt-2 whitespace-pre-wrap text-slate-800">{hit.text}</p>
                </article>
              ))}
            </div>
          )}
        </section>
      )}

      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-serif text-xl font-semibold text-navy-900">
            Book &amp; Commentary Catalog
          </h2>
          <div className="flex flex-wrap gap-3">
            <label htmlFor="book-subject-filter" className="sr-only">
              Filter by subject category
            </label>
            <select
              id="book-subject-filter"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
            >
              {SUBJECT_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            <input
              type="search"
              aria-label="Filter book titles"
              value={catalogQuery}
              onChange={(e) => setCatalogQuery(e.target.value)}
              placeholder="Filter title or publisher..."
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
            />
          </div>
        </div>

        {booksQuery.data && booksQuery.data.items.length === 0 && (
          <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
            No legal books or commentaries catalogued for this filter yet.
          </div>
        )}

        <div className="grid gap-4 md:grid-cols-2">
          {booksQuery.data?.items.map((book) => {
            const latestEd = book.editions[0];
            const isPublished = book.status === "published" || book.status === "approved";
            return (
              <article
                key={book.id}
                className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
              >
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="rounded-full bg-amber-100 px-2.5 py-0.5 font-semibold uppercase text-amber-950">
                      Secondary · {book.subject_category}
                    </span>
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-semibold ${
                        isPublished
                          ? "bg-emerald-100 text-emerald-900"
                          : "bg-slate-100 text-slate-700"
                      }`}
                    >
                      {isPublished ? (
                        <>
                          <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                          Published &amp; Indexed
                        </>
                      ) : (
                        <>
                          <Lock className="h-3.5 w-3.5" aria-hidden="true" />
                          Metadata Only (Licence Required)
                        </>
                      )}
                    </span>
                  </div>

                  <h3 className="mt-2 font-serif text-lg font-semibold text-navy-900">
                    {book.title}
                  </h3>
                  <p className="text-xs text-slate-600">
                    By {book.authors.join(", ")}
                    {book.publisher ? ` · ${book.publisher}` : ""}
                    {book.isbn ? ` · ISBN ${book.isbn}` : ""}
                  </p>

                  {latestEd && (
                    <div className="mt-3 rounded-lg bg-slate-50 p-3 text-xs text-slate-700">
                      <p>
                        <strong>Edition:</strong> {latestEd.edition_label} (
                        {latestEd.publication_year})
                        {latestEd.last_verified_date
                          ? ` · Verified ${latestEd.last_verified_date}`
                          : ""}
                      </p>
                      <p className="mt-0.5">
                        <strong>Licence Status:</strong>{" "}
                        {latestEd.licences[0]
                          ? `${latestEd.licences[0].licence_type} (${latestEd.licences[0].holder_name})`
                          : "Restricted — bibliographic record only"}
                      </p>
                    </div>
                  )}
                </div>

                <div className="mt-4 flex justify-end">
                  <button
                    type="button"
                    onClick={() =>
                      setSelectedBookId((prev) => (prev === book.id ? null : book.id))
                    }
                    className="inline-flex items-center gap-1.5 text-xs font-semibold text-navy-900 hover:underline"
                  >
                    <BookOpen className="h-4 w-4" aria-hidden="true" />
                    {selectedBookId === book.id ? "Hide Chapters" : "Inspect Edition & Chapters"}
                  </button>
                </div>
              </article>
            );
          })}
        </div>

        {detailQuery.data && (
          <div className="rounded-xl border border-navy-200 bg-white p-6 shadow-sm">
            <h3 className="font-serif text-lg font-semibold text-navy-900">
              {detailQuery.data.book.title} — Edition &amp; Chapter Breakdown
            </h3>
            {detailQuery.data.published_chapters.length === 0 ? (
              <p className="mt-2 text-sm text-slate-600">
                Full chapter text is unavailable: this work is stored strictly as bibliographic
                metadata pending copyright permission or open-licence verification.
              </p>
            ) : (
              <div className="mt-4 space-y-3">
                {detailQuery.data.published_chapters.map((ch) => (
                  <div key={ch.id} className="rounded-lg border border-slate-200 p-4 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2 font-semibold text-navy-900">
                      <span>
                        Chapter {ch.chapter_number}: {ch.chapter_title}
                      </span>
                      <span className="font-mono text-slate-500">
                        {ch.page_from !== null ? `Pages ${ch.page_from}–${ch.page_to}` : "Paged"}
                      </span>
                    </div>
                    <p className="mt-2 whitespace-pre-wrap text-slate-700">{ch.text}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </section>

      <section className="space-y-4">
        <h2 className="font-serif text-xl font-semibold text-navy-900">
          Academic Journals &amp; Research Papers
        </h2>
        <div className="grid gap-4 md:grid-cols-2">
          {academicQuery.data?.items.map((pub) => (
            <article
              key={pub.id}
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm text-xs"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-2 py-0.5 font-semibold uppercase text-amber-950">
                  <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                  Academic · Secondary
                </span>
                <span className="font-mono text-slate-600">{pub.status}</span>
              </div>
              <h3 className="mt-2 font-serif text-base font-semibold text-navy-900">{pub.title}</h3>
              <p className="mt-1 text-slate-600">
                {pub.authors.join(", ")} · {pub.journal_or_venue} ({pub.publication_year})
              </p>
              <p className="mt-1 text-slate-500">Licence: {pub.licence_type}</p>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
