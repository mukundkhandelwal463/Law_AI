import { FormEvent, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { FileUp, ShieldAlert } from "lucide-react";
import { Link, Navigate } from "react-router-dom";
import {
  ApiClientError,
  createAdminSource,
  DocumentType,
  fetchAdminSources,
  fetchIngestionJobs,
  fetchReviewQueue,
  SourceKind,
  uploadAdminDocument,
} from "../lib/api";
import { useAuth } from "../lib/useAuth";

export function AdminIngestionPage() {
  const { user, isLoading, isAdminPanelUser } = useAuth();
  const queryClient = useQueryClient();

  const [sourceName, setSourceName] = useState("");
  const [sourceKind, setSourceKind] = useState<SourceKind>("official");
  const [baseUrl, setBaseUrl] = useState("https://www.indiacode.nic.in/");
  const [licence, setLicence] = useState("Official Public Government Text");
  const [termsNote, setTermsNote] = useState("");
  const [requiresPerm, setRequiresPerm] = useState(false);

  const [selectedSourceId, setSelectedSourceId] = useState("");
  const [docType, setDocType] = useState<DocumentType>("judgment");
  const [title, setTitle] = useState("");
  const [language, setLanguage] = useState("en");
  const [sourceUrl, setSourceUrl] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [queueFilter, setQueueFilter] = useState("pending");

  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  const isFullAdmin = user?.role === "admin" || user?.role === "super_admin";

  const sourcesQuery = useQuery({
    queryKey: ["adminSources"],
    queryFn: () => fetchAdminSources(1, 50),
    enabled: Boolean(isAdminPanelUser),
  });

  const jobsQuery = useQuery({
    queryKey: ["adminIngestionJobs"],
    queryFn: () => fetchIngestionJobs(1, 25),
    enabled: Boolean(isAdminPanelUser),
  });

  const queueQuery = useQuery({
    queryKey: ["adminReviewQueue", queueFilter],
    queryFn: () => fetchReviewQueue(queueFilter, 1, 25),
    enabled: Boolean(isAdminPanelUser),
  });

  if (isLoading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
        Checking permissions...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  if (!isAdminPanelUser) {
    return (
      <div role="alert" className="mx-auto max-w-xl rounded-2xl border border-red-200 bg-red-50 p-8 text-red-950">
        <div className="flex items-center gap-3">
          <ShieldAlert className="h-6 w-6 text-red-700" aria-hidden="true" />
          <h1 className="font-serif text-xl font-semibold">403 — Access Denied</h1>
        </div>
        <p className="mt-2 text-sm">Only authorized reviewers and admins can ingest legal documents.</p>
      </div>
    );
  }

  const effectiveSourceId = selectedSourceId || sourcesQuery.data?.items[0]?.id || "";

  async function handleCreateSource(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setFeedback(null);
    try {
      const created = await createAdminSource({
        name: sourceName,
        source_kind: sourceKind,
        base_url: baseUrl,
        licence,
        terms_note: termsNote.trim() ? termsNote.trim() : undefined,
        requires_permission_record: requiresPerm,
      });
      setSourceName("");
      setSelectedSourceId(created.id);
      setFeedback(`Registered source "${created.name}".`);
      await queryClient.invalidateQueries({ queryKey: ["adminSources"] });
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to register source.");
    }
  }

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedFile) {
      setError("Select a PDF, DOCX, or TXT file before uploading.");
      return;
    }
    if (!effectiveSourceId) {
      setError("Register or select a legal source first.");
      return;
    }

    setError(null);
    setFeedback(null);
    setUploading(true);
    try {
      const formData = new FormData();
      formData.append("file", selectedFile);
      formData.append("source_id", effectiveSourceId);
      formData.append("doc_type", docType);
      formData.append("title", title);
      formData.append("language", language);
      if (sourceUrl.trim()) {
        formData.append("source_url", sourceUrl.trim());
      }
      const res = await uploadAdminDocument(formData);
      setTitle("");
      setSourceUrl("");
      setSelectedFile(null);
      setFeedback(
        `Ingested "${res.document.title}" (status: ${res.document.status}, job: ${res.job.status}).`
      );
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["adminIngestionJobs"] }),
        queryClient.invalidateQueries({ queryKey: ["adminReviewQueue"] }),
      ]);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Document upload failed.");
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-navy-800 bg-navy-900 p-6 text-white">
        <div>
          <p className="text-xs uppercase tracking-wider text-gold-400">Phase 2 · Admin Ingestion</p>
          <h1 className="mt-1 font-serif text-2xl font-semibold">
            Sources, Document Ingestion &amp; Review Queue
          </h1>
          <p className="mt-1 text-sm text-slate-300">
            Unapproved or OCR-flagged documents remain strictly hidden from user search until approved.
          </p>
        </div>
        <Link
          to="/admin"
          className="rounded-lg border border-slate-500 px-4 py-2 text-xs font-medium text-white hover:border-gold-400"
        >
          Back to Admin Governance
        </Link>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900">
          {error}
        </div>
      )}
      {feedback && (
        <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
          {feedback}
        </div>
      )}

      <div className="grid gap-8 lg:grid-cols-2">
        <section aria-labelledby="upload-doc-heading" className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 id="upload-doc-heading" className="flex items-center gap-2 font-serif text-lg font-semibold text-navy-900">
            <FileUp className="h-5 w-5 text-gold-500" aria-hidden="true" />
            Upload Legal Document (PDF / DOCX / TXT)
          </h2>
          <form onSubmit={handleUpload} className="mt-4 space-y-4">
            <div>
              <label htmlFor="ingest-source" className="block text-sm font-medium text-navy-900">
                Legal Source
              </label>
              <select
                id="ingest-source"
                value={effectiveSourceId}
                onChange={(e) => setSelectedSourceId(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                {sourcesQuery.data?.items.map((src) => (
                  <option key={src.id} value={src.id}>
                    {src.name} ({src.source_kind})
                  </option>
                ))}
              </select>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="ingest-type" className="block text-sm font-medium text-navy-900">
                  Document Type
                </label>
                <select
                  id="ingest-type"
                  value={docType}
                  onChange={(e) => setDocType(e.target.value as DocumentType)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="constitution">Constitution (Primary)</option>
                  <option value="legislation">Legislation / Act (Primary)</option>
                  <option value="judgment">Judgment (Primary)</option>
                  <option value="court_order">Court Order (Primary)</option>
                  <option value="notification">Gazette Notification (Primary)</option>
                  <option value="book">Licensed Book (Secondary)</option>
                  <option value="commentary">Commentary (Secondary)</option>
                  <option value="academic_paper">Academic Paper (Secondary)</option>
                </select>
              </div>
              <div>
                <label htmlFor="ingest-lang" className="block text-sm font-medium text-navy-900">
                  Language
                </label>
                <input
                  id="ingest-lang"
                  type="text"
                  value={language}
                  onChange={(e) => setLanguage(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div>
              <label htmlFor="ingest-title" className="block text-sm font-medium text-navy-900">
                Document Title
              </label>
              <input
                id="ingest-title"
                type="text"
                required
                minLength={2}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. Bharatiya Nyaya Sanhita, 2023"
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>

            <div>
              <label htmlFor="ingest-url" className="block text-sm font-medium text-navy-900">
                Official Source URL (Optional)
              </label>
              <input
                id="ingest-url"
                type="url"
                value={sourceUrl}
                onChange={(e) => setSourceUrl(e.target.value)}
                placeholder="https://scr.sci.gov.in/..."
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>

            <div>
              <label htmlFor="ingest-file" className="block text-sm font-medium text-navy-900">
                Document File
              </label>
              <input
                id="ingest-file"
                type="file"
                accept=".pdf,.docx,.txt"
                onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
                className="mt-1 block w-full text-sm text-slate-700"
              />
            </div>

            <button
              type="submit"
              disabled={uploading}
              className="w-full rounded-lg bg-navy-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-navy-800 disabled:opacity-60"
            >
              {uploading ? "Validating & Extracting..." : "Upload & Extract"}
            </button>
          </form>
        </section>

        <section aria-labelledby="source-registry-heading" className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 id="source-registry-heading" className="font-serif text-lg font-semibold text-navy-900">
            Source Registry ({sourcesQuery.data?.total ?? 0})
          </h2>
          {isFullAdmin && (
            <form onSubmit={handleCreateSource} className="mt-4 space-y-3 border-b border-slate-200 pb-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <input
                  type="text"
                  required
                  placeholder="Source Name (e.g. e-SCR)"
                  value={sourceName}
                  onChange={(e) => setSourceName(e.target.value)}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                <select
                  value={sourceKind}
                  onChange={(e) => setSourceKind(e.target.value as SourceKind)}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="official">Official Court / Govt</option>
                  <option value="open_archive">Open Archive (CC BY 4.0)</option>
                  <option value="third_party">Third-Party Portal</option>
                  <option value="licensed_book">Licensed Book Publisher</option>
                </select>
              </div>
              <input
                type="url"
                required
                placeholder="https://..."
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                type="text"
                required
                placeholder="Licence / Terms Summary"
                value={licence}
                onChange={(e) => setLicence(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                type="text"
                placeholder="Terms note (e.g. Never bypass CAPTCHAs)"
                value={termsNote}
                onChange={(e) => setTermsNote(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <label className="flex items-center gap-2 text-xs text-slate-700">
                <input
                  type="checkbox"
                  checked={requiresPerm}
                  onChange={(e) => setRequiresPerm(e.target.checked)}
                />
                Requires written copyright permission record before publication
              </label>
              <button
                type="submit"
                className="rounded-lg border border-navy-800 px-4 py-2 text-xs font-semibold text-navy-900 hover:bg-slate-50"
              >
                Register Source
              </button>
            </form>
          )}
          <div className="mt-4 space-y-2">
            {sourcesQuery.data?.items.map((src) => (
              <div key={src.id} className="rounded-lg border border-slate-100 bg-slate-50 p-3 text-xs">
                <div className="flex items-center justify-between font-semibold text-navy-900">
                  <span>{src.name}</span>
                  <span className="rounded bg-white px-2 py-0.5 text-slate-600">{src.source_kind}</span>
                </div>
                <p className="mt-1 text-slate-600">{src.licence}</p>
              </div>
            ))}
          </div>
        </section>
      </div>

      <section aria-labelledby="review-queue-heading" className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="review-queue-heading" className="font-serif text-lg font-semibold text-navy-900">
            Review Queue ({queueQuery.data?.total ?? 0})
          </h2>
          <select
            aria-label="Filter review queue"
            value={queueFilter}
            onChange={(e) => setQueueFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
          >
            <option value="pending">Pending Review &amp; OCR</option>
            <option value="ocr_required">OCR Attention Required</option>
            <option value="published">Published</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
            <option value="withdrawn">Withdrawn</option>
            <option value="all">All Documents</option>
          </select>
        </div>

        <div className="mt-4 overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
            <thead>
              <tr className="text-xs uppercase text-slate-500">
                <th className="py-2 pr-4">Title</th>
                <th className="py-2 pr-4">Type / Authority</th>
                <th className="py-2 pr-4">Status</th>
                <th className="py-2 pr-4">OCR</th>
                <th className="py-2">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {queueQuery.data?.items.map((doc) => (
                <tr key={doc.id}>
                  <td className="py-2.5 pr-4 font-medium text-navy-900">
                    {doc.title}
                    <span className="ml-2 text-xs text-slate-500">v{doc.version}</span>
                  </td>
                  <td className="py-2.5 pr-4 text-xs">
                    {doc.doc_type} · <strong>{doc.authority_level}</strong>
                  </td>
                  <td className="py-2.5 pr-4 text-xs font-mono">{doc.status}</td>
                  <td className="py-2.5 pr-4 text-xs">
                    {doc.ocr_used ? `${doc.ocr_confidence ?? 0}%` : "Selectable text"}
                  </td>
                  <td className="py-2.5">
                    <Link
                      to={`/admin/review/${doc.id}`}
                      className="rounded border border-navy-800 px-3 py-1 text-xs font-medium text-navy-900 hover:bg-slate-50"
                    >
                      Review Side-by-Side
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {queueQuery.data?.items.length === 0 && (
            <p className="py-6 text-center text-sm text-slate-500">No documents match this filter.</p>
          )}
        </div>
      </section>

      <section aria-labelledby="jobs-heading" className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 id="jobs-heading" className="font-serif text-lg font-semibold text-navy-900">
          Recent Ingestion Jobs ({jobsQuery.data?.total ?? 0})
        </h2>
        <div className="mt-4 overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
            <thead>
              <tr className="uppercase text-slate-500">
                <th className="py-2 pr-4">Document</th>
                <th className="py-2 pr-4">Stage</th>
                <th className="py-2 pr-4">Job Status</th>
                <th className="py-2">Doc Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {jobsQuery.data?.items.map((job) => (
                <tr key={job.id}>
                  <td className="py-2 pr-4 font-medium text-navy-900">{job.document_title}</td>
                  <td className="py-2 pr-4 font-mono">{job.stage}</td>
                  <td className="py-2 pr-4 font-mono">{job.status}</td>
                  <td className="py-2 font-mono">{job.document_status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
