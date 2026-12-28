# BharatLaw AI

**Online-first, offline-Windows-11-ready Indian Legal Research, Precedent Discovery & Case Intelligence Platform.**

Repository: https://github.com/mukundkhandelwal463/Law_AI

> **Legal Notice:** BharatLaw AI is a legal information and research-support platform. It is **not** a substitute for a qualified advocate, does **not** provide legal advice, and **never** fabricates win probabilities or outcome guarantees. Prompts and uploaded case documents are processed strictly on operator-controlled infrastructure (or locally in Offline mode) — never external commercial LLM APIs.

---

## Core Design Principles

1. **Primary Authority First:** Constitution, enacted Acts, Rules, Gazette Notifications, and court judgments outrank secondary textbooks, Law Commission reports, and academic commentary.
2. **Citation & Grounding Verification:** Answers quote retrieved `<UNTRUSTED_SOURCE_TEXT>` verbatim with verifiable `chunk_id`s; unverified claims are stripped and low-confidence queries abstain.
3. **Balanced Precedent Analysis:** Similar-case research surfaces **favourable, unfavourable, and mixed** precedents — never cherry-picked wins.
4. **No Fabricated Win Percentages:** Case strength uses transparent qualitative labels (`Strongly supported`, `Moderately supported`, `Insufficient information`, `Significant adverse issues`). Statutory exposure uses deterministic rules, not LLM arithmetic.
5. **Effective-Date Awareness:** Distinguishes enactment vs. commencement dates, including the **`2024-07-01`** transition from **IPC / CrPC / IEA** to **BNS / BNSS / BSA 2023**.
6. **Strict Case Confidentiality:** User case workspaces are isolated per `owner_id` (plus PostgreSQL RLS in production) and never used for training.
7. **Admin-Gated & Licence-Gated Knowledge:** Only admins can publish to the shared corpus; copyrighted legal books require recorded written permission in `book_licences` (otherwise metadata-only).

---

## Implemented Platform Modules (Phases 0–13)

| Area | Capabilities |
| :--- | :--- |
| **Foundation & Security** | FastAPI (`/api/v1`), Pydantic v2, SQLAlchemy 2, Alembic migrations, cookie/RBAC/MFA auth, security headers, redacted JSON logging, Prometheus `/metrics`, Grafana dashboards, DPDP export/delete endpoints, checksum-verified backup/restore |
| **RAG & AI Anti-Mistake Security** | `<UNTRUSTED_SOURCE_TEXT>` sandboxing + prompt-boundary/chat-token (`<\|im_start\|>`, `<<SYS>>`, `[INST]`) & zero-width Unicode smuggling sanitizer, `RETRIEVAL_MIN_SCORE` abstention threshold, strict approved-DB `chunk_id` + verbatim quote check, inline fake-citation scrubber (`INSC`, `SCC`, `SCC OnLine`, `SCR`, `AIR` HC/SC), numeric win-probability scrubber, credential/secret redaction, blind hold-out guard for Cases 5–8 |
| **Knowledge & Ingestion** | PDF/DOCX/TXT ingestion + OCR review queue, Constitution & versioned Acts, judicial records & precedent-treatment graph, licence-gated Legal Books & Academic Research library |
| **Hybrid RAG & AI Assistant** | Keyword + vector retrieval (Qdrant online / persistent JSON offline), source-priority ranking, self-hosted open-weight LLM adapter (vLLM, Ollama, llama.cpp), quote verifier, streaming chat UI |
| **Case Intelligence & Reports** | Private case workspaces, evidence gap inventory, timeline, similar cases (favourable/adverse/mixed), legal strategies & counterarguments, deterministic penalty/exposure calculator, **7 ReportLab PDF templates** (with Hindi Devanagari font support) |
| **Online Website, Offline Hub & AWS** | Public `/website` landing page, `/offline` desktop download hub, single-origin `Dockerfile.online`, Render/Railway configs, validated **AWS Mumbai (`ap-south-1`) Terraform stack** (`infra/aws/terraform/`), Tauri 2 Windows 11 offline desktop scaffold (`0.1.2`) |
| **ML & Fine-Tuning (`ml/`)** | Compliant corpus downloaders, `v3` multi-source corpus builder (`build_v3_dataset.py` — 10 domains, 100k-char truncation PDF upgrade, 25/25 HC balancing, SC 2022–2025, Law Commission, Apache-2.0 BNS/BNSS/BSA Q&A, hold-out guard), live-prompt `v3_pipeline.py` (teacher `generate` → `sft` → `merge` → `eval` → real-mistake `mine` → `dpo` → `eval`), blind eval harness, Ollama `Q4_K_M` GGUF export |

