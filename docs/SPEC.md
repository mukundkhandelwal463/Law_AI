# BharatLaw AI — Product & Technical Specification

**Edition:** Online First, Offline-Ready (v1.0)  
**Target Domain:** Indian Legal Research, Precedent Discovery & Private Case Intelligence  

## 1. Core Promise & Hard Constraints

1. **Source Grounding**: Every legal statement shown to a user must trace to a stored, verified source passage. When stored sources do not support an answer, the system explicitly states so.
2. **Self-Hosted Open-Weight Models Only**: No external commercial LLM APIs. Inference (vLLM in production; Ollama / `llama.cpp` in dev) runs strictly inside a private network boundary.
3. **Admin-Controlled Corpus**: Only authorized administrators/reviewers may upload, verify, version, and publish official legal documents or licensed books. Normal users can never alter the shared legal knowledge base.
4. **Primary vs. Secondary Separation**: Primary legal authority (Constitution, Acts, rules, notifications, judgments/orders) is separated in storage, ranking, retrieval priority, and UI display from secondary commentary (books, journals, academic papers).
5. **Temporal Law Versioning**: Enactment, assent, publication, commencement, amendment, effective, repeal, and supersession dates are tracked separately. Queries and case analyses resolve the law applicable on the relevant incident/event date (e.g., BNS/BNSS/BSA 2023 effective 1 July 2024 vs. IPC 1860 / CrPC 1973 / Evidence Act 1872).
6. **Strict Case Isolation**: Private user case workspaces, documents, vectors, chats, and reports filter strictly by `owner_id` (plus PostgreSQL Row-Level Security) and never enter the shared knowledge base.
7. **Balanced Precedents & No Win Percentages**: Similar-case research surfaces favourable, unfavourable (adverse), and mixed judgments. No fabricated win probabilities or outcome guarantees.
8. **Lawful Strategy & Deterministic Exposure**: Strategies present lawful options only (never fabrication, concealment, or witness tampering). Statutory penalty/fine ranges derive from deterministic rule tables over verified provision versions—never free-form LLM arithmetic.

## 2. Technology Stack & Offline-Ready Boundaries

- **Frontend**: React + TypeScript (strict, no `any`) + Vite + Tailwind CSS + React Router + TanStack Query + React Hook Form + Zod + PDF.js + restrained Framer Motion. Navy/white palette with subtle gold accents.
- **Backend**: Python 3.12+ (pinned in Docker), FastAPI (`/api/v1`), Pydantic v2, SQLAlchemy 2, Alembic, Celery + Redis.
- **Persistence & Search**:
  - PostgreSQL (canonical relational records, users, cases, RLS, and initial full-text search behind `KeywordSearch`).
  - Qdrant (dense + sparse vector retrieval behind `VectorStore`).
  - S3-compatible object storage (MinIO locally, behind `ObjectStorage`) for original PDFs, case files, permissions, and generated reports.
- **AI & Documents**:
  - `LLMProvider` interface -> vLLM (GPU prod) / Ollama or `llama.cpp` (dev & future offline Windows).
  - Embeddings (`BGE-M3` configurable) + Reranker (`BGE` reranker interface).
  - Document parsing: `pdfplumber` / `pypdfium2` (permissive licences; `PyMuPDF` avoided by default due to AGPL-3.0), `python-docx`, Tesseract/PaddleOCR with confidence gating, ReportLab (with Devanagari/Hindi font embedding).
- **Operations**: Docker Compose, Nginx reverse proxy, Prometheus + Grafana, Pytest, Playwright, GitHub Actions CI.
- **Offline Compatibility**: Shared Pydantic schemas, domain logic, `LLMProvider`, `VectorStore`, `KeywordSearch`, and `ObjectStorage` interfaces enable a future Tauri 2 + local FastAPI + `llama.cpp` (GGUF) + SQLite desktop edition without rewriting business logic.

## 3. Roles & Access Control

