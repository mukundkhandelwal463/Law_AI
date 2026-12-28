import { FormEvent, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Cpu,
  Database,
  Download,
  ExternalLink,
  FilePlus2,
  HardDrive,
  KeyRound,
  Laptop,
  Loader2,
  ShieldCheck,
  Sparkles,
  Upload,
} from "lucide-react";
import { Link } from "react-router-dom";
import { ModelVersionsHub } from "../components/ModelVersionsHub";
import {
  ApiClientError,
  fetchOfflineModels,
  fetchOfflineStatus,
  getOfflineBundleDownloadUrl,
  getOfflineSftExportUrl,
  importGgufOfflineModel,
  importOfflineSignedPackage,
  LocalCorpusUploadResult,
  OfflineImportResponse,
  pullOfflineModel,
  selectOfflineModel,
  uploadLocalCorpusDocument,
} from "../lib/api";
import { useAuth } from "../lib/useAuth";
import {
  DESKTOP_RELEASES_URL,
  MODEL_DOWNLOAD_URL,
  OLLAMA_WINDOWS_URL,
} from "../lib/links";

export function OfflinePage() {
  const { user, isAdminPanelUser } = useAuth();
  const queryClient = useQueryClient();

  // Add local document to RAG state
  const [docFile, setDocFile] = useState<File | null>(null);
  const [docTitle, setDocTitle] = useState("");
  const [docType, setDocType] = useState("judgment");
  const [docSourceUrl, setDocSourceUrl] = useState("");
  const [licenceOk, setLicenceOk] = useState(false);
  const [uploadingDoc, setUploadingDoc] = useState(false);
  const [uploadRes, setUploadRes] = useState<LocalCorpusUploadResult | null>(null);
  const [uploadErr, setUploadErr] = useState<string | null>(null);

  // Admin signed package importer state
  const [zipFile, setZipFile] = useState<File | null>(null);
  const [expectedHash, setExpectedHash] = useState("");
  const [pubKey, setPubKey] = useState("");
  const [importRes, setImportRes] = useState<OfflineImportResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [isImporting, setIsImporting] = useState(false);

  // In-app Local AI Model Manager state
  const [ggufPath, setGgufPath] = useState("");
  const [modelAlias, setModelAlias] = useState("bharatlaw-legal-v2");
  const [pullTag, setPullTag] = useState("qwen2.5:1.5b");
  const [modelBusy, setModelBusy] = useState(false);
  const [modelMsg, setModelMsg] = useState<string | null>(null);
  const [modelErr, setModelErr] = useState<string | null>(null);

  const statusQuery = useQuery({
    queryKey: ["offlineStatus"],
    queryFn: fetchOfflineStatus,
    retry: false,
  });

  const modelsQuery = useQuery({
    queryKey: ["offlineModels"],
    queryFn: fetchOfflineModels,
    retry: false,
  });

  async function handleSelectModel(name: string) {
    setModelErr(null);
    setModelMsg(null);
    setModelBusy(true);
    try {
      const res = await selectOfflineModel(name);
      setModelMsg(res.message);
      await queryClient.invalidateQueries({ queryKey: ["offlineModels"] });
    } catch (err) {
      setModelErr(err instanceof ApiClientError ? err.message : "Could not switch model.");
    } finally {
      setModelBusy(false);
    }
  }

  async function handleImportGguf(e: FormEvent) {
    e.preventDefault();
    if (!ggufPath.trim()) return;
    setModelErr(null);
    setModelMsg(null);
    setModelBusy(true);
    try {
      const res = await importGgufOfflineModel({
        gguf_path: ggufPath.trim(),
        model_alias: modelAlias.trim() || "bharatlaw-legal-v2",
      });
      setModelMsg(res.message);
      setGgufPath("");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["offlineModels"] }),
        queryClient.invalidateQueries({ queryKey: ["offlineStatus"] }),
      ]);
    } catch (err) {
      setModelErr(err instanceof ApiClientError ? err.message : "GGUF import failed.");
    } finally {
      setModelBusy(false);
    }
  }

  async function handlePullModel() {
    if (!pullTag.trim()) return;
    setModelErr(null);
    setModelMsg(null);
    setModelBusy(true);
    try {
      const res = await pullOfflineModel(pullTag.trim());
      setModelMsg(res.message);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["offlineModels"] }),
        queryClient.invalidateQueries({ queryKey: ["offlineStatus"] }),
      ]);
    } catch (err) {
      setModelErr(err instanceof ApiClientError ? err.message : "Model download failed.");
    } finally {
      setModelBusy(false);
    }
  }

  async function handleAddLocalDoc(e: FormEvent) {
    e.preventDefault();
    if (!docFile || !docTitle.trim()) return;
    setUploadErr(null);
    setUploadRes(null);
    setUploadingDoc(true);
    try {
      const fd = new FormData();
      fd.append("file", docFile);
      fd.append("title", docTitle.trim());
      fd.append("doc_type", docType);
      if (docSourceUrl.trim()) fd.append("source_url", docSourceUrl.trim());
      fd.append("licence_confirmed", String(licenceOk));
      const res = await uploadLocalCorpusDocument(fd);
      setUploadRes(res);
      setDocFile(null);
      setDocTitle("");
      setDocSourceUrl("");
      setLicenceOk(false);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["offlineStatus"] }),
        queryClient.invalidateQueries({ queryKey: ["legalDocuments"] }),
      ]);
    } catch (err) {
      setUploadErr(err instanceof ApiClientError ? err.message : "Could not index local document.");
    } finally {
      setUploadingDoc(false);
    }
  }

  async function handleImport(e: FormEvent) {
    e.preventDefault();
    if (!zipFile) return;
    setErrorMsg(null);
    setImportRes(null);
    setIsImporting(true);
    try {
      const fd = new FormData();
      fd.append("file", zipFile);
      fd.append("expected_bundle_sha256", expectedHash.trim());
      fd.append("expected_public_key_b64", pubKey.trim());
      const res = await importOfflineSignedPackage(fd);
      setImportRes(res);
      setZipFile(null);
      await queryClient.invalidateQueries({ queryKey: ["offlineStatus"] });
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Signed package import failed.");
    } finally {
      setIsImporting(false);
    }
  }

  const data = statusQuery.data;

  return (
    <div className="space-y-6">
      {/* Hero Banner with Real Direct Download */}
      <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-6">
          <div className="max-w-2xl">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-950/40 px-3 py-1 text-[11px] font-medium text-emerald-300">
              <Laptop className="h-3.5 w-3.5" aria-hidden="true" />
              Windows 11 Local Desktop Edition
            </span>
            <h1 className="mt-3 font-serif text-2xl font-semibold tracking-tight text-[var(--text-primary)] sm:text-3xl">
              Download &amp; Run BharatLaw AI Locally
            </h1>
            <p className="mt-2 text-xs leading-relaxed text-[var(--text-secondary)] sm:text-sm">
              Built for individual advocates, students, and law firms who need complete privacy.
              Create your account strictly on your own laptop, run all 3 legal workflows using your
              local RAM &amp; storage, add your own judgments or licensed books into local search,
              and export datasets whenever you want to fine-tune your own model.
            </p>
          </div>

          <div className="flex flex-col gap-2.5 sm:items-end">
            <a
              href={DESKTOP_RELEASES_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-2 rounded-xl bg-gold-500 px-5 py-3 text-xs font-semibold text-navy-950 shadow-lg transition hover:bg-gold-400"
            >
              <Download className="h-4 w-4" aria-hidden="true" />
              Download Windows Installer (.exe / .msi)
              <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
            </a>
            <div className="flex flex-wrap gap-2 sm:justify-end">
              <a
                href={getOfflineBundleDownloadUrl()}
                download="BharatLaw-AI-Windows-Setup.zip"
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-1.5 text-[11px] font-medium text-[var(--text-primary)] transition hover:border-gold-500/40"
              >
                <Download className="h-3.5 w-3.5 text-gold-400" aria-hidden="true" />
                Setup Scripts (.zip)
              </a>
              <a
                href={OLLAMA_WINDOWS_URL}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/35 bg-emerald-950/30 px-3 py-1.5 text-[11px] font-medium text-emerald-300 transition hover:bg-emerald-950/50"
              >
                Get Ollama
                <ExternalLink className="h-3 w-3" aria-hidden="true" />
              </a>
              {MODEL_DOWNLOAD_URL && (
                <a
                  href={MODEL_DOWNLOAD_URL}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-gold-500/40 bg-gold-500/10 px-3 py-1.5 text-[11px] font-medium text-gold-300 transition hover:bg-gold-500/20"
                >
                  Fine-Tuned .gguf
                  <ExternalLink className="h-3 w-3" aria-hidden="true" />
                </a>
              )}
            </div>
            <span className="text-[11px] text-[var(--text-muted)]">
              GitHub Releases installer (.exe/.msi) + fallback local setup scripts
            </span>
            {data && (
              <span className="rounded-full bg-emerald-950/60 px-3 py-0.5 text-[10px] font-semibold text-emerald-300 ring-1 ring-emerald-500/30">
                Active Mode: {data.app_mode.toUpperCase()}
              </span>
            )}
          </div>
        </div>
      </section>

      {/* Live Device / Runtime Cards */}
      {data && (
        <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <div className="flex items-center gap-2 text-[11px] font-medium uppercase tracking-wide text-[var(--text-muted)]">
              <Database className="h-3.5 w-3.5 text-gold-400" aria-hidden="true" />
              Local Database
            </div>
            <p className="mt-2 text-lg font-semibold text-[var(--text-primary)]">
              {data.database_backend.toUpperCase()}
            </p>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">
              {data.published_documents_count} verified local document(s)
            </p>
          </div>

          <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <div className="flex items-center gap-2 text-[11px] font-medium uppercase tracking-wide text-[var(--text-muted)]">
              <HardDrive className="h-3.5 w-3.5 text-gold-400" aria-hidden="true" />
              Storage &amp; Search
            </div>
            <p className="mt-2 text-lg font-semibold text-[var(--text-primary)]">
              {data.storage_backend}
            </p>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">
              Vector index: {data.vector_backend}
            </p>
          </div>

          <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <div className="flex items-center gap-2 text-[11px] font-medium uppercase tracking-wide text-[var(--text-muted)]">
              <Cpu className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
              Local AI Engine
            </div>
            <p className="mt-2 text-lg font-semibold text-[var(--text-primary)]">
              {data.ollama_reachable ? "Ollama Running" : "RAG Mode Ready"}
            </p>
            <p className="mt-1 truncate text-xs text-[var(--text-secondary)]">
              {data.ollama_models.length > 0
                ? data.ollama_models.join(", ")
                : "Verified source mode works without GPU"}
            </p>
          </div>

          <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <div className="flex items-center gap-2 text-[11px] font-medium uppercase tracking-wide text-[var(--text-muted)]">
              <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
              Hardware Guide
            </div>
            <p className="mt-2 text-lg font-semibold text-[var(--text-primary)]">8–16 GB RAM</p>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">
              All files stay inside your laptop folder
            </p>
          </div>
        </section>
      )}

      {/* All 3 Model Versions (v1 · v2 · v3): Downloads, Diff & Setup */}
      <ModelVersionsHub />

      {/* User & Firm Value: What Stays on Your Laptop */}
      <section className="grid gap-4 md:grid-cols-2">
        <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <h2 className="text-sm font-semibold text-[var(--text-primary)]">
            How Local Mode Works for You &amp; Your Firm
          </h2>
          <ul className="mt-3 space-y-2 text-xs leading-relaxed text-[var(--text-secondary)]">
            <li>
              <strong className="text-[var(--text-primary)]">Local-Only Account:</strong> When you
              run <code>Setup-BharatLaw-Windows.ps1</code>, your login ID is stored strictly inside
              your own laptop&apos;s SQLite file — never sent to a cloud server.
            </li>
            <li>
              <strong className="text-[var(--text-primary)]">Private Case Isolation:</strong> Every
              PDF, chat, strategy brief, and flowchart stays on your local drive.
            </li>
            <li>
              <strong className="text-[var(--text-primary)]">All 3 Workflows Offline:</strong>{" "}
              Prompt/PDF review, hybrid RAG precedent search, and downloadable sketch-flowchart PDF
              generation all run locally on Windows 11.
            </li>
          </ul>
        </div>

        <div className="rounded-2xl border border-amber-500/30 bg-amber-950/15 p-5">
          <h2 className="inline-flex items-center gap-2 text-sm font-semibold text-amber-200">
            <KeyRound className="h-4 w-4" aria-hidden="true" />
            AI Models &amp; Optional External API Keys
          </h2>
          <p className="mt-2 text-xs leading-relaxed text-amber-100/85">
            By default, BharatLaw AI runs strictly with your <strong>local open-weight model</strong>{" "}
            (<code>bharatlaw-legal-v2</code> in Ollama) and zero external API keys, ensuring strict
            confidentiality for client matters.
          </p>
          <p className="mt-2 text-xs leading-relaxed text-amber-100/80">
            External cloud APIs (such as Gemini) are currently <strong>disabled</strong> so no
            client PDF ever leaves your computer without explicit policy approval. Keep any personal
            API key strictly private and never share keys in screenshots or public repositories.
          </p>
        </div>
      </section>

      {/* In-App Local AI Model Manager + How All 3 Legal Agents Work Inside This App */}
      <section className="space-y-4 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
              <Cpu className="h-4 w-4 text-emerald-400" aria-hidden="true" />
              Local AI Model Manager (All Inside This App — No Terminal Needed)
            </h2>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">
              Switch your active local model, import your downloaded <code>.gguf</code> file
              (<code>bharatlaw-v2-q4_k_m.gguf</code>), or pull an open-weight model directly into
              Ollama from right here.
            </p>
          </div>
          {modelsQuery.data && (
            <span className="rounded-full bg-emerald-950/70 px-3 py-1 text-[11px] font-medium text-emerald-300 ring-1 ring-emerald-500/30">
              Active: {modelsQuery.data.active_model}
            </span>
          )}
        </div>

        {/* Honest 3-Agent Local Architecture Table */}
        <div className="overflow-x-auto rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)]">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[var(--border-subtle)] text-[10px] uppercase tracking-wide text-[var(--text-muted)]">
              <tr>
                <th className="px-3 py-2">Built-In Legal Agent</th>
                <th className="px-3 py-2">What Runs It Locally</th>
                <th className="px-3 py-2">Extra RAM</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)] text-[var(--text-secondary)]">
              <tr>
                <td className="px-3 py-2 font-medium text-[var(--text-primary)]">1. Intake &amp; PDF Reviewer</td>
                <td className="px-3 py-2">Deterministic Python + <code>pypdfium2</code> + <code>2024-07-01</code> IPC/BNS cutoff + injection guard</td>
                <td className="px-3 py-2 text-emerald-400">~0 MB extra</td>
              </tr>
              <tr>
                <td className="px-3 py-2 font-medium text-[var(--text-primary)]">2. Case Solver &amp; Verifier</td>
                <td className="px-3 py-2">SQLite FTS5 + local vector RAG + <strong>1 shared Ollama model</strong> + strict quote &amp; SC precedent verifier</td>
                <td className="px-3 py-2">1 shared model (~1.5–2 GB)</td>
              </tr>
              <tr>
                <td className="px-3 py-2 font-medium text-[var(--text-primary)]">3. Sketch Flowchart &amp; PDF Builder</td>
                <td className="px-3 py-2">Native Python SVG + ReportLab vector graphics (3–5 dynamic hand-drawn diagrams)</td>
                <td className="px-3 py-2 text-emerald-400">~0 MB extra</td>
              </tr>
            </tbody>
          </table>
        </div>

        {/* Installed models quick switcher */}
        {modelsQuery.data && modelsQuery.data.installed_models.length > 0 && (
          <div className="space-y-2">
            <p className="text-[11px] font-medium text-[var(--text-secondary)]">
              Installed Models on This Laptop (click to activate):
            </p>
            <div className="flex flex-wrap gap-2">
              {modelsQuery.data.installed_models.map((m) => {
                const isActive = m === modelsQuery.data?.active_model || m.startsWith(`${modelsQuery.data?.active_model}:`);
                return (
                  <button
                    key={m}
                    type="button"
                    disabled={modelBusy || !user}
                    onClick={() => void handleSelectModel(m)}
                    className={`rounded-full border px-3 py-1 text-xs font-medium transition disabled:opacity-50 ${
                      isActive
                        ? "border-emerald-500/50 bg-emerald-950/60 text-emerald-300"
                        : "border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--text-secondary)] hover:border-gold-500/40 hover:text-[var(--text-primary)]"
                    }`}
                  >
                    {isActive ? `✓ ${m}` : m}
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {/* Import .gguf & Pull from Ollama */}
        {!user ? (
          <p className="text-xs text-[var(--text-muted)]">
            Sign in to switch, import, or download local Ollama models from inside the app.
          </p>
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            <form
              onSubmit={(e) => void handleImportGguf(e)}
              className="space-y-2.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3.5"
            >
              <p className="text-xs font-semibold text-[var(--text-primary)]">
                Import Your Downloaded <code>.gguf</code> File
              </p>
              <input
                type="text"
                required
                value={ggufPath}
                onChange={(e) => setGgufPath(e.target.value)}
                placeholder="C:\Users\You\Downloads\bharatlaw-v2-q4_k_m.gguf"
                className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 font-mono text-[11px] text-[var(--text-primary)]"
              />
              <div className="flex gap-2">
                <input
                  type="text"
                  value={modelAlias}
                  onChange={(e) => setModelAlias(e.target.value)}
                  placeholder="bharatlaw-legal-v2"
                  className="flex-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs text-[var(--text-primary)]"
                />
                <button
                  type="submit"
                  disabled={modelBusy}
                  className="rounded-lg bg-gold-500 px-3 py-1.5 text-xs font-semibold text-navy-950 hover:bg-gold-400 disabled:opacity-50"
                >
                  {modelBusy ? "Working…" : "Import & Activate"}
                </button>
              </div>
              <p className="text-[10px] text-[var(--text-muted)]">
                Automatically applies anti-loop &amp; stop tokens (<code>repeat_penalty 1.18</code>).
              </p>
            </form>

            <div className="space-y-2.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3.5">
              <p className="text-xs font-semibold text-[var(--text-primary)]">
                Download Open-Weight Model via Ollama
              </p>
              <div className="flex gap-2">
                <select
                  value={pullTag}
                  onChange={(e) => setPullTag(e.target.value)}
                  className="flex-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs text-[var(--text-primary)]"
                >
                  <option value="qwen2.5:1.5b">qwen2.5:1.5b (8 GB RAM · ~1 GB)</option>
                  <option value="qwen2.5:3b">qwen2.5:3b (12–16 GB RAM · ~2 GB)</option>
                  <option value="qwen2.5:7b-instruct">qwen2.5:7b-instruct (16+ GB / GPU · ~4.7 GB)</option>
                </select>
                <button
                  type="button"
                  disabled={modelBusy}
                  onClick={() => void handlePullModel()}
                  className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-navy-950 hover:bg-emerald-400 disabled:opacity-50"
                >
                  {modelBusy ? "Pulling…" : "Download"}
                </button>
              </div>
              <p className="text-[10px] text-[var(--text-muted)]">
                Runs locally on <code>127.0.0.1:11434</code> — zero cloud API keys needed.
              </p>
            </div>
          </div>
        )}

        {modelErr && (
          <div role="alert" className="rounded-lg border border-rose-500/40 bg-rose-950/30 p-3 text-xs text-rose-200">
            {modelErr}
          </div>
        )}
        {modelMsg && (
          <div role="status" className="rounded-lg border border-emerald-500/35 bg-emerald-950/30 p-3 text-xs text-emerald-200">
            {modelMsg}
          </div>
        )}
      </section>

      {/* REAL Working Feature: Add Your Own Judgment / Report / Licensed Book to Local RAG */}
      <section className="space-y-4 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
              <FilePlus2 className="h-4 w-4 text-gold-400" aria-hidden="true" />
              Add Your Own Judgments, Reports or Licensed Books (Local RAG)
            </h2>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">
              Upload a PDF or `.txt` document to index it immediately into your laptop&apos;s local
              search database so <strong>New chat</strong>, <strong>Search</strong>, and{" "}
              <strong>Case Briefs</strong> cite it automatically.
            </p>
          </div>

          {user && (
            <a
              href={getOfflineSftExportUrl(500)}
              download="bharatlaw_custom_sft.jsonl"
              className="inline-flex items-center gap-1.5 rounded-lg border border-gold-500/40 bg-gold-500/10 px-3 py-2 text-xs font-medium text-gold-300 transition hover:bg-gold-500/20"
            >
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              Export Fine-Tuning Dataset (.jsonl)
            </a>
          )}
        </div>

        {!user ? (
          <div className="rounded-xl border border-amber-500/30 bg-amber-950/20 p-3.5 text-xs text-amber-100">
            <Link to="/login" className="font-semibold text-gold-300 underline">
              Sign in
            </Link>{" "}
            to add documents to your local library or export custom fine-tuning JSONL datasets.
          </div>
        ) : (
          <form onSubmit={(e) => void handleAddLocalDoc(e)} className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div className="sm:col-span-2">
                <label className="mb-1 block text-[11px] font-medium text-[var(--text-secondary)]">
                  Document Title
                </label>
                <input
                  type="text"
                  required
                  value={docTitle}
                  onChange={(e) => setDocTitle(e.target.value)}
                  placeholder="e.g., Delhi HC Bail Order 2025 or Open Law Unit"
                  className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-xs text-[var(--text-primary)] focus:border-gold-500/50 focus:outline-none"
                />
              </div>

              <div>
                <label className="mb-1 block text-[11px] font-medium text-[var(--text-secondary)]">
                  Category
                </label>
                <select
                  value={docType}
                  onChange={(e) => setDocType(e.target.value)}
                  className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-xs text-[var(--text-primary)] focus:outline-none"
                >
                  <option value="judgment">Judgment / Court Order</option>
                  <option value="legislation">Act / Statute</option>
                  <option value="constitution">Constitution Material</option>
                  <option value="notification">Gazette Notification</option>
                  <option value="commentary">Report / Commentary</option>
                  <option value="book">Licensed Book (Permission Required)</option>
                </select>
              </div>

              <div>
                <label className="mb-1 block text-[11px] font-medium text-[var(--text-secondary)]">
                  PDF / TXT File
                </label>
                <input
                  type="file"
                  accept=".pdf,.txt,.md,application/pdf,text/plain"
                  required
                  onChange={(e) => setDocFile(e.target.files?.[0] ?? null)}
                  className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-xs text-[var(--text-secondary)]"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-4">
                <input
                  type="url"
                  value={docSourceUrl}
                  onChange={(e) => setDocSourceUrl(e.target.value)}
                  placeholder="Optional official source URL"
                  className="w-64 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-1.5 text-xs text-[var(--text-primary)] focus:outline-none"
                />
                {(docType === "book" || docType === "commentary") && (
                  <label className="inline-flex items-center gap-2 text-xs text-amber-200">
                    <input
                      type="checkbox"
                      checked={licenceOk}
                      onChange={(e) => setLicenceOk(e.target.checked)}
                      className="rounded accent-gold-500"
                    />
                    I hold written permission or an open licence for this book/report.
                  </label>
                )}
              </div>

              <button
                type="submit"
                disabled={uploadingDoc}
                className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-4 py-2 text-xs font-semibold text-navy-950 transition hover:bg-emerald-400 disabled:opacity-50"
              >
                {uploadingDoc ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                ) : (
                  <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                )}
                Index Into Local RAG
              </button>
            </div>
          </form>
        )}

        {uploadErr && (
          <div role="alert" className="rounded-lg border border-rose-500/40 bg-rose-950/30 p-3 text-xs text-rose-200">
            {uploadErr}
          </div>
        )}
        {uploadRes && (
          <div role="status" className="rounded-lg border border-emerald-500/35 bg-emerald-950/30 p-3 text-xs text-emerald-200">
            <span className="inline-flex items-center gap-1.5 font-medium">
              <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
              {uploadRes.duplicate
                ? `"${uploadRes.title}" is already indexed in your local library.`
                : `Indexed "${uploadRes.title}" (${uploadRes.chunks_added} searchable passages added to FTS5 & vectors).`}
            </span>
          </div>
        )}
      </section>

      {/* Admin Signed Update Pack Importer */}
      <section className="space-y-3 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
        <h2 className="text-sm font-semibold text-[var(--text-primary)]">
          For Firm IT / Administrators — Import Signed Knowledge Update Pack (.zip)
        </h2>
        <p className="text-xs text-[var(--text-secondary)]">
          Verify Ed25519 signatures and SHA-256 digests before loading official legal update bundles
          on air-gapped or office computers.
        </p>

        {!user || !isAdminPanelUser ? (
          <p className="text-xs text-[var(--text-muted)]">
            Sign in with a local administrator or reviewer account to import signed packs.
          </p>
        ) : (
          <form onSubmit={(e) => void handleImport(e)} className="grid gap-3 sm:grid-cols-4">
            <input
              type="file"
              accept=".zip"
              required
              onChange={(e) => setZipFile(e.target.files?.[0] ?? null)}
              className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1.5 text-xs text-[var(--text-secondary)]"
            />
            <input
              type="text"
              required
              value={expectedHash}
              onChange={(e) => setExpectedHash(e.target.value)}
              placeholder="Expected SHA-256 (64 hex)"
              className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 font-mono text-xs text-[var(--text-primary)]"
            />
            <input
              type="text"
              required
              value={pubKey}
              onChange={(e) => setPubKey(e.target.value)}
              placeholder="Ed25519 Public Key (Base64)"
              className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 font-mono text-xs text-[var(--text-primary)]"
            />
            <button
              type="submit"
              disabled={isImporting}
              className="rounded-lg bg-gold-500 px-3 py-1.5 text-xs font-semibold text-navy-950 hover:bg-gold-400 disabled:opacity-50"
            >
              {isImporting ? "Verifying…" : "Verify & Import"}
            </button>
          </form>
        )}

        {errorMsg && (
          <div role="alert" className="rounded-lg border border-rose-500/40 bg-rose-950/30 p-3 text-xs text-rose-200">
            {errorMsg}
          </div>
        )}
        {importRes && (
          <div role="status" className="rounded-lg border border-emerald-500/35 bg-emerald-950/30 p-3 text-xs text-emerald-200">
            Imported {importRes.package_id}: {importRes.imported_documents} doc(s),{" "}
            {importRes.imported_chunks} chunk(s).
          </div>
        )}
      </section>
    </div>
  );
}
