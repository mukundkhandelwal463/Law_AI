# BharatLaw AI — Build Progress

## Current Status
- **Active Phase:** Phase 7 — Books & Research Library (Awaiting Approval)
- **Last Verified Phase:** Phase 6 — Legal AI Assistant

## Phase Tracker
- [x] **Phase 0: Foundation** — Monorepo, `.agents/rules/bharatlaw.md`, `docs/SPEC.md`, Docker Compose, FastAPI `/api/v1/health` & `/ready`, React+TS shell, Alembic baseline, CI, README.
- [x] **Phase 1: Authentication & Roles** — Argon2id signup/login/logout, email verification, password reset, HttpOnly + CSRF sessions, TOTP MFA, rate limits, CLI admin seeder, RBAC (`403` on all admin routes for non-admins), immutable audit log, User Workspace & Admin Control Centre.
- [x] **Phase 2: Ingestion & Admin Review** — Source registry, magic-byte/size/EICAR validation, SHA-256 deduplication, ObjectStorage original preservation, permissive PDF (`pdfplumber`/`pypdfium2`), DOCX (`python-docx`), and confidence-gated OCR (`pytesseract`) extraction, ingestion jobs, side-by-side review UI, approve/publish/reject/withdraw/supersede workflow, and published-only corpus search.
- [x] **Phase 3: Constitution & Central Acts** — `acts`, `provisions`, `provision_versions`, `amendments`, `notifications`; deterministic structured parser; half-open `[effective_from, effective_to)` date resolution & missing-history warnings; 1 July 2024 BNS/BNSS/BSA vs. IPC/CrPC/IEA regime check; Constitution Explorer, Acts Browser, version comparison UI, and Admin Legislation parser.
- [x] **Phase 4: Judgments** — `courts`, `judgments`, `judgment_paragraphs`, `citations`, `treatments`, `import_checkpoints`; resumable, idempotent AWS Open Data / local SC importer with year filter & CC BY 4.0 attribution; paragraph anchors & PDF viewer; exact-phrase/Boolean/citation/statute search filters; reviewer-verified precedent treatments; Judgment Search, Detail Viewer & Admin Importer UI.
- [x] **Phase 5: Hybrid Retrieval & Benchmark** — `chunks` table + Alembic 0006; structure-aware chunker (Constitution articles, oversized Act sections repeating headings, 500–800 token judgment paragraph groups preserving `para_from..para_to`); `EmbeddingProvider` (`BGE-M3` HTTP + deterministic En/Hi fallback), `VectorStore` (`QdrantVectorStore` + `InMemoryVectorStore`), `SqlKeywordSearch` (PostgreSQL FTS + SQLite lexical scoring), and `RerankProvider`; query understanding (En/Hi detection, Article/Section/citation/date extraction, BNS/IPC 1 July 2024 warning); RRF hybrid retrieval with primary-before-secondary priority and status/date guards; `POST /api/v1/legal/search`, `/admin/documents/{id}/reindex`, `/admin/rag/benchmark`, CLI `run-retrieval-benchmark`; `eval/benchmark/retrieval_eval_v1.json`; `/research` UI and Admin Benchmark Runner.
- [x] **Phase 6: Legal AI Assistant** — `chat_sessions` & `chat_messages` (`0007_chat_sessions_messages`); self-hosted `OpenWeightHTTPProvider` (vLLM, Ollama, `llama.cpp` with private-host validation & timeout guard) + `LocalGroundedSynthesisLLMProvider`; hardened prompt assembly (`PROMPT_VERSION = "bharatlaw-legal-qa-v1.0"`) isolating `<UNTRUSTED_SOURCE_TEXT>` context; strict post-generation citation/quote/inline-case verifier forcing abstention on insufficient authority; `POST /api/v1/legal/ask`, `POST /api/v1/legal/ask/stream` (SSE), and owner-isolated `/api/v1/chat/sessions*`; `/assistant` frontend chat UI & conversation history.
- [ ] **Phase 7: Books & Research Library**
- [ ] **Phase 8: Private Case Workspace**
- [ ] **Phase 9: Similar Cases, Strategy & Exposure**
- [ ] **Phase 10: PDF Report Generation**
- [ ] **Phase 11: Security Hardening, Backups & Launch Readiness**
- [ ] **Phase 12: Automated Source Updates & Signed Packages**

## Log
- **2026-12-17**: Inspected empty workspace (`c:\Users\Mukund\PycharmProjects\legal`), verified local runtimes (Python 3.14.3, Node v24.15.0, Git 2.53.0, Docker CLI 29.3.0 / Compose v5.1.0; Docker daemon not running during initial check), and started Phase 0 foundation.
- **2026-12-18**: Completed Phase 0 Foundation (`ruff`, `mypy`, `pytest` 8/8, `eslint`, `tsc`, `vitest` 3/3, `vite build`, and `docker-compose config` all passed). Updated `DATA_SOURCES_RIGHTS.md` with official/third-party/commercial judgment source boundaries (e-SCR, eCourts, Indian Kanoon, SCC Online, Manupatra).
- **2026-12-18**: Completed Phase 1 Authentication & Roles (`ruff`, `mypy`, `pytest` 15/15, `eslint`, `tsc`, `vitest` 5/5, `vite build` all passed; Alembic 0001+0002 upgrade/downgrade verified; RBAC 403 acceptance gate verified).
- **2026-12-18**: Completed Phase 2 Ingestion & Admin Review (`ruff`, `mypy` 38 files, `pytest` 19/19, `eslint`, `tsc`, `vitest` 7/7, `vite build` all passed; Alembic 0001–0003 upgrade/downgrade verified).
- **2026-12-18**: Completed Phase 3 Constitution & Central Acts (`ruff`, `mypy` 44 files, `pytest` 23/23, `eslint`, `tsc`, `vitest` 8/8, `vite build` all passed; Alembic 0001–0004 upgrade/downgrade verified).
- **2026-12-18**: Completed Phase 4 Judgments (`ruff`, `mypy` 51 files, `pytest` 26/26 including 20-record SC PDF parity & idempotent rerun, `eslint`, `tsc`, `vitest` 9/9, `vite build` all passed; Alembic 0001–0005 upgrade/downgrade verified).
- **2026-12-18**: Completed Phase 5 Hybrid Retrieval & Benchmark (`ruff`, `mypy` 64 files, `pytest` 30/30, `eslint`, `tsc`, `vitest` 10/10, `vite build` all passed; Alembic 0001–0006 upgrade/downgrade verified).
- **2026-12-18**: Completed Phase 6 Legal AI Assistant (`ruff`, `mypy` 72 files, `pytest` 34/34, `eslint`, `tsc`, `vitest` 11/11, `vite build` all passed; Alembic 0001–0007 upgrade/downgrade verified).
