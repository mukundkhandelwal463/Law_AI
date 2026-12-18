# Data Sources, Attributions & Licences Register

This register tracks every planned external data source, dataset licence, and key software dependency licence. No external source is scraped bypassing authentication, CAPTCHAs, or terms of service.

## 1. Official & Open Legal Data Sources

| Source | Scope | Access Method & Attribution / Terms Notes | Verification Rule |
| :--- | :--- | :--- | :--- |
| **India Code** (`https://www.indiacode.nic.in/`) | Constitution, Central & State Acts | Official Ministry of Law & Justice portal. Check robots/terms per fetch; preserve official PDF & commencement dates. | Admin verification before publishing. |
| **Legislative Department** (`https://legislative.gov.in/`) | Constitution of India, official Acts | Primary constitutional & statutory reference texts. | Cross-verify Article & amendment effective dates. |
| **e-Gazette** (`https://egazette.gov.in/`) | Gazette notifications & commencement dates | Official notifications establishing commencement/amendment dates. | Required to distinguish enactment vs. commencement date. |
| **Supreme Court of India / e-SCR** (`https://www.sci.gov.in/`, `https://scr.sci.gov.in/`) | SC Judgments & Neutral Citations | Official primary court copies. **Never bypass CAPTCHAs or access rate limits.** | Primary reference copy & direct official links. |
| **eCourts Judgment Search / NJDG** (`https://judgments.ecourts.gov.in/`, `https://njdg.ecourts.gov.in/`) | HC & District Court records | Official court portal; web search uses CAPTCHAs. **Never bypass CAPTCHAs or access controls.** | Manual admin upload or compliant authorized feeds; label coverage gaps honestly. |
| **Indian Kanoon** (`https://indiankanoon.org/`) | Public judgment & statute index | Free third-party website (not an official court issuer). Respect robots.txt, rate limits, and Terms of Service; do not bulk-scrape in violation of terms. | Reference/discovery aid only; verify text against official SCI/e-SCR/eCourts copies. |
| **SCC Online & Manupatra** | Commercial legal research databases | **Proprietary, paid, copyright-restricted services** (editorial headnotes, SCC/Manu formatting, strict ToS). **Never scrape automatically.** | Only ingest user/org-owned licensed copies if expressly authorized by licence terms; never redistribute. |
| **AWS Open Data — Indian Supreme Court Judgments** (maintained by Dattam Labs) | SC Judgments (1950+) | **CC BY 4.0**. Third-party open archive; retain required attribution and verify sampled records against official SCI/e-SCR PDFs. | Resumable, SHA-256 deduplicated importer. |
| **AWS Open Data — Indian High Court Judgments** | 25 High Courts | **CC BY 4.0**. Large corpus; phased ingestion one court/year range at a time with attribution. | Phase 4+ expansion after SC pipeline stability. |

## 2. Legal Books & Academic Publications

- Textbooks and commentaries (e.g., M.P. Jain, D.D. Basu, V.N. Shukla, Ratanlal & Dhirajlal, Avtar Singh) are **copyrighted unless explicitly open-licensed or public domain**.
- **Hard Rule:** Do not ingest or redistribute copyrighted books without a recorded written permission/licence stored in `book_licences` (`permission_file_key`). Without permission, store only bibliographic metadata (`title`, `author`, `publisher`, `edition`, `year`, `ISBN`).
- Published books are always classified as **secondary authority** (`authority_level = secondary`) and never override statutory text or binding judicial precedent.

## 3. Core Software & Model Licences to Verify Before Commercial Deployment

| Component | Package / Model | Licence Note |
| :--- | :--- | :--- |
| PDF Extraction | `pdfplumber` + `pypdfium2` | Permissive (`MIT` / `Apache-2.0` / `BSD-3-Clause`). Selected over `PyMuPDF` (`AGPL-3.0` or commercial licence). |
| DOCX / OCR / PDF Export | `python-docx` (`MIT`), `pytesseract` (`Apache-2.0`), `Tesseract` (`Apache-2.0`), `ReportLab` (`BSD`) | Permissive open-source; confirm Devanagari font licences (e.g., Noto Sans Devanagari `OFL-1.1`). |
| Embeddings & Reranker | `BAAI/bge-m3`, `BAAI/bge-reranker-*` | `MIT` Licence (verify model card at deployment). |
| Self-Hosted LLM | Evaluated `Qwen Instruct` / open-weight models | Verify exact model variant licence (`Apache-2.0` vs. custom weights terms) before commercial deployment. |
