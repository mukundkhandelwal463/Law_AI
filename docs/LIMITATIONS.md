# BharatLaw AI — Known Limitations & Legal Safeguards

> **Updated:** December 28, 2026 (`main` @ `2511dfd`, `bharatlaw-legal-v3` default)

## 1. Platform Role Disclaimer
- BharatLaw AI is an Indian legal information, research, and case-preparation support tool.
- It is **not** a substitute for a qualified advocate enrolled under the Advocates Act, 1961, does **not** provide legal advice, and does **not** guarantee case outcomes.

## 2. Online & Offline Privacy Disclosure
- **Online Edition:** Prompts, uploaded case documents, and generated reports are processed and stored on operator-controlled infrastructure (never sent to external commercial LLM APIs by default; `validate_self_hosted_url()` blocks OpenAI/Anthropic/Gemini hosts unless explicitly enabled).
- **Offline Windows 11 Edition:** Runs locally using SQLite (`data/offline/bharatlaw_offline.db`), local disk storage, and local Ollama (`127.0.0.1:11434`) so privileged client files never leave the laptop.
- **Consent-First Feedback (DPDP Act, 2023):** `training_feedback` is strictly explicit, default-**OFF** opt-in per message with automatic PII/secret redaction (`redact_pii()`); private cases and uploaded PDFs are never scraped for model training.
- Privacy, consent, data export, and erasure workflows align with readiness for the **Digital Personal Data Protection Act, 2023** (Act No. 22 of 2023) and **DPDP Rules, 2025**, subject to qualified Indian legal review prior to commercial launch.

## 3. Honest Current Technical & Evaluation Limitations (`v3`)
- **Offline Retrieval Gap:** Local SQLite currently holds `699` docs / `8,103` chunks (`480` SC, `164` LCI, `45` legislation incl. 16 v3 targets, `8` notification, `2` constitution), with **`0` High Court judgments** ingested into SQLite yet (even though `946` HC judgments exist in `v3_chunks.jsonl`) and default **`local-hashed-bge-fallback-256d`** hashed trigram embeddings instead of semantic ONNX/`BAAI/bge-m3` + cross-encoder reranking.
- **Training-Data Skews Discovered in `v3Model/`:**
  - Pre-2024 criminal regime (`REGIME: IPC/CrPC/IEA`) appears in only **`9 / 654` (`1.4%`)** case training rows (`2` in `val.jsonl`).
  - Post-filter abstention skew is **`32.3%` in train / `37.5%` in val** (vs. `20%` target), explaining over-cautious refusal on injected `T5`.
  - Case training rows only cover **`1–2` questions** (`0` rows with `3–6` multi-part questions).
  - `tag_domains()` falls back to `constitution_public`, inflating it to **`69.2%`** (`51,817 / 74,870`) in `v3_chunks.jsonl`.
- **Residual Model Errors (`eval_sft.json`, `n=120`):** `quote_not_verbatim` occurred on **`6 / 75` (`8.0%`)** answerable rows, `cited_while_abstaining: 1`, `should_have_abstained: 1`. DPO alignment (`mine` → `dpo`) has not yet been executed.
- **Blind Cases 5–8 Status:** Prior desktop `0.1.1` `.exe` failed before `4ef0175` + `ingest_v3_statutes.py`; **blind re-evaluation on `2511dfd` + `8,103`-chunk DB + `v3` is pending**, and draft keys require practicing-advocate verification.
- **Language & Court Coverage:** Verified benchmarks are English-only; Hindi/Devanagari and Hinglish synthesis remain unbenchmarked. Hearing transcripts, oral recordings, pleadings, and district/tribunal records are frequently unavailable publicly.
- **OCR Quality & No Win Probabilities:** Scanned OCR documents require human review before entering published indexes. Similarity scores and qualitative labels (`Strongly supported`, `Moderately supported`, `Insufficient information`, `Significant adverse issues`) **never** represent numeric `% chance of winning`.

See [BharatLaw_AI_Research_Paper.md](BharatLaw_AI_Research_Paper.md) for the full empirical audit and prioritized `v3.1 → v4` roadmap.