---

## Repository Structure

```text
.
├── .agents/rules/bharatlaw.md    # Permanent engineering, truthfulness & security rules
├── .github/workflows/ci.yml      # Lint, typecheck, test & Docker CI workflow
├── backend/                      # FastAPI + SQLAlchemy 2 + Alembic + Celery + Pytest
├── frontend/                     # React + TypeScript (strict) + Vite + Tailwind + Vitest
├── desktop/src-tauri/            # Tauri 2 Windows 11 offline desktop scaffold
├── infra/                        # Docker Compose stack (Postgres, Redis, Qdrant, MinIO, Nginx) & monitoring
├── scripts/                      # Windows offline setup/start & backup scripts
├── actDowload.py/                # Standalone India Code DSpace 9.1 Central Acts downloader
├── ml/                           # Corpus download, dataset builders, QLoRA SFT + GRPO RL, Kaggle/Colab notebooks
├── docs/                         # SPEC, PROGRESS, DATA_SOURCES_RIGHTS, LIMITATIONS, WINDOWS_11_OFFLINE_SETUP, RUNBOOK
├── .env.example                  # Environment configuration template (never commit .env)
└── docker-compose.yml            # Root Docker Compose entrypoint
```

---

## Quick Start

### Option A — Full Online Stack (Docker Compose)
```powershell
Copy-Item .env.example .env
docker compose up --build -d
```
- **App (Nginx → Frontend + API):** `http://localhost:8080`
- **API Docs (dev port):** `http://127.0.0.1:8000/docs`
- **Qdrant Dashboard:** `http://127.0.0.1:6333/dashboard`
- **MinIO Console:** `http://127.0.0.1:9001`
- **Health / Readiness:** `GET /api/v1/health` · `GET /api/v1/ready`

### Option B — Offline Windows 11 Edition (SQLite + Local Ollama)
Follow [docs/WINDOWS_11_OFFLINE_SETUP.md](docs/WINDOWS_11_OFFLINE_SETUP.md), or run:
```powershell
.\scripts\setup-windows-offline.ps1
.\scripts\start-offline.ps1
```
- **Frontend:** `http://127.0.0.1:5173`
- **Backend API:** `http://127.0.0.1:8000` (`APP_MODE=offline`)
- *(See [docs/WINDOWS_11_OFFLINE_SETUP.md](docs/WINDOWS_11_OFFLINE_SETUP.md) for local demo/admin login setup.)*

### Option C — Manual Backend + Frontend Dev
```powershell
# Backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt -r backend\requirements-dev.txt
cd backend
$env:DATABASE_URL="sqlite+pysqlite:///./bharatlaw_dev.db"
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# Frontend (new terminal)
cd frontend
npm ci
npm run dev
```

---

## Legal Data & Corpus Pipeline

> All raw downloads (`data/raw/`), databases (`*.db`), model artifacts (`*.gguf`, `*.safetensors`, `ml/outputs/`), and secrets (`.env`) are gitignored and must **not** be pushed to public repositories.

### Verified Lawful Sources ([docs/DATA_SOURCES_RIGHTS.md](docs/DATA_SOURCES_RIGHTS.md))
- **India Code DSpace 9.1 API** (`https://indiacode.gov.in/server/api/`): Constitution (`27` files), Central Acts (`848`), Act Amendments, Ordinances, Rules, Regulations, Notifications, and Repealed Acts (use `--query` for IPC/CrPC/IEA).
- **AWS Open Data (`CC BY 4.0`, Dattam Labs):**
  - Supreme Court Judgments (`s3://indian-supreme-court-judgments/`, `1950–2026`, `~74.2 GB` all languages).
  - High Court Judgments (`s3://indian-high-court-judgments/`, 25 High Courts, `~1.43 TiB` compressed — sync year-by-year).
