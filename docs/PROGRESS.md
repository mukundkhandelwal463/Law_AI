# BharatLaw AI — Build Progress

## Current Status
- **Active Phase:** Phase 3 — Constitution & Central Acts (Planning Ready)
- **Last Verified Phase:** Phase 2 — Ingestion & Admin Review

## Phase Tracker
- [x] **Phase 0: Foundation** — Monorepo, `.agents/rules/bharatlaw.md`, `docs/SPEC.md`, Docker Compose, FastAPI `/api/v1/health` & `/ready`, React+TS shell, Alembic baseline, CI, README.
- [x] **Phase 1: Authentication & Roles** — Argon2id signup/login/logout, email verification, password reset, HttpOnly + CSRF sessions, TOTP MFA, rate limits, CLI admin seeder, RBAC (`403` on all admin routes for non-admins), immutable audit log, User Workspace & Admin Control Centre.
- [x] **Phase 2: Ingestion & Admin Review** — Source registry, magic-byte/size/EICAR validation, SHA-256 deduplication, ObjectStorage original preservation, permissive PDF (`pdfplumber`/`pypdfium2`), DOCX (`python-docx`), and confidence-gated OCR (`pytesseract`) extraction, ingestion jobs, side-by-side review UI, approve/publish/reject/withdraw/supersede workflow, and published-only corpus search.
- [ ] **Phase 3: Constitution & Central Acts**
- [ ] **Phase 4: Judgments**
- [ ] **Phase 5: Hybrid Retrieval & Benchmark**
- [ ] **Phase 6: Legal AI Assistant**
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
- **2026-12-18**: Completed Phase 2 Ingestion & Admin Review (`ruff`, `mypy` 38 files, `pytest` 19/19, `eslint`, `tsc`, `vitest` 7/7, `vite build` all passed; Alembic 0001–0003 upgrade/downgrade verified; text & scanned PDF + DOCX ingestion, SHA-256 dedup, terminal rejection, supersession/withdrawal, and RBAC 403 verified).