- **Phase 1+ RBAC**: `user` (citizen/student), `advocate` (optional professional profile), `reviewer` (legal corpus verifier), `admin`, `super_admin`. Two-reviewer confirmation required for critical legal status transitions (repeal/supersession/withdrawal).
- **Auth Controls**: Argon2id passwords, HttpOnly/Secure session cookies + CSRF protection, rate limiting, admin TOTP MFA, audit logs on all administrative and sensitive actions.

## 4. Database Entity Map (Built Incrementally Across Phases)

- **Core/Auth (Phase 1)**: `users`, `sessions`, `audit_logs`
- **Sources & Ingestion (Phase 2)**: `sources`, `documents`, `ingestion_jobs`, `reviews`, `chunks`
- **Legislation & Constitution (Phase 3)**: `acts`, `provisions`, `provision_versions`, `amendments`, `notifications`
- **Judgments (Phase 4)**: `courts`, `judgments`, `citations`, `treatments`
- **Books & Research (Phase 7)**: `books`, `book_editions`, `book_chapters`, `book_licences`, `academic_publications`
- **Private Cases & Chat (Phases 8–10)**: `cases`, `case_parties`, `case_documents`, `case_facts`, `case_issues`, `case_events`, `case_evidence`, `analyses`, `similar_case_results`, `reports`, `chat_sessions`, `chat_messages`
- **Updates & Models (Phase 12)**: `model_catalogue`, `data_packages`

## 5. Phased Delivery Plan

- **Phase 0**: Foundation — Monorepo, Docker Compose (Postgres, Redis, Qdrant, MinIO, Nginx, Backend, Worker, Frontend), `/api/v1/health` & `/api/v1/ready`, React shell, Alembic baseline, lint/type/test/CI.
- **Phase 1**: Auth & Roles — Signup, verification, login/logout, password reset, Argon2id, RBAC, CLI admin seed, rate limits, audit log, dashboards.
- **Phase 2**: Ingestion & Admin Review — Upload validation, SHA-256 dedup, MinIO storage, extraction/OCR confidence check, Celery job status, side-by-side review UI.
- **Phase 3**: Constitution & Acts — Structured parser, `provision_versions` with effective/repeal dates, explorer UI, BNS/IPC event-date routing.
- **Phase 4**: Judgments — Idempotent AWS Open Data SC importer (CC BY 4.0 attribution), metadata, PDF viewer, paragraph anchors, filters.
- **Phase 5**: Retrieval — Legal-structure chunking, BGE-M3 embeddings, hybrid FTS + Qdrant + exact citation lookup, RRF, reranker, benchmark runner.
- **Phase 6**: Assistant — `LLMProvider`, versioned prompt, streaming JSON answer contract, citation/quote verifier, chat history, prompt-injection tests.
- **Phase 7**: Books & Research — Mandatory licence/permission upload gate before publish, chapter/page chunking, secondary-source ranking & labeling.
- **Phase 8**: Case Workspace — Private case intake, uploads, fact/issue/chronology extraction with doc+page links, user edits, `owner_id` + RLS isolation.
- **Phase 9**: Similar Cases, Strategy & Exposure — Favourable/adverse/mixed comparisons, multi-option lawful strategies, qualitative assessment, deterministic rule-based penalty calculator.
- **Phase 10**: Reports — 7 ReportLab PDF templates with TOC, clickable source refs, Hindi font support, disclaimers, async worker generation.
- **Phase 11**: Hardening & Launch — Security suite (IDOR, injection, traversal, log leakage), Prometheus/Grafana, backup/restore drill, DPDP privacy/export/delete flows, fictional seeded demo.
- **Phase 12**: Source Updates — Scheduled approved-source checks into `in_review`, signed knowledge packages (manifest + SHA-256 + Ed25519 signature).

## 6. Legal Accuracy & Security Release Targets

- Benchmark of >= 100 lawyer-reviewed questions across provisions, amendments, BNS/IPC date routing, judgments, and unanswerables:
  - Top-10 retrieval recall >= 90%
  - Existing & retrieved cited chunk IDs: 100%
  - Exact quotation match to stored text: 100%
  - Human-verified citation claim support >= 95%
  - Unanswerable questions declined >= 90%
  - Cross-user data leaks: 0