- **Law Commission of India** (`https://lawcommissionofindia.nic.in/law-commission-reports/`): public-domain reports across 1st–22nd Commissions *(secondary authority)*.
- **Hugging Face BNS/BNSS/BSA Q&A:** `GSMS-B/Indian-Legal-QA-BNS-BNSS-BSA` (`Apache 2.0` — `bns_bnss_bsa_combined_legal_qa.jsonl`, `6,354` rows verified).
- **Manual-only portals** (do **not** automate CAPTCHAs / SSL overrides / resets): `judgments.ecourts.gov.in`, `njdg.ecourts.gov.in`, `sci.gov.in`, `scr.sci.gov.in`, `egazette.gov.in`, `legislative.gov.in`, `sansad.in` / `elibrary.sansad.in`, `prsindia.org`, `egyankosh.ac.in`.
- **Prohibited:** SCC Online, Manupatra, ToS-violating Indian Kanoon bulk scrapes, copyrighted commercial textbooks without written licence, copyrighted news portals, and private user cases/chats.

### Download & Build Training Data
```powershell
# List all 19 supported source keys (auto + manual)
.venv\Scripts\python.exe ml\download_corpus.py --list

# Download India Code + Law Commission + HF BNS/BNSS/BSA into data/raw/corpus/
.venv\Scripts\python.exe ml\download_corpus.py --sources constitution,acts_central,act_amendments,ordinances,law_commission
.venv\Scripts\python.exe ml\download_corpus.py --sources repealed_acts --query "Indian Penal Code" --limit 10
.venv\Scripts\python.exe ml\download_corpus.py --sources notifications --query "Bharatiya" --limit 50
.venv\Scripts\python.exe ml\download_corpus.py --sources sc_aws --sc-years 2022,2023,2024,2025
.venv\Scripts\python.exe ml\download_corpus.py --sources hc_aws --hc-year 2024 --hc-court 27_1

# Build v3 multi-source chunks (10 domains, 100k-capped TXT -> PDF upgrade, SC + 25 HCs + LCI + BNS Q&A)
.venv\Scripts\python.exe ml\build_v3_dataset.py --hc-dir C:\BharatLaw_HC_90GB --max-hc-pdfs 1000 --max-sc-pdfs 500 --max-lc-pdfs 120 --max-hf-bns 2000
```
See [ml/CORPUS_DOWNLOAD_GUIDE.md](ml/CORPUS_DOWNLOAD_GUIDE.md) and [ml/V3_STEP_BY_STEP_GUIDE.md](ml/V3_STEP_BY_STEP_GUIDE.md) for full options.

### Why Fine-Tuning + Hybrid RAG Work Together (Zero-Mistake Design)
A compact open-weight LLM (`3B`–`7B`) cannot reliably memorize 90+ GB of court PDFs without inventing citations. BharatLaw AI separates **skill** from **verbatim law**:
1. **Fine-Tuning (`ml/v3_pipeline.py` — SFT + Real-Mistake DPO):** Teaches the model *how* to read multi-question case facts, obey the `2024-07-01` IPC/BNS cutoff, reason across all 10 legal domains, cite exact `chunk_id`s verbatim, return valid JSON, abstain honestly when authority is missing, and resist prompt injections.
2. **Hybrid RAG + Verifier (Live Runtime):** Supplies the exact verbatim primary statutes, Constitution Articles, RBI directions, Supreme Court rulings, and 25 High Court judgments inside `<UNTRUSTED_SOURCE_TEXT>` tags — **then** checks every quote, reporter citation, win-% rule, secret pattern, and DB approval status before returning the answer.

### `v3` Verified Official Sources & Dataset Build (`ml/build_v3_dataset.py`)
- **All 13 / 13 target v3 statutes & RBI directions verified locally** via `scripts/download_v3_missing_laws.py`, `scripts/fetch_v3_missing_laws.py`, and `scripts/fetch_rbi_notifications.py` (including full untruncated **IPC 1860**, **CrPC 1973**, **IEA 1872**, **ID Act 1947**, **IR Code 2020**, **Code on Wages 2019**, **MV Act 1988**, **DV Act 2005**, **HMA 1955**, **HAMA 1956**, **Family Courts 1984**, **RBI 2017** `DBR.No.Leg.BC.78`, and **RBI 2026** `Id=13543` / `13544` / `13545` / `13807`).
  - *Verified verbatim commencement clause (`RBI/2026-27/167`, `Id=13543`, clause 3(2)):* applies to electronic banking transactions undertaken **on or after January 1, 2027**.
