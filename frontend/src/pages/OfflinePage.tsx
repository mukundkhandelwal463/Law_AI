import { FormEvent, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Cpu,
  Database,
  HardDrive,
  Laptop,
  ShieldCheck,
  Terminal,
  Upload,
} from "lucide-react";
import {
  ApiClientError,
  fetchOfflineStatus,
  importOfflineSignedPackage,
  OfflineImportResponse,
} from "../lib/api";
import { useAuth } from "../lib/useAuth";

export function OfflinePage() {
  const { user, isAdminPanelUser } = useAuth();
  const queryClient = useQueryClient();

  const [zipFile, setZipFile] = useState<File | null>(null);
  const [expectedHash, setExpectedHash] = useState("");
  const [pubKey, setPubKey] = useState("");
  const [importRes, setImportRes] = useState<OfflineImportResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [isImporting, setIsImporting] = useState(false);

  const statusQuery = useQuery({
    queryKey: ["offlineStatus"],
    queryFn: fetchOfflineStatus,
    retry: false,
  });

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
    <div className="space-y-8">
      <section className="rounded-2xl border border-navy-800 bg-navy-900 p-8 text-white">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-xs uppercase tracking-wider text-gold-400">
              Phase 13 · Windows 11 Offline Desktop Edition
            </p>
            <h1 className="mt-1 flex items-center gap-2 font-serif text-3xl font-semibold">
              <Laptop className="h-7 w-7 text-gold-400" aria-hidden="true" />
              Local Offline App &amp; Setup Hub
            </h1>
            <p className="mt-2 max-w-2xl text-sm text-slate-300">
              Run BharatLaw AI directly on Windows 11 with SQLite, local document storage,
              persistent vector search, Ed25519-signed knowledge packs, and optional local Ollama
              (zero internet or Docker required).
            </p>
          </div>
          {data && (
            <span
              className={`rounded-full px-4 py-1.5 text-xs font-semibold ${
                data.app_mode === "offline"
                  ? "bg-emerald-950 text-emerald-200 ring-1 ring-emerald-400/40"
                  : "bg-navy-800 text-gold-300 ring-1 ring-gold-500/40"
              }`}
            >
              Active Mode: {data.app_mode.toUpperCase()}
            </span>
          )}
        </div>
      </section>

      {statusQuery.isError && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900">
          Could not read local offline runtime diagnostics.
        </div>
      )}

      {data && (
        <section aria-labelledby="offline-diagnostics" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase text-slate-500">
              <Database className="h-4 w-4 text-navy-800" aria-hidden="true" />
              Local Database
            </div>
            <p className="mt-2 font-serif text-xl font-semibold text-navy-900">
              {data.database_backend.toUpperCase()}
            </p>
            <p className="mt-1 text-xs text-slate-600">
              Published corpus docs: {data.published_documents_count}
            </p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase text-slate-500">
              <HardDrive className="h-4 w-4 text-navy-800" aria-hidden="true" />
              Storage &amp; Vectors
            </div>
            <p className="mt-2 font-serif text-xl font-semibold text-navy-900">
              {data.storage_backend}
            </p>
            <p className="mt-1 text-xs text-slate-600">Vector index: {data.vector_backend}</p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase text-slate-500">
              <Cpu className="h-4 w-4 text-navy-800" aria-hidden="true" />
              Local LLM (Ollama)
            </div>
            <p className="mt-2 font-serif text-xl font-semibold text-navy-900">
              {data.ollama_reachable ? "Running Locally" : "Stopped / Optional"}
            </p>
            <p className="mt-1 text-xs text-slate-600">
              {data.ollama_models.length > 0
                ? `Models: ${data.ollama_models.join(", ")}`
                : "Grounded synthesis fallback active until Ollama starts."}
            </p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase text-slate-500">
              <ShieldCheck className="h-4 w-4 text-navy-800" aria-hidden="true" />
              Tauri 2 Desktop Shell
            </div>
            <p className="mt-2 font-serif text-xl font-semibold text-navy-900">
              {data.tauri_scaffold_present ? "Scaffold Ready" : "Missing"}
            </p>
            <p className="mt-1 text-xs text-slate-600">
              Offline ready: {data.offline_ready ? "Yes" : "Run setup-windows-offline.ps1"}
            </p>
          </div>
        </section>
      )}

      {data && (
        <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-6">
          <h2 className="flex items-center gap-2 font-serif text-lg font-semibold text-navy-900">
            <Terminal className="h-5 w-5 text-gold-600" aria-hidden="true" />
            Windows 11 Local Setup Commands (Zero Docker)
          </h2>
          <p className="text-xs text-slate-600">{data.desktop_binary_note}</p>
          <p className="text-xs text-slate-600">
            Configured Offline Data Directory:{" "}
            <code className="rounded bg-slate-100 px-1.5 py-0.5">{data.offline_data_dir}</code>
          </p>
          <pre className="overflow-x-auto rounded-lg bg-navy-950 p-4 font-mono text-xs text-slate-100">
{`# 1. One-time Windows 11 offline setup (SQLite + local storage + admin + fictional demo data)
.\\scripts\\setup-windows-offline.ps1

# 2. Launch local offline app on http://127.0.0.1:5173
.\\scripts\\start-offline.ps1

# 3. Optional local open-weight model (Qwen Instruct via Ollama)
ollama serve
ollama pull qwen2.5:7b-instruct

# 4. Optional native .exe / .msi installer (requires Rust/Cargo + WebView2)
winget install Rustlang.Rustup
cd desktop && tauri build`}
          </pre>
        </section>
      )}

      <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-6">
        <h2 className="flex items-center gap-2 font-serif text-lg font-semibold text-navy-900">
          <Upload className="h-5 w-5 text-gold-600" aria-hidden="true" />
          Import Ed25519-Signed Offline Knowledge Package (.zip)
        </h2>
        <p className="text-xs text-slate-600">
          Import verified legal updates published from the Online Admin Console without internet
          access. Packages with invalid signatures or tampered SHA-256 hashes are strictly rejected.
        </p>

        {!user || !isAdminPanelUser ? (
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950">
            Sign in as a local administrator (<code>offline.admin@bharatlaw.local</code>) or
            reviewer to import signed offline knowledge packages.
          </div>
        ) : (
          <form onSubmit={(e) => void handleImport(e)} className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label htmlFor="offline-zip" className="block text-xs font-medium text-slate-700">
                  Signed Package ZIP
                </label>
                <input
                  id="offline-zip"
                  type="file"
                  accept=".zip"
                  required
                  onChange={(e) => setZipFile(e.target.files?.[0] ?? null)}
                  className="mt-1 w-full text-xs"
                />
              </div>
              <div>
                <label htmlFor="offline-sha" className="block text-xs font-medium text-slate-700">
                  Expected Bundle SHA-256 (64 hex)
                </label>
                <input
                  id="offline-sha"
                  type="text"
                  required
                  value={expectedHash}
                  onChange={(e) => setExpectedHash(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 font-mono text-xs"
                />
              </div>
              <div>
                <label htmlFor="offline-pubkey" className="block text-xs font-medium text-slate-700">
                  Ed25519 Public Key (Base64)
                </label>
                <input
                  id="offline-pubkey"
                  type="text"
                  required
                  value={pubKey}
                  onChange={(e) => setPubKey(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 font-mono text-xs"
                />
              </div>
            </div>
            <button
              type="submit"
              disabled={isImporting}
              className="rounded-lg bg-navy-900 px-4 py-2 text-xs font-semibold text-white hover:bg-navy-800 disabled:opacity-60"
            >
              {isImporting ? "Verifying & Importing..." : "Verify Signature & Import Offline"}
            </button>
          </form>
        )}

        {errorMsg && (
          <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-900">
            {errorMsg}
          </div>
        )}
        {importRes && (
          <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-950">
            <span className="inline-flex items-center gap-1.5 font-semibold">
              <CheckCircle2 className="h-4 w-4 text-emerald-700" aria-hidden="true" />
              Imported {importRes.package_id}: {importRes.imported_documents} doc(s),{" "}
              {importRes.imported_chunks} chunk(s), skipped {importRes.skipped_documents} dup(s).
            </span>
          </div>
        )}
      </section>
    </div>
  );
}
