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
| **Knowledge & Ingestion** | PDF/DOCX/TXT ingestion + OCR review queue, Constitution & versioned Acts, judicial records & precedent-treatment graph, licence-gated Legal Books & Academic Research library |
| **Hybrid RAG & AI Assistant** | Keyword + vector retrieval (Qdrant online / persistent JSON offline), source-priority ranking, self-hosted open-weight LLM adapter (vLLM, Ollama, llama.cpp), quote verifier, streaming chat UI |
| **Case Intelligence & Reports** | Private case workspaces, evidence gap inventory, timeline, similar cases (favourable/adverse/mixed), legal strategies & counterarguments, deterministic penalty/exposure calculator, **7 ReportLab PDF templates** (with Hindi Devanagari font support) |
| **Updates & Offline Windows 11** | SSRF-hardened source update staging (`in_review`), **Ed25519 signed ZIP packages**, `APP_MODE=offline` without Redis/Qdrant/MinIO, Tauri 2 desktop scaffold, PowerShell setup & launch scripts |
| **UI** | Dark Codex/ChatGPT-inspired React + TypeScript (strict) + Vite + Tailwind collapsible sidebar shell with Light/Dark toggle |
| **ML & Fine-Tuning (`ml/`)** | Compliant corpus downloader, deduplicated multi-source dataset builder, **4-bit QLoRA SFT → GRPO RL** verifiable-reward scripts, Kaggle & Colab notebooks, Ollama `Q4_K_M` GGUF export |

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

# Build deduplicated Vector DB chunks + multi-source v2 SFT/GRPO JSONL (~140 MB total)
.venv\Scripts\python.exe ml\build_v2_kaggle_dataset.py
```
See [ml/CORPUS_DOWNLOAD_GUIDE.md](ml/CORPUS_DOWNLOAD_GUIDE.md) for full options.

Latest local dataset build (`ml/build_v2_kaggle_dataset.py`, verified):
- `v2_chunks.jsonl`: **`82,436` unique domain-tagged chunks** (`116.06 MB`)
- `v2_sft.jsonl`: **`3,773` rows** (`20.11 MB` — `3,123` multi-source grounded [`95` with prompt-injection payloads] + `650` abstention rows; `SCHEMA_OK=3773`, `WIN_LEAK=0`, `BAD_QUOTES=0`)
- `v2_grpo.jsonl`: **`800` stratified rows** (`4.39 MB` — `600` grounded + `200` abstention)

---

## Model Fine-Tuning, RL (GRPO) & Ollama Deployment

| File | Purpose |
| :--- | :--- |
| [ml/kaggle_bharatlaw_train.ipynb](ml/kaggle_bharatlaw_train.ipynb) | `v1` Kaggle notebook (SFT QLoRA → GRPO RL → merge) |
| [ml/kaggle_v2_sc1957_2026_train.ipynb](ml/kaggle_v2_sc1957_2026_train.ipynb) | **`v2` Kaggle notebook** — streams **SC `1957–2026`** year-by-year (`< 2 GB` peak disk), multi-source citation recall RL, `torchao` bypass, `Q4_K_M` GGUF export |
| [ml/colab_drive_mirror_and_vectordb.ipynb](ml/colab_drive_mirror_and_vectordb.ipynb) | Google Colab notebook to mirror SC + 25 HCs (`1957–2026`, `650 GB/run` guard) S3 → 5 TB Drive + build **`BAAI/bge-m3` FAISS + SQLite Vector DB** |
| [ml/colab_v2_finetune.ipynb](ml/colab_v2_finetune.ipynb) | `v2` trainer for Colab **or** Kaggle using `v2_sft.jsonl` + `v2_grpo.jsonl` |
| [ml/colab_v3_hc_sc_full_train.ipynb](ml/colab_v3_hc_sc_full_train.ipynb) | **All-in-one `v3` Colab notebook** (`sc_aws` + 25 `hc_aws` + `raw_zips` → Vector DB → SFT → GRPO → GGUF) |
| [ml/export_ollama_modelfile.py](ml/export_ollama_modelfile.py) | Generates an Ollama `Modelfile` from any exported `.gguf` |

### Load an Exported GGUF Into Ollama (Windows 11)
```powershell
.venv\Scripts\python.exe ml\export_ollama_modelfile.py --gguf-path C:\Users\Mukund\Downloads\bharatlaw-q4_k_m.gguf
ollama create bharatlaw-legal -f ml\outputs\Modelfile
```
Set `LLM_MODEL=bharatlaw-legal` when starting the backend to route `/api/v1/legal/ask` through your fine-tuned model.

> **Honest `v1` Evaluation Note:** Our first `1.5B` `v1` model (`bharatlaw-legal`, `940 MB Q4_K_M`, trained on `1,248` single-chunk rows) accurately cited **3/3 separate `chunk_id`s with verbatim quotes** when supplied `<UNTRUSTED_SOURCE_TEXT>` blocks, and refused fake future rulings and bail win percentages — **but hallucinated statutory details without RAG** (e.g., `"Section 21"`, `"Article 214"`, wrong NI Act §138 notice days). **Never query a `1.5B` model from memory for legal facts**; always pair it with **Hybrid RAG / Vector DB** verification.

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
- [Product & Technical Specification](docs/SPEC.md)
- [Build Progress Tracker](docs/PROGRESS.md)
- [Data Sources, Attributions & Licences](docs/DATA_SOURCES_RIGHTS.md)
- [Known Limitations & Safeguards](docs/LIMITATIONS.md)
- [Windows 11 Offline Setup Guide](docs/WINDOWS_11_OFFLINE_SETUP.md)
- [Backup & Restore Runbook](docs/RUNBOOK_BACKUP_RESTORE.md)
- [ML Compute & Data Requirements](ml/RESOURCE_REQUIREMENTS.md)
- [Kaggle Training Guide](ml/KAGGLE_GUIDE.md)
- [Corpus Download Guide](ml/CORPUS_DOWNLOAD_GUIDE.md)