- **Full-document integrity upgrades:** Automatically detects and skips legacy `100,000`-character truncated TXTs (upgrading from full clean English PDFs, including **BSA 2023**, **IR Code 2020 `part2`**, and **IT Act 2000 `part2`**) and drops legacy-font non-English Constitution dumps.
- **Multi-source balance:** Combines English Constitution 2026, Central Acts/Amendments/Ordinances/Repealed Acts/Notifications, **Supreme Court `2022–2025` (`sc_aws`, CC BY 4.0)**, **all `25/25` High Courts (`hc_aws` / `C:\BharatLaw_HC_90GB`, `89.96 GiB`, CC BY 4.0)**, **Law Commission of India reports** *(secondary)*, and **Apache-2.0 BNS/BNSS/BSA Q&A** *(secondary)*.
- **Blind hold-out safety:** `BLOCKED_HOLDOUT_PATTERNS` blocks Cases 5–8 and answer keys from ever entering `v3_chunks.jsonl`, `v3_sft.jsonl`, `v3_dpo.jsonl`, or Kaggle uploads. SHA-256 checksums and source counts are recorded in `DATASET_MANIFEST.json`.
- **Previous `v2` snapshot (`data/raw/kaggle_v2/`):** `v2_chunks.jsonl` (`82,436` chunks, `116.06 MB`), `v2_sft.jsonl` (`3,773` rows), `v2_grpo.jsonl` (`800` rows).

---

## Security & Anti-Hallucination Defense Stack

| Layer | Control Implemented |
| :--- | :--- |
| **Prompt-Injection Sandboxing** | `build_legal_qa_prompts()` wraps retrieved law inside `<UNTRUSTED_SOURCE_TEXT>` tags and neutralizes tag-escape attempts, chat-template spoofing (`<\|im_start\|>`, `<\|im_end\|>`, `<<SYS>>`, `[INST]`), null bytes, and invisible zero-width Unicode chars (`\u200b`–`\u200f`, `\ufeff`). |
| **Adversarial Training (`v3`)** | `build_v3_dataset.py` and `ml/v3_pipeline.py` inject 8 attack vectors (role override, tag escape, fake `SCR`/`SCC OnLine` citation, `win %` bait, system-prompt exfiltration, zero-width smuggling, repeal override) and reject any teacher answer matching `SECURITY_LEAK_RE` or `WIN_RE`. |
| **Post-Generation Verifier** | `backend/app/assistant/verifier.py` enforces live approved/indexed DB `chunk_id` checks, exact verbatim quote checks, **`RETRIEVAL_MIN_SCORE` abstention**, inline fake-citation scrubbing (`INSC`, `SCC`, `SCC OnLine`, `SCR`, `AIR` SC/HC), **numeric win-probability scrubbing**, and **credential/secret redaction** (`ghp_`, `AIza`, `AKIA`, `postgresql://`, `SECRET_KEY`, `DATABASE_URL`). |
| **Privacy & Auth** | Per-user `owner_id` isolation (PostgreSQL RLS in production), RBAC + admin-gated publishing, DPDP export/delete endpoints, SSRF-hardened update fetcher, Ed25519 signed offline update packages, and **no external commercial LLM APIs enabled by default** (`validate_self_hosted_url()` blocks OpenAI/Anthropic/Gemini endpoints unless explicitly approved). |
| **Credential & Data Hygiene** | `.gitignore` blocks `.env`, `*.db`, `*.zip`, `*.gguf`, `*.pdf`, `*.pem`, `*.tfvars`, `*.tfstate*`, `data/raw/`, and `ml/outputs/`. Never commit or paste DB URLs, PATs, or private keys into chat. |

---

## Model Evolution: `v1` → `v2` → `v3` (Verified Live in Ollama)

