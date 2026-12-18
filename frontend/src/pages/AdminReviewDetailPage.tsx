import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  RefreshCw,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import { Link, Navigate, useParams } from "react-router-dom";
import {
  ApiClientError,
  adminReindexDocument,
  approveReviewDocument,
  fetchDocumentDetail,
  getDocumentOriginalUrl,
  rejectReviewDocument,
  withdrawDocument,
} from "../lib/api";
import { useAuth } from "../lib/useAuth";

export function AdminReviewDetailPage() {
  const { documentId = "" } = useParams();
  const { user, isLoading, isAdminPanelUser } = useAuth();
  const queryClient = useQueryClient();

  const detailQuery = useQuery({
    queryKey: ["adminDocDetail", documentId],
    queryFn: () => fetchDocumentDetail(documentId),
    enabled: Boolean(isAdminPanelUser && documentId),
  });

  const [title, setTitle] = useState("");
  const [language, setLanguage] = useState("en");
  const [extractedText, setExtractedText] = useState("");
  const [notes, setNotes] = useState("");
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    if (detailQuery.data) {
      setTitle(detailQuery.data.title);
      setLanguage(detailQuery.data.language);
      setExtractedText(detailQuery.data.extracted_text ?? "");
    }
  }, [detailQuery.data]);

  if (isLoading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
        Loading review workspace...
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
        <p className="mt-2 text-sm">Reviewer or Admin permissions are required.</p>
      </div>
    );
  }

  async function refreshDoc() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["adminDocDetail", documentId] }),
      queryClient.invalidateQueries({ queryKey: ["adminReviewQueue"] }),
      queryClient.invalidateQueries({ queryKey: ["adminIngestionJobs"] }),
    ]);
  }

  async function handleApprove(publishImmediately: boolean) {
    setActionError(null);
    setActionMessage(null);
    try {
      const res = await approveReviewDocument(documentId, {
        publish_immediately: publishImmediately,
        title,
        language,
        extracted_text: extractedText,
        notes: notes.trim() || undefined,
      });
      setActionMessage(`Document updated to status "${res.status}".`);
      await refreshDoc();
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : "Approval failed.");
    }
  }

  async function handleReject() {
    setActionError(null);
    setActionMessage(null);
    try {
      const res = await rejectReviewDocument(
        documentId,
        notes.trim() || "Rejected during administrative review"
      );
      setActionMessage(`Document permanently marked "${res.status}".`);
      await refreshDoc();
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : "Rejection failed.");
    }
  }

  async function handleWithdraw() {
    setActionError(null);
    setActionMessage(null);
    try {
      const res = await withdrawDocument(
        documentId,
        notes.trim() || "Withdrawn by administrator"
      );
      setActionMessage(`Document withdrawn ("${res.status}") and removed from search.`);
      await refreshDoc();
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : "Withdrawal failed.");
    }
  }

  async function handleReindex() {
    setActionError(null);
    setActionMessage(null);
    try {
      const res = await adminReindexDocument(documentId);
      setActionMessage(
        res.chunks_indexed > 0
          ? `Indexed ${res.chunks_indexed} hybrid RAG chunks (status: ${res.status}).`
          : `Unapproved chunks purged (0 indexed; status: ${res.status}).`
      );
      await refreshDoc();
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : "Reindexing failed.");
    }
  }

  const doc = detailQuery.data;
  const originalUrl = getDocumentOriginalUrl(documentId);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link to="/admin/ingestion" className="text-xs font-medium text-navy-800 hover:underline">
            &larr; Back to Ingestion &amp; Review Queue
          </Link>
          <h1 className="mt-1 font-serif text-2xl font-semibold text-navy-900">
            Side-by-Side Document Verification
          </h1>
        </div>
        {doc && (
          <span className="rounded-full bg-navy-900 px-3 py-1 font-mono text-xs font-semibold text-gold-400">
            {doc.status} · v{doc.version}
          </span>
        )}
      </div>

      {actionError && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900">
          {actionError}
        </div>
      )}
      {actionMessage && (
        <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
          {actionMessage}
        </div>
      )}

      {detailQuery.isLoading && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
          Loading document details...
        </div>
      )}

      {doc && (
        <div className="grid gap-6 lg:grid-cols-2">
          <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <h2 className="font-serif text-lg font-semibold text-navy-900">Original Source</h2>
              <a
                href={originalUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-xs font-medium text-navy-800 hover:underline"
              >
                Open Original <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
              </a>
            </div>

            <div className="space-y-1 rounded-lg bg-slate-50 p-3 text-xs text-slate-700">
              <p>
                <strong>Authority:</strong> {doc.authority_level} ({doc.doc_type})
              </p>
              <p>
                <strong>SHA-256:</strong> <code className="break-all font-mono">{doc.sha256}</code>
              </p>
              <p>
                <strong>OCR:</strong>{" "}
                {doc.ocr_used ? `Yes (${doc.ocr_confidence ?? 0}% mean confidence)` : "No (selectable text)"}
              </p>
              {doc.source_url && (
                <p>
                  <strong>Origin URL:</strong> {doc.source_url}
                </p>
              )}
            </div>

            {doc.extraction_warnings && doc.extraction_warnings.length > 0 && (
              <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950">
                <p className="flex items-center gap-1.5 font-semibold">
                  <AlertTriangle className="h-4 w-4" aria-hidden="true" />
                  Extraction Warnings
                </p>
                <ul className="mt-1 list-disc pl-5">
                  {doc.extraction_warnings.map((w) => (
                    <li key={w}>{w}</li>
                  ))}
                </ul>
              </div>
            )}

            <iframe
              title={`Original preview for ${doc.title}`}
              src={originalUrl}
              className="h-[460px] w-full rounded-lg border border-slate-200 bg-slate-100"
            />
          </section>

          <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="font-serif text-lg font-semibold text-navy-900">
              Extracted Text &amp; Metadata Review
            </h2>

            <div>
              <label htmlFor="rev-title" className="block text-xs font-medium text-navy-900">
                Verified Title
              </label>
              <input
                id="rev-title"
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>

            <div>
              <label htmlFor="rev-lang" className="block text-xs font-medium text-navy-900">
                Language Code
              </label>
              <input
                id="rev-lang"
                type="text"
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>

            <div>
              <label htmlFor="rev-text" className="block text-xs font-medium text-navy-900">
                Extracted Text (Editable Before Approval)
              </label>
              <textarea
                id="rev-text"
                rows={14}
                value={extractedText}
                onChange={(e) => setExtractedText(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 p-3 font-mono text-xs leading-relaxed"
              />
            </div>

            <div>
              <label htmlFor="rev-notes" className="block text-xs font-medium text-navy-900">
                Reviewer Notes (Mandatory for Rejection / Withdrawal)
              </label>
              <input
                id="rev-notes"
                type="text"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Verification reference or rejection reason"
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>

            <div className="flex flex-wrap gap-2 pt-2">
              <button
                type="button"
                onClick={() => void handleApprove(true)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-800"
              >
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                Approve &amp; Publish
              </button>
              <button
                type="button"
                onClick={() => void handleApprove(false)}
                className="rounded-lg border border-navy-800 px-3 py-2 text-xs font-semibold text-navy-900 hover:bg-slate-50"
              >
                Approve Only
              </button>
              <button
                type="button"
                onClick={() => void handleReject()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-red-300 px-3 py-2 text-xs font-semibold text-red-700 hover:bg-red-50"
              >
                <XCircle className="h-4 w-4" aria-hidden="true" />
                Reject (Terminal)
              </button>
              {(user.role === "admin" || user.role === "super_admin") &&
                (doc.status === "approved" || doc.status === "published") && (
                  <button
                    type="button"
                    onClick={() => void handleWithdraw()}
                    className="rounded-lg border border-amber-400 px-3 py-2 text-xs font-semibold text-amber-900 hover:bg-amber-50"
                  >
                    Withdraw From Search
                  </button>
                )}
              <button
                type="button"
                onClick={() => void handleReindex()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-navy-300 bg-slate-50 px-3 py-2 text-xs font-semibold text-navy-900 hover:bg-slate-100"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                Reindex Hybrid RAG
              </button>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
