import { FormEvent, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Cpu,
  Download,
  FileUp,
  Scale,
  ShieldAlert,
} from "lucide-react";
import { Link, Navigate, useParams } from "react-router-dom";
import {
  ApiClientError,
  fetchCaseDetail,
  getPrivateCaseDocumentOriginalUrl,
  runPrivateCaseAnalysis,
  updatePrivateCaseEvent,
  updatePrivateCaseFact,
  uploadPrivateCaseDocument,
} from "../lib/api";
import { useAuth } from "../lib/useAuth";

export function CaseWorkspacePage() {
  const { caseId = "" } = useParams();
  const { user, isLoading } = useAuth();
  const queryClient = useQueryClient();

  const [docTitle, setDocTitle] = useState("");
  const [docType, setDocType] = useState("fir");
  const [docDate, setDocDate] = useState("");
  const [sourceLabel, setSourceLabel] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [isAnalysing, setIsAnalysing] = useState(false);

  const detailQuery = useQuery({
    queryKey: ["privateCaseDetail", caseId],
    queryFn: () => fetchCaseDetail(caseId),
    enabled: Boolean(user && caseId),
    retry: false,
  });

  if (isLoading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
        Loading private case workspace...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;

  if (detailQuery.isError) {
    const err = detailQuery.error;
    const isForbidden = err instanceof ApiClientError && err.statusCode === 403;
    return (
      <div role="alert" className="mx-auto max-w-xl rounded-2xl border border-red-200 bg-red-50 p-8 text-red-950">
        <div className="flex items-center gap-3">
          <ShieldAlert className="h-6 w-6 text-red-700" aria-hidden="true" />
          <h1 className="font-serif text-xl font-semibold">
            {isForbidden ? "403 — Private Case Access Denied" : "Case Workspace Unavailable"}
          </h1>
        </div>
        <p className="mt-2 text-sm">
          {err instanceof Error ? err.message : "Could not load case workspace."}
        </p>
        <Link to="/cases" className="mt-4 inline-block text-xs font-semibold underline">
          &larr; Return to My Cases
        </Link>
      </div>
    );
  }

  async function refreshCase() {
    await queryClient.invalidateQueries({ queryKey: ["privateCaseDetail", caseId] });
  }

  async function handleUploadDoc(e: FormEvent) {
    e.preventDefault();
    if (!uploadFile) return;
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const form = new FormData();
      form.append("title", docTitle);
      form.append("case_doc_type", docType);
      if (docDate) form.append("document_date", docDate);
      if (sourceLabel) form.append("source_label", sourceLabel);
      form.append("file", uploadFile);
      const uploaded = await uploadPrivateCaseDocument(caseId, form);
      setStatusMsg(`Uploaded private evidence "${uploaded.title}" (${uploaded.case_doc_type}).`);
      setDocTitle("");
      setUploadFile(null);
      await refreshCase();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Upload failed.");
    }
  }

  async function handleAnalyse() {
    setErrorMsg(null);
    setStatusMsg(null);
    setIsAnalysing(true);
    try {
      const updated = await runPrivateCaseAnalysis(caseId);
      setStatusMsg(
        updated.latest_analysis?.summary_text ?? "Case understanding analysis completed."
      );
      await refreshCase();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Analysis failed.");
    } finally {
      setIsAnalysing(false);
    }
  }

  async function handleVerifyFact(factId: string) {
    try {
      await updatePrivateCaseFact(caseId, factId, { verified_by_user: true });
      await refreshCase();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Failed to verify fact.");
    }
  }

  async function handleConfirmEvent(eventId: string) {
    try {
      await updatePrivateCaseEvent(caseId, eventId, { verification_status: "confirmed" });
      await refreshCase();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Failed to confirm event date.");
    }
  }

  const data = detailQuery.data;

  return (
    <div className="space-y-8">
      <div>
        <Link to="/cases" className="text-xs font-medium text-navy-800 hover:underline">
          &larr; Back to My Private Cases
        </Link>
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

      {data && (
        <>
          <section className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-navy-800 bg-navy-900 p-6 text-white">
            <div>
              <p className="text-xs uppercase tracking-wider text-gold-400">
                Confidential Case Workspace · {data.case.category} ({data.case.user_role})
              </p>
              <h1 className="mt-1 font-serif text-2xl font-semibold">{data.case.title}</h1>
              <p className="mt-1 text-xs text-slate-300">
                {data.case.court_name ?? "Court unspecified"}
                {data.case.state ? ` · ${data.case.state}` : ""}
                {data.case.incident_date ? ` · Incident Date: ${data.case.incident_date}` : ""}
              </p>
            </div>
            <button
              type="button"
              disabled={isAnalysing}
              onClick={() => void handleAnalyse()}
              className="inline-flex items-center gap-2 rounded-lg bg-gold-500 px-4 py-2.5 text-xs font-semibold text-navy-950 hover:bg-gold-400 disabled:opacity-60"
            >
              <Cpu className="h-4 w-4" aria-hidden="true" />
              {isAnalysing ? "Analyzing Case..." : "Run Case Understanding Engine"}
            </button>
          </section>

          {data.latest_analysis && (
            <section className="space-y-3 rounded-xl border border-navy-200 bg-white p-5 shadow-sm">
              <h2 className="font-serif text-lg font-semibold text-navy-900">
                Structured Case Summary ({data.latest_analysis.status})
              </h2>
              <p className="text-sm text-slate-700">{data.latest_analysis.summary_text}</p>
              {data.latest_analysis.criminal_regime && (
                <div className="rounded-lg border border-gold-300 bg-gold-100/50 p-3 text-xs text-navy-950">
                  <strong>Criminal Law Regime:</strong> {data.latest_analysis.criminal_regime} ·{" "}
                  {(data.latest_analysis.applicable_codes_json ?? []).join(", ") ||
                    "Incident date required"}
                </div>
              )}
              {data.latest_analysis.missing_information_json &&
                data.latest_analysis.missing_information_json.length > 0 && (
                  <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950">
                    <p className="flex items-center gap-1.5 font-semibold">
                      <AlertTriangle className="h-4 w-4" aria-hidden="true" />
                      Missing Information Requiring Verification
                    </p>
                    <ul className="mt-1 list-disc pl-5">
                      {data.latest_analysis.missing_information_json.map((m) => (
                        <li key={m}>{m}</li>
                      ))}
                    </ul>
                  </div>
                )}
            </section>
          )}

          <div className="grid gap-6 lg:grid-cols-3">
            <form
              onSubmit={(e) => void handleUploadDoc(e)}
              className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-1"
            >
              <h2 className="flex items-center gap-2 font-serif text-lg font-semibold text-navy-900">
                <FileUp className="h-5 w-5 text-navy-800" aria-hidden="true" />
                Upload Private Evidence
              </h2>
              <p className="text-xs text-slate-500">
                Accepts PDF, DOCX, TXT, PNG, and JPG scans. Stored privately under your account.
              </p>

              <input
                type="text"
                required
                value={docTitle}
                onChange={(e) => setDocTitle(e.target.value)}
                placeholder="Document title (e.g., FIR No. 120)"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
              <select
                value={docType}
                onChange={(e) => setDocType(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs"
              >
                <option value="fir">FIR</option>
                <option value="complaint">Complaint</option>
                <option value="charge_sheet">Charge Sheet</option>
                <option value="bail_application">Bail Application</option>
                <option value="petition">Petition</option>
                <option value="written_statement">Written Statement</option>
                <option value="contract">Contract / Agreement</option>
                <option value="legal_notice">Legal Notice</option>
                <option value="court_order">Court Order</option>
                <option value="bank_statement">Bank Statement</option>
                <option value="medical_record">Medical Record</option>
                <option value="photograph">Photograph / Image</option>
              </select>
              <div className="grid gap-2 sm:grid-cols-2">
                <input
                  type="date"
                  value={docDate}
                  onChange={(e) => setDocDate(e.target.value)}
                  className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                />
                <input
                  type="text"
                  value={sourceLabel}
                  onChange={(e) => setSourceLabel(e.target.value)}
                  placeholder="Source party"
                  className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                />
              </div>
              <input
                type="file"
                required
                accept=".pdf,.docx,.txt,.png,.jpg,.jpeg"
                onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
                className="block w-full text-xs text-slate-600"
              />
              <button
                type="submit"
                className="w-full rounded-lg bg-navy-900 px-4 py-2 text-xs font-semibold text-gold-400 hover:bg-navy-800"
              >
                Upload to Private Case Storage
              </button>
            </form>

            <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
              <h2 className="font-serif text-lg font-semibold text-navy-900">
                Uploaded Case Files ({data.documents.length})
              </h2>
              {data.documents.length === 0 ? (
                <p className="text-xs text-slate-500">No case documents uploaded yet.</p>
              ) : (
                <div className="space-y-2">
                  {data.documents.map((doc) => (
                    <div
                      key={doc.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs"
                    >
                      <div>
                        <span className="font-semibold text-navy-900">{doc.title}</span>{" "}
                        <span className="font-mono text-slate-500">({doc.case_doc_type})</span>
                        <p className="text-[11px] text-slate-500">
                          {doc.original_filename} · {doc.page_count ?? 1} page(s)
                          {doc.ocr_used ? ` · OCR ${doc.ocr_confidence ?? 0}%` : ""}
                        </p>
                      </div>
                      <a
                        href={getPrivateCaseDocumentOriginalUrl(data.case.id, doc.id)}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 font-semibold text-navy-800 hover:underline"
                      >
                        <Download className="h-3.5 w-3.5" aria-hidden="true" />
                        Download
                      </a>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>

          <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="flex items-center gap-2 font-serif text-lg font-semibold text-navy-900">
              <Scale className="h-5 w-5 text-navy-800" aria-hidden="true" />
              Epistemic Fact Separation ({data.facts.length})
            </h2>
            <div className="grid gap-3 md:grid-cols-2">
              {data.facts.map((fact) => (
                <article key={fact.id} className="rounded-lg border border-slate-200 p-3.5 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span
                      className={`rounded-full px-2 py-0.5 font-semibold uppercase ${
                        fact.fact_category === "court_found"
                          ? "bg-emerald-100 text-emerald-900"
                          : fact.fact_category === "document_established"
                            ? "bg-navy-900 text-gold-400"
                            : fact.fact_category === "disputed"
                              ? "bg-red-100 text-red-900"
                              : "bg-amber-100 text-amber-950"
                      }`}
                    >
                      {fact.fact_category.replace("_", " ")}
                    </span>
                    <div className="flex items-center gap-2">
                      {fact.page_number !== null && (
                        <span className="font-mono text-slate-500">p. {fact.page_number}</span>
                      )}
                      {fact.verified_by_user ? (
                        <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                          <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                          Verified
                        </span>
                      ) : (
                        <button
                          type="button"
                          onClick={() => void handleVerifyFact(fact.id)}
                          className="rounded border border-slate-300 px-2 py-0.5 font-medium text-navy-900 hover:bg-slate-50"
                        >
                          Confirm Fact
                        </button>
                      )}
                    </div>
                  </div>
                  <p className="mt-2 text-slate-800">{fact.fact_text}</p>
                </article>
              ))}
            </div>
          </section>

          <div className="grid gap-6 lg:grid-cols-2">
            <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="flex items-center gap-2 font-serif text-lg font-semibold text-navy-900">
                <Calendar className="h-5 w-5 text-navy-800" aria-hidden="true" />
                Case Chronology ({data.events.length})
              </h2>
              <div className="space-y-2">
                {data.events.map((ev) => (
                  <div key={ev.id} className="rounded-lg border border-slate-200 p-3 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-navy-900">{ev.date_label}</span>
                      <div className="flex items-center gap-2">
                        <span className="rounded bg-slate-100 px-2 py-0.5 font-medium text-slate-700">
                          {ev.verification_status}
                        </span>
                        {ev.verification_status !== "confirmed" && (
                          <button
                            type="button"
                            onClick={() => void handleConfirmEvent(ev.id)}
                            className="rounded border border-navy-300 px-2 py-0.5 text-[11px] font-semibold text-navy-900 hover:bg-slate-50"
                          >
                            Confirm Date
                          </button>
                        )}
                      </div>
                    </div>
                    <p className="mt-1 font-semibold text-slate-900">{ev.title}</p>
                    <p className="mt-0.5 text-slate-600">{ev.description}</p>
                  </div>
                ))}
              </div>
            </section>

            <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="font-serif text-lg font-semibold text-navy-900">
                Evidence Inventory &amp; Issues
              </h2>
              <div className="space-y-2">
                {data.evidence.map((evi) => (
                  <div key={evi.id} className="rounded-lg border border-slate-200 p-3 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-navy-900">{evi.title}</span>
                      <span
                        className={`rounded-full px-2 py-0.5 font-semibold uppercase ${
                          evi.evidence_status === "uploaded"
                            ? "bg-emerald-100 text-emerald-900"
                            : evi.evidence_status === "contradictory"
                              ? "bg-red-100 text-red-900"
                              : "bg-amber-100 text-amber-950"
                        }`}
                      >
                        {evi.evidence_status.replace("_", " ")}
                      </span>
                    </div>
                    {evi.notes && <p className="mt-1 text-slate-600">{evi.notes}</p>}
                  </div>
                ))}

                {data.issues.map((iss) => (
                  <div
                    key={iss.id}
                    className="rounded-lg border border-navy-200 bg-slate-50 p-3 text-xs"
                  >
                    <p className="font-semibold text-navy-900">
                      Issue ({iss.issue_type}): {iss.title}
                    </p>
                    <p className="mt-1 text-slate-700">{iss.description}</p>
                  </div>
                ))}
              </div>
            </section>
          </div>
        </>
      )}
    </div>
  );
}