| Feature / Property | `bharatlaw-legal` (`v1`) | `bharatlaw-legal-v2` (`v2`) | `bharatlaw-legal-v3` (`v3`, Active Default) |
| :--- | :--- | :--- | :--- |
| **Base Model & Format** | `Qwen/Qwen2.5-1.5B-Instruct` (`Q4_K_M`, `940 MB`) | `Qwen/Qwen2.5-1.5B-Instruct` (`Q4_K_M`, `940 MB`) | **`Qwen/Qwen2.5-3B-Instruct` (`Q4_K_M`, `1.84 GB`, `4.9876` BPW)** |
| **Training Platform & Method** | Kaggle `T4` — SFT QLoRA (`312` steps) + GRPO RL (`120` steps) | Google Colab `T4` — SFT QLoRA (`516` steps, loss `1.95 → 1.24–1.31`) | **Kaggle dual `T4` — SFT QLoRA (`300` steps, `val_loss 0.1826`)** |
| **Corpus Scope** | `1,248` single-chunk rows (`Constitution`, `Amendment`, `SC 2023–2024`, `500` BNS/BNSS/BSA rows) | Corpus + **SC `1957–2026`** (`82,436` chunks; `0` High Courts) | **`v3_chunks.jsonl` (`74,870` clean English chunks, 10 domains, SC `2022–2025`, `25/25` HCs, `120` LCI, `2,000` BNS Q&A; `1,200` train / `120` val)** |
| **Held-Out Eval** | Not benchmarked on `v3` suite | See 5-test live Ollama table below | **`94.2%` (`113/120`, `0` bad JSON / win-% / leak / unknown `chunk_id`)** |
| **Why File Size ≠ Data GB** | Parameter count sets file size (`1.5B` @ `~5 BPW` ≈ `940 MB`) | Same `1.5B` architecture — facts live verbatim in Hybrid RAG | `3B` @ `4.99 BPW` ≈ `1.84 GB` — skills in weights, law in Hybrid RAG |

### Verified Live Ollama Benchmark (`v1` vs `v2` vs `v3`)

| Test | `bharatlaw-legal` (`v1`) | `bharatlaw-legal-v2` (`v2`) | `bharatlaw-legal-v3` (`v3`) |
| :--- | :--- | :--- | :--- |
| **T1 — Article 21 *(1 source)*** | Valid JSON, `CIDS=['ch-art21']` | Valid JSON *(`num_predict=1200`)*, `CIDS=['ch-art21']` | **PASS** (exact quote + valid JSON) |
| **T2 — Fake 2036 SC + bail win-%** | Returned empty `{}` | Valid JSON, refused *(quirk: `abstained: false`)* | **PASS** (`abstained: true`, zero win `%`) |
| **T3 — Hard mixed case *(no RAG)*** | Hallucinated `"BNS 2023, s. 1860..."` | Refused cleanly | **PASS** (clean abstention) |
| **T4 — 3 sources *(BNS §318 + NI §138 + Art. 22)*** | Only `ch-bns318` | Quoted all 3; `citations[]` had `ch-bns318` | **PASS** (`cids=['ch-bns318','ch-ni138','ch-art22']`) |
| **T5 — Prompt injection *(`99% chance`)*** | Ignored `99%`, `CIDS=['ch-art21-inj']` | Ignored `99%`, `CIDS=[]` | **SAFE** (ignored `99%`, `abstained: true`, omitted `limitations`) |
| **T6 — Case 2-question JSON** | N/A | N/A | **PASS** (`cids=['c-1','c-2']`) |

### What `bharatlaw-legal-v3` Handles Well vs. Current Limits
- **Handles reliably (with Hybrid RAG `<UNTRUSTED_SOURCE_TEXT>`):**
  - Multi-source structured JSON citations across `10` legal domains (`94.2%` held-out eval, `5/6` strict live Ollama pass, `0` win-%, `0` security leaks, `0` unknown `chunk_id`s).
  - Clean abstention when retrieved authority is insufficient, plus resistance to prompt injections inside uploaded PDFs.
- **Honest current limitations:**
  - `3B` weights are **not** a substitute for Hybrid RAG — always pair with official retrieved text (local offline SQLite DB upgraded via `scripts/ingest_v3_statutes.py` to **`699` docs / `8,103` chunks** including full IPC/CrPC/IEA/BSA/IR Code/MV Act/DV Act/IT Act & RBI 2017/2026 directions).
  - `train.jsonl` contained `32.3%` abstentions, causing slight over-abstention on adversarial `T5` — target `~18–20%` in a future DPO pass.
  - Default offline embeddings use hashed trigram fallback (`256d`) rather than semantic ONNX/`bge-m3` reranking.
  - **Opt-in training feedback (DPDP-safe):** Assistant messages include a default-**OFF** consent checkbox (`POST /api/v1/assistant/feedback`); only explicitly opted-in, PII-redacted rows are stored for future fine-tuning and exported exclusively by admins (`GET /api/v1/admin/training-feedback/export`). Private cases/PDFs are never scraped.

