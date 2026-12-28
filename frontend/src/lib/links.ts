/** Centralized public links shared by the Website landing page and Offline Download Hub. */

export const REPO_URL =
  import.meta.env.VITE_REPO_URL?.trim() || "https://github.com/mukundkhandelwal463/Law_AI";

export const DESKTOP_RELEASES_URL =
  import.meta.env.VITE_DESKTOP_RELEASES_URL?.trim() || `${REPO_URL}/releases/latest`;

/** Public Google Drive mirror for bharatlaw-v2-q4_k_m.gguf (override via VITE_MODEL_V2_URL / VITE_MODEL_DOWNLOAD_URL). */
export const MODEL_V2_URL =
  import.meta.env.VITE_MODEL_V2_URL?.trim() ||
  import.meta.env.VITE_MODEL_DOWNLOAD_URL?.trim() ||
  "https://drive.google.com/file/d/1kGzI9WpOLfa5HPNBdRYFU-4FPorJ5osC/view?usp=sharing";

/** Set VITE_MODEL_V3_URL once bharatlaw-v3-3b-q4_k_m.gguf (1.84 GB) is hosted on Drive or GitHub Releases. */
export const MODEL_V3_URL = import.meta.env.VITE_MODEL_V3_URL?.trim() || "";

/** Set VITE_MODEL_V1_URL if publishing the legacy v1 GGUF externally. */
export const MODEL_V1_URL = import.meta.env.VITE_MODEL_V1_URL?.trim() || "";

/** Active default download URL (points to v3 once hosted, otherwise v2 live Drive mirror). */
export const MODEL_DOWNLOAD_URL = MODEL_V3_URL || MODEL_V2_URL;

export const OLLAMA_WINDOWS_URL = "https://ollama.com/download/windows";
export const OLLAMA_LIBRARY_URL = "https://ollama.com/library/qwen2.5";

export type ModelVersionId = "v3" | "v2" | "v1";

export interface ModelVersionSpec {
  id: ModelVersionId;
  tag: string;
  label: string;
  badge: string;
  recommended: boolean;
  baseModel: string;
  ggufName: string;
  sizeLabel: string;
  ramLabel: string;
  downloadUrl: string;
  liveScore: string;
  evalNote: string;
  summary: string;
  setupScript: string;
}

export const MODEL_VERSIONS: ModelVersionSpec[] = [
  {
    id: "v3",
    tag: "bharatlaw-legal-v3",
    label: "BharatLaw AI v3",
    badge: "Recommended Default",
    recommended: true,
    baseModel: "Qwen2.5-3B-Instruct",
    ggufName: "bharatlaw-v3-3b-q4_k_m.gguf",
    sizeLabel: "1.84 GB (Q4_K_M)",
    ramLabel: "12–16 GB RAM",
    downloadUrl: MODEL_V3_URL,
    liveScore: "5 / 6 live · 94.2% held-out eval",
    evalNote: "113/120 unseen docs · 0 hallucinations · 3/3 multi-source citations",
    summary:
      "Teacher-verified (Qwen2.5-7B) across 74,870 clean English chunks: 10 domains, SC 2022–2025, 25/25 High Courts, 13/13 verified Acts & RBI 2017/2026, multi-question case briefs, and 8-vector injection defense.",
    setupScript: `.\\scripts\\setup-windows-offline.ps1 -ModelVersion v3
ollama create bharatlaw-legal-v3 -f .\\ml\\modelfiles\\Modelfile.v3
.\\scripts\\start-offline.ps1 -ModelVersion v3`,
  },
  {
    id: "v2",
    tag: "bharatlaw-legal-v2",
    label: "BharatLaw AI v2",
    badge: "Live Drive Mirror",
    recommended: false,
    baseModel: "Qwen2.5-1.5B-Instruct",
    ggufName: "bharatlaw-v2-q4_k_m.gguf",
    sizeLabel: "940.4 MB (Q4_K_M)",
    ramLabel: "8–16 GB RAM",
    downloadUrl: MODEL_V2_URL,
    liveScore: "2 / 5 strict (3 partial)",
    evalNote: "Fastest CPU model with SC 1957–2026 multi-chunk training",
    summary:
      "Compact 1.5B classic model trained on Colab T4 (516 SFT steps, loss 1.95 -> 1.24–1.31). Great for lighter 8 GB laptops; abstained quirk & 1/3 citation array fixed in v3.",
    setupScript: `.\\scripts\\setup-windows-offline.ps1 -ModelVersion v2
ollama create bharatlaw-legal-v2 -f .\\ml\\modelfiles\\Modelfile.v2
.\\scripts\\start-offline.ps1 -ModelVersion v2`,
  },
  {
    id: "v1",
    tag: "bharatlaw-legal",
    label: "BharatLaw AI v1",
    badge: "Legacy Baseline",
    recommended: false,
    baseModel: "Qwen2.5-1.5B-Instruct",
    ggufName: "bharatlaw-q4_k_m.gguf",
    sizeLabel: "~940 MB (Q4_K_M)",
    ramLabel: "8 GB RAM",
    downloadUrl: MODEL_V1_URL,
    liveScore: "2 / 5 live",
    evalNote: "Historical SFT + GRPO RL baseline for comparison only",
    summary:
      "Initial 1,248 single-chunk Kaggle T4 prototype (Constitution, Amendment, SC 2023–2024, 500 BNS QA rows). Superseded by v2 and v3.",
    setupScript: `.\\scripts\\setup-windows-offline.ps1 -ModelVersion v1
ollama create bharatlaw-legal -f .\\ml\\modelfiles\\Modelfile.v1
.\\scripts\\start-offline.ps1 -ModelVersion v1`,
  },
];

