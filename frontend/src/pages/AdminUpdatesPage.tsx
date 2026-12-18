import { FormEvent, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Cpu,
  Download,
  Package,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { Link, Navigate } from "react-router-dom";
import {
  adminBuildSignedPackage,
  adminRevokePackage,
  adminUpsertModel,
  ApiClientError,
  fetchAdminModels,
  fetchAdminPackages,
  fetchAdminUpdateRuns,
  getSignedPackageDownloadUrl,
  PackageVerificationResult,
  verifySignedPackage,
} from "../lib/api";
import { useAuth } from "../lib/useAuth";

export function AdminUpdatesPage() {
  const { user, isLoading } = useAuth();
  const queryClient = useQueryClient();
  const isFullAdmin = user?.role === "admin" || user?.role === "super_admin";

  const [pkgVersion, setPkgVersion] = useState("1.0.0");
  const [pkgEdition, setPkgEdition] = useState("online-v1/windows-offline-v1");
  const [verifyMap, setVerifyMap] = useState<Record<string, PackageVerificationResult>>({});
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [modelName, setModelName] = useState("");
  const [modelRole, setModelRole] = useState("llm_qa");
  const [modelProvider, setModelProvider] = useState("llama_cpp");
  const [modelFormat, setModelFormat] = useState("gguf");
  const [modelTag, setModelTag] = useState("q4_k_m");
  const [modelLicence, setModelLicence] = useState("Apache-2.0");

  const runsQuery = useQuery({
    queryKey: ["adminUpdateRuns"],
    queryFn: fetchAdminUpdateRuns,
    enabled: Boolean(isFullAdmin),
    retry: false,
  });
  const packagesQuery = useQuery({
    queryKey: ["adminPackages"],
    queryFn: fetchAdminPackages,
    enabled: Boolean(isFullAdmin),
    retry: false,
  });
  const modelsQuery = useQuery({
    queryKey: ["adminModels"],
    queryFn: fetchAdminModels,
    enabled: Boolean(isFullAdmin),
    retry: false,
  });

  if (isLoading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
        Verifying administrative permissions...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;

  if (!isFullAdmin) {
    return (
      <div
        role="alert"
        className="mx-auto max-w-xl rounded-2xl border border-red-200 bg-red-50 p-8 text-red-950"
      >
        <div className="flex items-center gap-3">
          <ShieldAlert className="h-6 w-6 text-red-700" aria-hidden="true" />
          <h1 className="font-serif text-xl font-semibold">403 — Access Denied</h1>
        </div>
        <p className="mt-2 text-sm">
          Administrator or Super Admin permissions are required to manage source updates, signed
          offline packages, and the open-weight model catalogue.
        </p>
      </div>
    );
  }

  async function handleBuildPackage(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const built = await adminBuildSignedPackage({
        version: pkgVersion,
        edition_compatibility: pkgEdition,
      });
      await queryClient.invalidateQueries({ queryKey: ["adminPackages"] });
      setStatusMsg(
        `Signed package ${built.package_id} created (${built.document_count} approved docs, Ed25519).`
      );
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Package signing failed.");
    }
  }

  async function handleVerify(pkgId: string) {
    setErrorMsg(null);
    try {
      const res = await verifySignedPackage(pkgId);
      setVerifyMap((prev) => ({ ...prev, [pkgId]: res }));
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Package verification failed.");
    }
  }

  async function handleRevoke(pkgId: string) {
    setErrorMsg(null);
    try {
      await adminRevokePackage(pkgId, "Superseded or revoked by administrator.");
      await queryClient.invalidateQueries({ queryKey: ["adminPackages"] });
      setStatusMsg("Package revoked.");
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Package revocation failed.");
    }
  }

  async function handleUpsertModel(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const saved = await adminUpsertModel({
        name: modelName,
        role: modelRole,
        provider: modelProvider,
        model_format: modelFormat,
        version_tag: modelTag,
        licence: modelLicence,
        offline_compatible: true,
        supports_hindi: true,
      });
      setModelName("");
      await queryClient.invalidateQueries({ queryKey: ["adminModels"] });
      setStatusMsg(`Registered pinned model ${saved.name} (${saved.model_format}).`);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Failed to save model entry.");
    }
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-navy-800 bg-navy-900 p-6 text-white">
        <div>
          <p className="text-xs uppercase tracking-wider text-gold-400">
            Phase 12 · Offline-Ready Release Pipeline
          </p>
          <h1 className="mt-1 font-serif text-2xl font-semibold">
            Source Updates, Signed Packages &amp; Model Catalogue
          </h1>
          <p className="mt-1 text-xs text-slate-300">
            Scheduled official-source discoveries always enter <code>in_review</code>. Signed ZIP
            packages bundle approved corpus records only (zero private user data).
          </p>
        </div>
        <Link
          to="/admin"
          className="rounded-lg border border-gold-400 px-4 py-2 text-xs font-semibold text-gold-300 hover:bg-navy-800"
        >
          &larr; Back to Admin Centre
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

      <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-6">
        <h2 className="flex items-center gap-2 font-serif text-lg font-semibold text-navy-900">
          <Package className="h-5 w-5 text-gold-600" aria-hidden="true" />
          Ed25519 Signed Offline Knowledge Packages
        </h2>
        <form
          onSubmit={(e) => void handleBuildPackage(e)}
          className="grid gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4 sm:grid-cols-4"
        >
          <div>
            <label htmlFor="pkg-version" className="block text-xs font-medium text-slate-700">
              Package Version
            </label>
            <input
              id="pkg-version"
              type="text"
              required
              value={pkgVersion}
              onChange={(e) => setPkgVersion(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
            />
          </div>
          <div className="sm:col-span-2">
            <label htmlFor="pkg-edition" className="block text-xs font-medium text-slate-700">
              Edition Compatibility
            </label>
            <input
              id="pkg-edition"
              type="text"
              required
              value={pkgEdition}
              onChange={(e) => setPkgEdition(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
            />
          </div>
          <div className="flex items-end">
            <button
              type="submit"
              className="w-full rounded-lg bg-navy-900 px-4 py-2 text-xs font-semibold text-white hover:bg-navy-800"
            >
              Build &amp; Sign Package
            </button>
          </div>
        </form>

        {packagesQuery.data && packagesQuery.data.length > 0 ? (
          <ul className="space-y-3">
            {packagesQuery.data.map((pkg) => {
              const verification = verifyMap[pkg.id];
              return (
                <li
                  key={pkg.id}
                  className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <p className="font-mono font-semibold text-navy-900">
                        {pkg.package_id} (v{pkg.version}) ·{" "}
                        <span className="uppercase">{pkg.status}</span>
                      </p>
                      <p className="text-slate-600">
                        {pkg.document_count} approved docs · {pkg.chunk_count} chunks · Bundle
                        SHA-256: <span className="font-mono">{pkg.bundle_sha256.slice(0, 14)}…</span>
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => void handleVerify(pkg.id)}
                        className="inline-flex items-center gap-1 rounded border border-emerald-700 bg-white px-3 py-1 font-semibold text-emerald-800 hover:bg-emerald-50"
                      >
                        <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                        Verify Signature
                      </button>
                      {pkg.status === "signed" && (
                        <>
                          <a
                            href={getSignedPackageDownloadUrl(pkg.id)}
                            className="inline-flex items-center gap-1 rounded border border-navy-800 bg-white px-3 py-1 font-semibold text-navy-900 hover:bg-navy-50"
                          >
                            <Download className="h-3.5 w-3.5" aria-hidden="true" />
                            Download ZIP
                          </a>
                          <button
                            type="button"
                            onClick={() => void handleRevoke(pkg.id)}
                            className="rounded border border-red-300 bg-red-50 px-3 py-1 font-semibold text-red-900 hover:bg-red-100"
                          >
                            Revoke
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                  {verification && (
                    <div
                      className={`rounded border p-2 ${
                        verification.valid
                          ? "border-emerald-300 bg-emerald-50 text-emerald-950"
                          : "border-red-300 bg-red-50 text-red-950"
                      }`}
                    >
                      <span className="inline-flex items-center gap-1 font-semibold">
                        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                        {verification.valid
                          ? `Verified Ed25519 + SHA-256 (${verification.verified_documents} docs)`
                          : `Verification Failed: ${verification.errors.join("; ")}`}
                      </span>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="text-xs text-slate-500">No signed knowledge packages built yet.</p>
        )}
      </section>

      <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-6">
        <h2 className="flex items-center gap-2 font-serif text-lg font-semibold text-navy-900">
          <Cpu className="h-5 w-5 text-gold-600" aria-hidden="true" />
          Pinned Open-Weight Model Catalogue
        </h2>
        <form
          onSubmit={(e) => void handleUpsertModel(e)}
          className="grid gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4 sm:grid-cols-6"
        >
          <input
            aria-label="Model Name"
            placeholder="e.g. Qwen2.5-7B-Instruct"
            required
            value={modelName}
            onChange={(e) => setModelName(e.target.value)}
            className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs sm:col-span-2"
          />
          <select
            aria-label="Model Role"
            value={modelRole}
            onChange={(e) => setModelRole(e.target.value)}
            className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
          >
            <option value="llm_qa">llm_qa</option>
            <option value="embedding">embedding</option>
            <option value="reranker">reranker</option>
            <option value="ocr">ocr</option>
          </select>
          <input
            aria-label="Model Format"
            placeholder="gguf / safetensors"
            value={modelFormat}
            onChange={(e) => setModelFormat(e.target.value)}
            className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
          />
          <input
            aria-label="Model Tag"
            placeholder="q4_k_m"
            value={modelTag}
            onChange={(e) => setModelTag(e.target.value)}
            className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
          />
          <button
            type="submit"
            className="rounded-lg bg-navy-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-navy-800"
          >
            Register Model
          </button>
          <input
            aria-label="Model Provider"
            placeholder="llama_cpp / vllm"
            value={modelProvider}
            onChange={(e) => setModelProvider(e.target.value)}
            className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs sm:col-span-2"
          />
          <input
            aria-label="Model Licence"
            placeholder="Apache-2.0"
            value={modelLicence}
            onChange={(e) => setModelLicence(e.target.value)}
            className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs sm:col-span-2"
          />
        </form>

        {modelsQuery.data && modelsQuery.data.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-500">
                <tr>
                  <th className="py-2 pr-4">Model</th>
                  <th className="py-2 pr-4">Role</th>
                  <th className="py-2 pr-4">Format</th>
                  <th className="py-2 pr-4">Provider</th>
                  <th className="py-2 pr-4">Licence</th>
                  <th className="py-2">Offline</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {modelsQuery.data.map((m) => (
                  <tr key={m.id}>
                    <td className="py-2 pr-4 font-semibold text-navy-900">
                      {m.name} ({m.version_tag})
                    </td>
                    <td className="py-2 pr-4">{m.role}</td>
                    <td className="py-2 pr-4 font-mono">{m.model_format}</td>
                    <td className="py-2 pr-4">{m.provider}</td>
                    <td className="py-2 pr-4">{m.licence}</td>
                    <td className="py-2">{m.offline_compatible ? "Yes" : "No"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-xs text-slate-500">No pinned open-weight models registered yet.</p>
        )}
      </section>

      <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-6">
        <h2 className="flex items-center gap-2 font-serif text-lg font-semibold text-navy-900">
          <RefreshCw className="h-5 w-5 text-gold-600" aria-hidden="true" />
          Approved Source Update Poll Runs
        </h2>
        {runsQuery.data && runsQuery.data.length > 0 ? (
          <ul className="space-y-2 text-xs">
            {runsQuery.data.map((run) => (
              <li
                key={run.id}
                className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-2.5"
              >
                <strong>{run.trigger_mode}</strong> · status: <strong>{run.status}</strong> ·
                discovered: {run.discovered_count} · staged into <code>in_review</code>:{" "}
                {run.staged_count} · skipped duplicates: {run.skipped_count}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-xs text-slate-500">No scheduled or manual source polls recorded yet.</p>
        )}
      </section>
    </div>
  );
}