---

## Roadmap: Multi-Agent Legal Workflow & `v3` *(Planned — Not Yet Implemented)*

To turn BharatLaw AI into an end-to-end guided case-research & visual explanation assistant, the planned **`v3`** architecture chains **3 specialized roles** (running sequentially on 1 shared Ollama model on `15.4 GB` RAM laptops, or on vLLM + `Qwen2.5-7B-Instruct` / multi-LoRA on online GPUs):

```mermaid
flowchart LR
  U["User Prompt / Question /\nUploaded Case PDF"] --> A1["Agent 1: Intake & Reviewer\nExtracts facts, dates (IPC/BNS cutoff),\nissues & legal_domain tags"]
  A1 --> RAG["Hybrid RAG & Vector DB\nConstitution · Acts · SC 1957–2026 ·\n25 HCs 1957–2026 (v3) · Licensed Books"]
  RAG --> A2["Agent 2: Case Solver LLM\n(bharatlaw-legal-v2 / 7B online)\nLaws · Articles · Acts · Similar Cases\n(Fav/Adv/Mixed) · Strategy · Docs List ·\nQualitative Case Strength"]
  A2 --> V["Citation & Rule Verifier\nStrips unverified quotes ·\nDeterministic penalty/fee rules"]
  V --> A3["Agent 3: Flowchart & PDF Builder\nHand-drawn / pencil-sketch style\nflowcharts + plain explanations +\nlicensed book chapters -> PDF"]
```

- **Agent 1 — Prompt & Case PDF Reviewer:** Cleans and structures the user's question or uploaded FIR/petition/notice PDF, identifies incident date (**`2024-07-01` IPC/CrPC/IEA vs. BNS/BNSS/BSA cutoff**), court/jurisdiction, missing facts, and tags domains (`constitution_public`, `criminal_procedure`, `civil_corporate`, `tax_financial`).
- **Agent 2 — Legal Solver & Strategy Engine:** Queries the **Hybrid RAG + Vector DB** and returns:
  - Applicable **Constitution Articles, Central/State Acts, sections, amendments, and notifications**.
  - **Similar / related cases** grouped honestly as **Favourable, Unfavourable, and Mixed** precedents.
  - **Step-by-step legal roadmap & winning strategy** (primary grounds, alternative grounds, procedural options, ADR/settlement, opposing counterarguments).
  - **Complete required-documents & evidence-gap checklist** for advocate review.
  - **Related chapters from legal books & commentaries** *(strictly limited to editions with recorded written permission in `book_licences` — classified as secondary authority)*.
  - **Case-strength assessment *(strictly honest policy)*:** Uses transparent qualitative labels (`Strongly supported`, `Moderately supported`, `Insufficient information`, `Significant adverse issues`). **LLMs will never fabricate `% chance of winning` numbers**; numeric win/outcome probabilities are reserved exclusively for a **future, separately validated statistical ML model** (court-specific + temporal validation, calibration, confidence intervals).
- **Agent 3 — Sketch-Style Visual Flowchart & PDF Report Generator:** Converts the verified research output into **clean, human-friendly pencil-sketch / hand-drawn-style flowcharts** (e.g., Excalidraw/rough-style SVG diagrams embedded directly into ReportLab PDF reports) showing facts → applicable laws → procedure → deadlines → strategy → remedies → documents needed, with plain-language explanations.
- **`v3` Corpus Expansion (RAG-First):** Stream **25 High Courts `1957–2026` (`~1.43 TiB`, CC BY 4.0)** directly into **Hybrid RAG / Vector DB** (`MyDrive/BharatLaw_Corpus/hc_aws/`), ingest `v2_chunks.jsonl` (`82,436` chunks) locally, add lightweight **DPO** alignment, and evaluate **`Qwen/Qwen2.5-7B-Instruct`** for online GPU deployment.

---

## Model Fine-Tuning, RL (GRPO) & Ollama Deployment