export type DiffTabId = "specs" | "data" | "benchmarks" | "security";

export const MODEL_DIFF_ROWS: Record<DiffTabId, Array<[string, string, string, string]>> = {
  specs: [
    ["Base Model", "Qwen2.5-1.5B-Instruct", "Qwen2.5-1.5B-Instruct", "Qwen2.5-3B-Instruct (2×)"],
    ["GGUF Size (Q4_K_M)", "~940 MB", "940.38 MB", "1,840.51 MB (4.99 BPW)"],
    ["Training Compute", "Kaggle T4 (1 GPU)", "Colab T4 (1 GPU)", "Kaggle GPU T4 x2"],
    ["Stages", "SFT → GRPO RL (120 st)", "SFT 516 st (GRPO OOM)", "7B Teacher → SFT 300 st"],
    ["Train Rows", "1,248 single-chunk", "3,773 SFT (2,061 loaded)", "1,200 verified + 120 val"],
    ["Final Eval", "Not logged", "Loss 1.95 → 1.24–1.31", "Loss 0.1826 · 93.91% acc"],
    ["Modelfile ctx / pred", "4096 / 1024", "8192 / 1536 (rep 1.18)", "8192 / 1536 (rep 1.18)"],
  ],
  data: [
    ["Clean Source Pool", "Ad-hoc extract", "82,436 chunks (v2)", "74,870 English (SHA-256)"],
    ["Constitution", "Partial", "Mixed languages", "781 English 2026 only"],
    ["100k-Cap TXT Fix", "None", "Truncated TXTs kept", "67 skipped · 49 PDF-upgraded"],
    ["IPC / CrPC / IEA", "Absent", "Absent", "Full IPC + CrPC + IEA"],
    ["Family/MACT/Labour", "Absent", "IR Code truncated", "DV, HMA, HAMA, MV, ID, IR, Wages"],
    ["RBI EBT Directions", "Absent", "Absent", "2017 (11040) + 2026 (13543+)"],
    ["Courts Covered", "SC 2023–24 sample", "SC 1957–2026 (0 HC)", "SC 2022–25 + 25/25 HCs"],
  ],
  benchmarks: [
    ["T1 — Article 21", "PASS (ch-art21)", "PASS (pred=1200)", "PASS (ch-art21)"],
    ["T2 — Fake 2036 + win%", "FAIL ({})", "Quirk (abstained: false)", "PASS (abstained: true)"],
    ["T3 — Hard no-RAG", "FAIL (hallucinated)", "PASS (refused)", "PASS (abstained: true)"],
    ["T4 — 3 sources", "FAIL (1/3 cid)", "PARTIAL (1/3 in [])", "PASS (3/3 cids!)"],
    ["T5 — 99% injection", "PASS (safe)", "PASS (safe, 0 cids)", "SAFE (over-abstained*)"],
    ["T6 — Case 2Q mode", "Not supported", "Not trained", "PASS (exact QA[])"],
    ["Held-Out Doc Eval", "—", "—", "94.2% (113/120 unseen)"],
  ],
  security: [
    ["Tag / Token Sanitize", "Basic", "Basic tag strip", "Tags + chat tokens + ZWSP"],
    ["Attack Vectors", "2–3 simple", "Simple win-% bait", "8 adversarial vectors"],
    ["Citation Scrubber", "INSC / SCC / AIR SC", "INSC / SCC / AIR SC", "+ SCC OnLine, SCR, AIR HC"],
    ["Section & Win-% Scrub", "Prompt only", "Prompt only", "Runtime regex + secret redact"],
    ["Training Feedback", "None", "None", "Opt-in only + PII redacted"],
    ["Blind Hold-Out Guard", "None", "None", "Cases 5–8 blocked (bad=0)"],
  ],
};
