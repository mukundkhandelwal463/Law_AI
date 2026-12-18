import { FormEvent, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BookPlus, FileUp, ShieldAlert, ShieldCheck } from "lucide-react";
import { Link, Navigate } from "react-router-dom";
import {
  adminCreateBook,
  adminIngestEditionContent,
  adminPublishEdition,
  adminUploadEditionLicence,
  ApiClientError,
  fetchBooksCatalog,
} from "../lib/api";
import { useAuth } from "../lib/useAuth";

export function AdminBooksPage() {
  const { user, isLoading, isAdminPanelUser } = useAuth();
  const queryClient = useQueryClient();

  const [title, setTitle] = useState("");
  const [authorsCsv, setAuthorsCsv] = useState("");
  const [publisher, setPublisher] = useState("");
  const [isbn, setIsbn] = useState("");
  const [subject, setSubject] = useState("constitutional_law");
  const [editionLabel, setEditionLabel] = useState("1st Edition");
  const [pubYear, setPubYear] = useState(2024);

  const [selectedEditionId, setSelectedEditionId] = useState("");
  const [licenceType, setLicenceType] = useState("publisher_licence");
  const [holderName, setHolderName] = useState("");
  const [proofFile, setProofFile] = useState<File | null>(null);
  const [rawChapterText, setRawChapterText] = useState("");
  const [bookFile, setBookFile] = useState<File | null>(null);

  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const booksQuery = useQuery({
    queryKey: ["adminBooksCatalog"],
    queryFn: () => fetchBooksCatalog({ page: 1, page_size: 50 }),
    enabled: Boolean(isAdminPanelUser),
  });

  if (isLoading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
        Verifying reviewer/admin permissions...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  if (!isAdminPanelUser) {
    return (
      <div role="alert" className="mx-auto max-w-xl rounded-2xl border border-red-200 bg-red-50 p-8 text-red-950">
        <div className="flex items-center gap-3">
          <ShieldAlert className="h-6 w-6 text-red-700" aria-hidden="true" />
          <h1 className="font-serif text-xl font-semibold">403 — Access Denied</h1>
        </div>
        <p className="mt-2 text-sm">Only authorized reviewers or admins can manage legal books.</p>
      </div>
    );
  }

  async function refreshCatalog() {
    await queryClient.invalidateQueries({ queryKey: ["adminBooksCatalog"] });
  }

  async function handleCreateBook(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const authors = authorsCsv
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const res = await adminCreateBook({
        title,
        authors,
        publisher: publisher || undefined,
        isbn: isbn || undefined,
        subject_category: subject,
        edition_label: editionLabel,
        publication_year: Number(pubYear),
      });
      setSelectedEditionId(res.edition.id);
      setStatusMsg(
        `Registered "${res.book.title}" as metadata_only (Edition ID: ${res.edition.id}). Upload copyright proof before ingestion.`
      );
      setTitle("");
      setAuthorsCsv("");
      await refreshCatalog();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Failed to register book.");
    }
  }

  async function handleUploadLicence(e: FormEvent) {
    e.preventDefault();
    if (!selectedEditionId) return;
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const form = new FormData();
      form.append("licence_type", licenceType);
      form.append("holder_name", holderName);
      form.append("approved_for_ingestion", "true");
      if (proofFile) form.append("proof_file", proofFile);
      const lic = await adminUploadEditionLicence(selectedEditionId, form);
      setStatusMsg(
        `Licence recorded (${lic.licence_type}; approved=${String(lic.approved_for_ingestion)}).`
      );
      await refreshCatalog();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Licence upload failed.");
    }
  }

  async function handleIngestChapters(publishNow: boolean) {
    if (!selectedEditionId) return;
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const form = new FormData();
      if (rawChapterText.trim()) form.append("raw_text", rawChapterText);
      form.append("publish_immediately", String(publishNow));
      if (bookFile) form.append("file", bookFile);
      const res = await adminIngestEditionContent(selectedEditionId, form);
      setStatusMsg(
        `Edition ingested (${res.edition.chapters_count} chapters, ${res.chunks_indexed} indexed chunks, status: ${res.edition.ingest_status}).`
      );
      await refreshCatalog();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Book ingestion blocked or failed.");
    }
  }

  async function handlePublishEdition(editionId: string) {
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await adminPublishEdition(editionId);
      setStatusMsg(
        `Published edition (${res.edition.chapters_count} chapters indexed into ${res.chunks_indexed} secondary RAG chunks).`
      );
      await refreshCatalog();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Publish failed.");
    }
  }

  const allEditions =
    booksQuery.data?.items.flatMap((b) =>
      b.editions.map((ed) => ({ bookTitle: b.title, edition: ed }))
    ) ?? [];

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-navy-800 bg-navy-900 p-6 text-white">
        <div>
          <Link to="/admin" className="text-xs text-gold-400 hover:underline">
            &larr; Back to Admin Control Centre
          </Link>
          <h1 className="mt-1 font-serif text-2xl font-semibold">
            Admin Legal Book &amp; Licence Governance
          </h1>
          <p className="mt-1 text-xs text-slate-300">
            Books are locked as secondary authority and strictly blocked from full-text ingestion
            unless copyright permission or open-licence confirmation is verified.
          </p>
        </div>
      </div>

      {errorMsg && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900">
          {errorMsg}
        </div>
      )}
      {statusMsg && (
        <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
          {statusMsg}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <form
          onSubmit={(e) => void handleCreateBook(e)}
          className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
        >
          <h2 className="flex items-center gap-2 font-serif text-lg font-semibold text-navy-900">
            <BookPlus className="h-5 w-5 text-navy-800" aria-hidden="true" />
            1. Register Book Metadata (Metadata Only Default)
          </h2>

          <input
            type="text"
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Book title (e.g., Indian Constitutional Law Commentary)"
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            type="text"
            required
            value={authorsCsv}
            onChange={(e) => setAuthorsCsv(e.target.value)}
            placeholder="Authors comma-separated"
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <div className="grid gap-3 sm:grid-cols-2">
            <input
              type="text"
              value={publisher}
              onChange={(e) => setPublisher(e.target.value)}
              placeholder="Publisher"
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="text"
              value={isbn}
              onChange={(e) => setIsbn(e.target.value)}
              placeholder="ISBN (optional)"
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <select
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs"
            >
              <option value="constitutional_law">Constitutional Law</option>
              <option value="criminal_law">Criminal Law</option>
              <option value="civil_law">Civil Law</option>
              <option value="evidence_law">Evidence Law</option>
              <option value="corporate_law">Corporate Law</option>
              <option value="legal_commentary">Legal Commentary</option>
            </select>
            <input
              type="text"
              required
              value={editionLabel}
              onChange={(e) => setEditionLabel(e.target.value)}
              placeholder="Edition"
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
            <input
              type="number"
              required
              value={pubYear}
              onChange={(e) => setPubYear(Number(e.target.value))}
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
          <button
            type="submit"
            className="rounded-lg bg-navy-900 px-4 py-2 text-xs font-semibold text-gold-400 hover:bg-navy-800"
          >
            Register Metadata-Only Edition
          </button>
        </form>

        <form
          onSubmit={(e) => void handleUploadLicence(e)}
          className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
        >
          <h2 className="flex items-center gap-2 font-serif text-lg font-semibold text-navy-900">
            <ShieldCheck className="h-5 w-5 text-navy-800" aria-hidden="true" />
            2. Upload Licence / Permission Proof
          </h2>

          <select
            required
            value={selectedEditionId}
            onChange={(e) => setSelectedEditionId(e.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
          >
            <option value="">Select Target Book Edition</option>
            {allEditions.map(({ bookTitle, edition }) => (
              <option key={edition.id} value={edition.id}>
                {bookTitle} — {edition.edition_label} ({edition.ingest_status})
              </option>
            ))}
          </select>

          <div className="grid gap-3 sm:grid-cols-2">
            <select
              value={licenceType}
              onChange={(e) => setLicenceType(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
            >
              <option value="publisher_licence">Publisher Licence (Proof Required)</option>
              <option value="author_permission">Author Permission (Proof Required)</option>
              <option value="open_access_cc">Open Access CC</option>
              <option value="public_domain">Public Domain</option>
              <option value="restricted_metadata_only">Restricted (Metadata Only)</option>
            </select>
            <input
              type="text"
              required
              value={holderName}
              onChange={(e) => setHolderName(e.target.value)}
              placeholder="Copyright holder / publisher name"
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>

          <input
            type="file"
            accept=".pdf,.docx,.txt"
            onChange={(e) => setProofFile(e.target.files?.[0] ?? null)}
            className="block w-full text-xs text-slate-600"
          />

          <button
            type="submit"
            className="rounded-lg bg-navy-900 px-4 py-2 text-xs font-semibold text-gold-400 hover:bg-navy-800"
          >
            Save Permission &amp; Unlock Edition
          </button>
        </form>
      </div>

      <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="flex items-center gap-2 font-serif text-lg font-semibold text-navy-900">
          <FileUp className="h-5 w-5 text-navy-800" aria-hidden="true" />
          3. Ingest Chapters &amp; Publish (Strictly Gated by Step 2 Licence)
        </h2>

        <textarea
          rows={5}
          value={rawChapterText}
          onChange={(e) => setRawChapterText(e.target.value)}
          placeholder="[Page 1]&#10;Chapter 1: Constitutional Interpretation&#10;..."
          className="w-full rounded-lg border border-slate-300 p-3 font-mono text-xs"
        />

        <div className="flex flex-wrap items-center gap-3">
          <input
            type="file"
            accept=".pdf,.docx,.txt"
            onChange={(e) => setBookFile(e.target.files?.[0] ?? null)}
            className="text-xs text-slate-600"
          />
          <button
            type="button"
            disabled={!selectedEditionId}
            onClick={() => void handleIngestChapters(false)}
            className="rounded-lg border border-navy-800 px-4 py-2 text-xs font-semibold text-navy-900 hover:bg-slate-50 disabled:opacity-50"
          >
            Extract Chapters for Review
          </button>
          <button
            type="button"
            disabled={!selectedEditionId}
            onClick={() => void handleIngestChapters(true)}
            className="rounded-lg bg-emerald-700 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
          >
            Extract &amp; Publish to Secondary RAG
          </button>
        </div>

        <div className="overflow-x-auto pt-4">
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
            <thead>
              <tr className="uppercase text-slate-500">
                <th className="py-2 pr-3">Book &amp; Edition</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2 pr-3">Licence</th>
                <th className="py-2">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {allEditions.map(({ bookTitle, edition }) => (
                <tr key={edition.id}>
                  <td className="py-2 pr-3 font-medium text-navy-900">
                    {bookTitle} ({edition.edition_label}, {edition.publication_year})
                  </td>
                  <td className="py-2 pr-3 font-mono">{edition.ingest_status}</td>
                  <td className="py-2 pr-3">
                    {edition.licences[0]
                      ? `${edition.licences[0].licence_type} (approved=${String(edition.licences[0].approved_for_ingestion)})`
                      : "None (Blocked)"}
                  </td>
                  <td className="py-2">
                    <button
                      type="button"
                      onClick={() => void handlePublishEdition(edition.id)}
                      className="rounded border border-navy-300 px-2.5 py-1 text-[11px] font-semibold text-navy-900 hover:bg-slate-50"
                    >
                      Publish &amp; Reindex
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