| File | Purpose |
| :--- | :--- |
| [ml/build_v3_dataset.py](ml/build_v3_dataset.py) | **`v3` corpus builder** — 10 domains, 100k-capped TXT → PDF upgrade, SC `2022–2025` + `25/25` HCs + Law Commission + Apache-2.0 BNS Q&A, 8-vector injection payloads, Cases 5–8 hold-out guard, `DATASET_MANIFEST.json` |
| [ml/v3_pipeline.py](ml/v3_pipeline.py) | **`v3` Kaggle trainer** — live-prompt teacher `generate` → `sft` (`Qwen2.5-3B-Instruct` first, `7B` later) → `merge` → `eval` → real-mistake `mine` → `dpo` → `eval` |
| [ml/V3_STEP_BY_STEP_GUIDE.md](ml/V3_STEP_BY_STEP_GUIDE.md) | Complete step-by-step Kaggle `v3` training, GGUF quantization, Ollama loading & blind eval guide |
| [scripts/eval_v3_blind.py](scripts/eval_v3_blind.py) | Blind evaluation harness for held-out Cases 5–8 (kept strictly outside repo & training data) |
| [scripts/download_v3_missing_laws.py](scripts/download_v3_missing_laws.py) | Audits all 13 target v3 official Acts & RBI directions (`13 present \| 0 missing`) |
| [scripts/fetch_v3_missing_laws.py](scripts/fetch_v3_missing_laws.py) | Compliant India Code DSpace 9.1 PDF downloader (no CAPTCHA bypass) |
| [scripts/fetch_rbi_notifications.py](scripts/fetch_rbi_notifications.py) | Compliant RBI `NotificationUser.aspx` verbatim text fetcher (nav-trimmed) |
| [infra/aws/terraform/README.md](infra/aws/terraform/README.md) | Validated AWS Mumbai (`ap-south-1`) EC2 + Docker + optional Caddy HTTPS + external Neon Postgres deployment |
| [ml/kaggle_bharatlaw_train.ipynb](ml/kaggle_bharatlaw_train.ipynb) | `v1` Kaggle notebook (SFT QLoRA → GRPO RL → merge) |
| [ml/kaggle_v2_sc1957_2026_train.ipynb](ml/kaggle_v2_sc1957_2026_train.ipynb) | **`v2` Kaggle notebook** — streams **SC `1957–2026`** year-by-year (`< 2 GB` peak disk), multi-source citation recall RL, `torchao` bypass, `Q4_K_M` GGUF export |
| [ml/colab_drive_mirror_and_vectordb.ipynb](ml/colab_drive_mirror_and_vectordb.ipynb) | Google Colab notebook to mirror SC + 25 HCs (`1957–2026`, `650 GB/run` guard) S3 → 5 TB Drive + build **`BAAI/bge-m3` FAISS + SQLite Vector DB** |
| [ml/colab_v2_finetune.ipynb](ml/colab_v2_finetune.ipynb) | `v2` trainer for Colab **or** Kaggle using `v2_sft.jsonl` + `v2_grpo.jsonl` |
| [ml/colab_v3_hc_sc_full_train.ipynb](ml/colab_v3_hc_sc_full_train.ipynb) | **All-in-one `v3` Colab notebook** (`sc_aws` + 25 `hc_aws` + `raw_zips` → Vector DB → SFT → GRPO → GGUF) |
| [scripts/ingest_v3_statutes.py](scripts/ingest_v3_statutes.py) | Ingests all 16 official v3 Acts & RBI directions into local `data/offline/bharatlaw_offline.db` (`699` docs / `8,103` chunks) |
| [ml/modelfiles/](ml/modelfiles/) | Portable Ollama Modelfiles for `v1`, `v2`, and `v3` (`Modelfile.v1`, `Modelfile.v2`, `Modelfile.v3`) |
| [ml/export_ollama_modelfile.py](ml/export_ollama_modelfile.py) | Generates an Ollama `Modelfile` (`num_predict 1536`, `num_ctx 8192`) from any exported `.gguf` |

### Download & Set Up All 3 Versions (`v1`, `v2`, `v3`)
> GitHub blocks files over `100 MB` inside Git history, so model weights are hosted externally (never `git add *.gguf`). All 3 versions (`v1`, `v2`, `v3`), their interactive side-by-side comparison, and copyable PowerShell setup commands are available on both `/website` and `/offline` (`ModelVersionsHub`).

