# BharatLaw AI — Known Limitations & Legal Safeguards

## 1. Platform Role Disclaimer
- BharatLaw AI is an Indian legal information, research, and case-preparation support tool.
- It is **not** a substitute for a qualified advocate enrolled under the Advocates Act, 1961, does **not** provide legal advice, and does **not** guarantee case outcomes.

## 2. Current Implementation Scope (Phase 0)
- **Phase 0 (Foundation)** provides only the monorepo skeleton, Docker infrastructure definitions, database migration setup, health/readiness endpoints, adapter boundaries, CI workflow, and a status-connected React shell.
- Authentication, legal corpora, judgments, books, RAG chat, private case workspaces, penalty tables, and PDF report generation are **not yet active** in Phase 0 and are built incrementally in Phases 1–12.

## 3. Online Processing & Privacy Disclosure
- In the **Online Edition**, prompts, uploaded case documents, and generated reports are processed and stored on infrastructure controlled by the platform operator (never sent to external commercial LLM APIs).
- True local-only, air-gapped processing is planned for the future **Offline Windows Edition** once the online platform stabilizes.
- Privacy, consent, data export, and deletion workflows are being designed for readiness under the **Digital Personal Data Protection Act, 2023** and **DPDP Rules, 2025** (phased obligations, including user-facing obligations scheduled for 13 May 2027), subject to qualified Indian legal review prior to commercial launch.

## 4. Analytical Boundaries
- **No Win Probabilities:** Case similarity scores measure textual/legal overlap—never probability of success.
- **Incomplete Court Coverage:** Hearing transcripts, oral recordings, pleadings, and district/tribunal records are frequently unavailable publicly; the UI explicitly labels corpus scope and missing records.
- **OCR Quality:** Scanned documents processed via OCR require human verification before entering published search indexes.
