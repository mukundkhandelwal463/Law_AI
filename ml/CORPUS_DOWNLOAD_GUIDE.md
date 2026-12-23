# BharatLaw AI — Complete Corpus Download Guide

Run [`ml/download_corpus.py`](download_corpus.py) from `c:\Users\Mukund\PycharmProjects\legal`.
Everything downloads into `data/raw/corpus/` (already **gitignored** by `.gitignore`), with a full SHA-256 provenance manifest at `data/raw/corpus/manifest.csv`.

## 1. Automated Downloads (Verified Live APIs / Open Archives)

| Source Key | Authority / Type | Command |
|---|---|---|
| `acts_central` | Primary / `legislation` | `python ml/download_corpus.py --sources acts_central` *(848 Central Acts PDF + TXT)* |
| `constitution` | Primary / `constitution` | `python ml/download_corpus.py --sources constitution` |
| `act_amendments` | Primary / `legislation` | `python ml/download_corpus.py --sources act_amendments` |
| `notifications` | Primary / `government_notification` | `python ml/download_corpus.py --sources notifications` |
| `ordinances`, `rules`, `regulations` | Primary / `legislation` | `python ml/download_corpus.py --sources ordinances,rules,regulations` |
| `repealed_acts` | Primary / `legislation` | Filter first (4,634 total!): `python ml/download_corpus.py --sources repealed_acts --query "Indian Penal Code" --limit 5` |
| `law_commission` | Secondary / `commentary` | `python ml/download_corpus.py --sources law_commission` |
| `sc_aws` | Primary / `judgment` (CC BY 4.0) | `python ml/download_corpus.py --sources sc_aws --sc-years 2023,2024,2025` *(AWS CLI v2 installed)* |
| `hc_aws` | Primary / `judgment` (CC BY 4.0) | Strictly 1 year + 1 court: `python ml/download_corpus.py --sources hc_aws --hc-year 2024 --hc-court 27_1` |
| `hf_bns` | Supplementary / Apache 2.0 | `python ml/download_corpus.py --sources hf_bns` *(all 8,502 rows → JSONL + TXT; if ISP resets `huggingface.co`, run on Kaggle or download manually)* |

## 2. Manual / Browser-Only Folders (Auto-Created with `README.txt`)

These portals are **not automated** because they use CAPTCHAs, JS SPAs, missing NIC SSL intermediate certs in Python stdlib, host resets, or require licence review first:

- `data/raw/corpus/ecourts/` — https://judgments.ecourts.gov.in/ & https://njdg.ecourts.gov.in/ *(CAPTCHA — strictly manual)*
- `data/raw/corpus/sc_escr/` — https://www.sci.gov.in/ & https://scr.sci.gov.in/ *(landmark Constitution Bench PDFs not in AWS SC archive)*
- `data/raw/corpus/egazette/` — https://egazette.gov.in/ *(browser download; Python stdlib hits `SSL: CERTIFICATE_VERIFY_FAILED`)*
- `data/raw/corpus/legislative/` — https://legislative.gov.in/ *(cross-check PDFs; Python stdlib hits `SSL: CERTIFICATE_VERIFY_FAILED`)*
- `data/raw/corpus/parliament/` — https://sansad.in & https://elibrary.sansad.in *(CAD & committee PDFs)*
- `data/raw/corpus/prs/` — https://prsindia.org *(verify licence before commercial redistribution)*
- `data/raw/corpus/ignou_notes/` — http://egyankosh.ac.in *(verify licence before commercial redistribution; host resets scripts)*

## 3. Excluded / Prohibited
- **Commercial books** (M.P. Jain, D.D. Basu, V.N. Shukla, Ratanlal & Dhirajlal, Avtar Singh): copyrighted — upload only with written permission recorded in `book_licences`.
- **SCC Online & Manupatra**: paid proprietary databases — never scrape.
- **Indian Kanoon**: reference/discovery only — do not bulk-scrape against ToS.
- **Legal news** (`livelaw.in`, `barandbench.com`): do not bulk-scrape.
- **Private user case files / chat logs.**