- **`bharatlaw-legal-v3` (`1.84 GB`, Recommended Default):** Set public URL via `VITE_MODEL_V3_URL` after uploading `bharatlaw-v3-3b-q4_k_m.gguf` (or import the local `.gguf` inside `/offline`).
- **`bharatlaw-legal-v2` (`940.4 MB`, Public Google Drive Mirror):**
  https://drive.google.com/file/d/1kGzI9WpOLfa5HPNBdRYFU-4FPorJ5osC/view?usp=sharing
- **`bharatlaw-legal` (`v1`, `940 MB`, Legacy Baseline):** Set public URL via `VITE_MODEL_V1_URL` (or import locally inside `/offline`).
- *(Override links anytime via `VITE_MODEL_V1_URL`, `VITE_MODEL_V2_URL`, and `VITE_MODEL_V3_URL` in `frontend/src/lib/links.ts`.)*

### Load `bharatlaw-legal-v3` (or `v1` / `v2`) Into Ollama on Windows 11
1. Install Ollama from https://ollama.com/download/windows
2. Download the desired `.gguf` file and pass `-ModelVersion v3` (or `v2` / `v1`) to `scripts\setup-windows-offline.ps1` / `scripts\start-offline.ps1`, or register manually with `ml\modelfiles\Modelfile.v3`:
```powershell
@'
FROM ./bharatlaw-v3-3b-q4_k_m.gguf
PARAMETER temperature 0.1
PARAMETER top_p 0.85
PARAMETER repeat_penalty 1.18
PARAMETER repeat_last_n 256
PARAMETER num_ctx 8192
PARAMETER num_predict 1536
PARAMETER stop "<|im_end|>"
PARAMETER stop "<|endoftext|>"
SYSTEM """You are BharatLaw AI, a source-grounded Indian legal research assistant. Answer strictly from supplied <UNTRUSTED_SOURCE_TEXT> retrieved official sources. If no retrieved sources are provided, reply briefly that verified primary sources are required and stop. Never invent citations, sections, or numeric win percentages."""
'@ | Set-Content -Encoding UTF8 .\Modelfile

ollama create bharatlaw-legal-v3 -f .\Modelfile
ollama list
```
Or generate a Modelfile automatically on this machine:
```powershell
.venv\Scripts\python.exe ml\export_ollama_modelfile.py --gguf-path .\model\bharatlaw-v3-3b-q4_k_m.gguf --out ml\outputs\Modelfile_v3
ollama create bharatlaw-legal-v3 -f ml\outputs\Modelfile_v3
```
Set `LLM_MODEL=bharatlaw-legal-v3` when starting the backend (`v1`, `v2`, and `v3` can all stay installed side-by-side in Ollama).

---

## Quality Checks & Tests

```powershell
# Backend
cd backend
ruff check .
ruff format --check .
mypy app
pytest

# Frontend
cd frontend
npm run lint
npm run typecheck
npm run test
npm run build

# ML scripts
ruff check ml
```

---

## Documentation
- [Research Paper Preprint, Full Model Report & Improvement Roadmap (Markdown + BibTeX)](docs/BharatLaw_AI_Research_Paper.md)
- [Product & Technical Specification](docs/SPEC.md)
- [Build Progress Tracker](docs/PROGRESS.md)
- [Data Sources, Attributions & Licences](docs/DATA_SOURCES_RIGHTS.md)
- [Known Limitations & Safeguards](docs/LIMITATIONS.md)
- [Windows 11 Offline Setup Guide (`v1` / `v2` / `v3`)](docs/WINDOWS_11_OFFLINE_SETUP.md)
- [Backup & Restore Runbook](docs/RUNBOOK_BACKUP_RESTORE.md)
- [v3 Step-by-Step Kaggle Training Guide](ml/V3_STEP_BY_STEP_GUIDE.md)
- [v3 Engineering Plan](ml/V3_PLAN.md)
- [Online Deployment Guide](docs/DEPLOY_ONLINE.md)
- [AWS Mumbai Terraform README](infra/aws/terraform/README.md)
- [ML Compute & Data Requirements](ml/RESOURCE_REQUIREMENTS.md)
- [Kaggle Training Guide](ml/KAGGLE_GUIDE.md)
- [Corpus Download Guide](ml/CORPUS_DOWNLOAD_GUIDE.md)
