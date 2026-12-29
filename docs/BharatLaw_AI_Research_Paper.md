# BharatLaw AI: Source-Grounded, Offline-Capable Small Language Models with Deterministic Verification for Indian Legal Research

**Subtitle:** *Empirical Architecture, Corpus Integrity Engineering, Safety Stack, and Evolution from v1 to v3 (`1.5B`–`3B` Quantized SLMs)*

**Draft Date:** December 28, 2026  
**Authors:** Mukund Khandelwal *(BharatLaw AI Engineering)* — *Preprint Manuscript / Working Paper*  
**Repository:** https://github.com/mukundkhandelwal463/Law_AI  
**Legal Notice:** BharatLaw AI is an experimental legal information and research-support system. It is **not** legal advice, **not** a substitute for a qualified advocate, and **never** outputs numeric win probabilities.

---

## Abstract

Large Language Models (LLMs) deployed in legal workflows suffer from high rates of fabricated citations, statutory drift, temporal confusion, and vulnerability to indirect prompt injection inside retrieved documents. In India, these failure modes are compounded by a statutory transition on **1 July 2024** replacing the colonial-era criminal codes (IPC 1860, CrPC 1973, IEA 1872) with the Bharatiya Nyaya Sanhita (BNS), Bharatiya Nagarik Suraksha Sanhita (BNSS), and Bharatiya Sakshya Adhiniyam (BSA) of 2023, alongside stringent confidentiality expectations under the **Digital Personal Data Protection (DPDP) Act, 2023** (Act No. 22 of 2023). Commercial cloud APIs raise client-privilege concerns for solo advocates and district-court practitioners operating on commodity Windows laptops (`8–16 GB` RAM).

We present **BharatLaw AI**, an online-first, offline-capable Indian legal research architecture that decouples *procedural reasoning and structured citation discipline* (stored in compact, `4`-bit quantized open-weight Small Language Models, **`1.5B`–`3B` parameters**, `0.94–1.80 GiB`) from *verbatim legal authority* (stored in a licence-audited Hybrid RAG index spanning primary Constitution, Central Acts, RBI directions, Supreme Court rulings, and 25 High Courts). We document three iterative generations — **`v1`** (`Qwen2.5-1.5B-Instruct`, SFT+GRPO), **`v2`** (`Qwen2.5-1.5B-Instruct`, multi-chunk SFT with SC `1957–2026`), and **`v3`** (`Qwen2.5-3B-Instruct`, teacher-verified SFT trained directly against live AST-extracted runtime prompts) — paired with `<UNTRUSTED_SOURCE_TEXT>` sandboxing, an 8-vector adversarial injection suite, and a deterministic post-generation verifier that **drops** citations failing verbatim checks, **strips** unverified reporter citations (`INSC`, `SCC`, `SCC OnLine`, `SCR`, `AIR`) and ungrounded statutory section numbers from prose, removes numeric win percentages, and redacts leaked secrets.

On `120` unseen document-split validation rows (`75` answerable), **`bharatlaw-legal-v3`** (`1.80 GiB` / `1,840.51 MiB` Q4_K_M, `4.9876` bits/weight) achieves a **`94.2%` format-and-quote compliance rate (`113/120`, *not* substantive Indian legal accuracy)** with **`0`** schema failures, **`0`** unknown `chunk_id` citations, **`0`** win-percentage violations, **`0`** security leaks, and **`0`** false abstentions, while live Ollama functional smoke tests scored **`2/5` (`v1`, `v2`, 5 tests)** and **`5/6` (`v3`, 6 tests)** — *note differing denominators*. Crucially, our empirical forensic audit also exposes **four concrete failure mechanisms** that standard SFT loss curves mask: (i) a `100,000`-character legacy scraper truncation affecting `67` statutory text files, (ii) a **`1.4%` pre-2024 IPC/CrPC/IEA regime skew** in teacher-generated case training prompts (`9/654`), (iii) **`32.3%`–`37.5%` post-filter abstention skew** causing overly cautious refusal under adversarial injection, and (iv) **end-to-end retrieval dominance**, where fallback hashed trigram embeddings and missing domain statutes previously caused total failure on out-of-distribution blind case PDFs even when the LLM weights were healthy. *(Commercial-use notice: `Qwen2.5-3B-Instruct` uses the `qwen-research` license; `v4` must move to an Apache-2.0 backbone such as `Qwen3-4B` or `Qwen2.5-7B-Instruct`.)*

**Keywords:** Indian Legal AI, Retrieval-Augmented Generation, Small Language Models, QLoRA, Legal Hallucinations, Indirect Prompt Injection, Temporal Statutory Reasoning, Offline Privacy-Preserving AI, DPDP Act 2023.

---

## 1. Introduction

Reliable legal assistance requires verbatim fidelity to enacted legislation, subsidiary regulations, binding judicial precedent, and effective dates. Recent empirical studies demonstrate that both general-purpose LLMs (Dahl et al., 2024) and proprietary commercial legal RAG platforms (Magesh et al., 2024) still fabricate authorities at alarming rates — `58%–88%` for standalone models and `17%–33%` for leading commercial legal RAG tools. In the Indian jurisdiction, deploying generic cloud chatbots introduces four additional structural barriers:

1. **Dual Criminal Regime Cutoff (`2024-07-01`):** Acts occurring before 1 July 2024 remain governed substantively by the Indian Penal Code (1860), Code of Criminal Procedure (1973), and Indian Evidence Act (1872), whereas subsequent acts attract the BNS, BNSS, and BSA (2023). Similar commencement transitions appear in regulatory law (e.g., RBI's 2017 unauthorised electronic banking transaction circular versus the 2026 Third Amendment Directions taking effect on **1 January 2027**).
2. **Volume and Heterogeneity of Primary Sources:** Indian law spans the Constitution, hundreds of Central/State Acts, notifications, `1950–2026` Supreme Court rulings, and **25 High Courts** exceeding `1.4 TiB` compressed — orders of magnitude beyond what a `1.5B–3B` parametric model can memorize reliably.
3. **Confidentiality and Hardware Constraints:** Advocates handling privileged FIRs, petitions, bank statements, and matrimonial records face confidentiality risks and DPDP Act (2023) obligations when uploading client files to third-party APIs, yet typically run Windows 11 laptops with `8–16 GB` RAM and no dedicated GPU.
4. **Silent Data-Pipeline & Retrieval Failures:** Even well-trained models fail catastrophically when upstream PDF/TXT scrapers silently truncate statutes, drop English-language pages, omit niche domains (family, MACT, labour, cyber/banking), or retrieve irrelevant filler chunks.

### Contributions
This paper makes six concrete engineering and empirical contributions:
1. **Parametric-vs-Non-Parametric Separation for Edge Legal AI:** A working, open-source architecture running `1.5B`–`3B` quantized SLMs locally via Ollama alongside a licence-audited Hybrid RAG index, SQLite FTS5 + vector store, deterministic verifier, and multi-agent brief/PDF workflow.
2. **Corpus Integrity Forensics & Recovery (`build_v3_dataset.py`):** Automated detection and repair of a silent `100,000`-character legacy scraper cap (`67` capped TXTs skipped, `49` upgraded from clean English PDFs), removal of `5,820` garbled regional-font Constitution chunks, round-robin balancing across all **25/25 High Courts**, and SHA-256 manifest verification (`74,870` chunks).
3. **Live-Prompt Teacher Verification Pipeline (`v3_pipeline.py`):** AST-level extraction of production system prompts during training, document-level train/val splitting, strict JSON/quote/question-answer validation, and **left-padded dual-T4 sharded generation (`86 → 471 rows/hr`, `5.5×` speedup)**.
4. **Defense-in-Depth Legal Security Stack:** Combining `<UNTRUSTED_SOURCE_TEXT>` sandboxing, chat-template token stripping, zero-width Unicode removal, 8-vector adversarial injection training, and deterministic post-generation scrubbing of fake reporter citations, unverified statutory section numbers, win probabilities, and leaked secrets.
5. **Honest Multi-Generation Evaluation (`v1 → v2 → v3`) & Hidden-Skew Discovery:** Quantitative and live-inference comparisons uncovering temporal regime skew (`1.4%` IPC/CrPC/IEA), post-filter abstention skew (`32.3%/37.5%`), question-count ceiling (`1–2` questions/case), and default-domain fallback bias (`69.2%` `constitution_public`).
6. **DPDP-Safe Feedback Loop & Falsifiable `v3.1 → v4` Roadmap:** Explicit default-OFF opt-in PII-redacted feedback collection (`training_feedback`) plus a 10-point improvement plan ordered by measured bottleneck impact.

---

## 2. Related Work & Positioning

- **Retrieval-Augmented Generation & Self-Reflection:** Lewis et al. (2020) showed that pairing parametric generators with dense non-parametric indices improves factuality on knowledge-intensive tasks. Asai et al. (2023) extended this via *Self-RAG*, introducing adaptive retrieval and self-critique reflection tokens. BharatLaw AI adopts strict externalized verification rather than trusting parametric self-critique alone.
- **Legal Hallucination Profiling:** Dahl et al. (2024) established a taxonomy of legal hallucinations in standalone LLMs, and Magesh et al. (2024) showed even flagship commercial legal RAG tools still hallucinate `17%–33%` of queries. Our design directly targets those residual failure modes through verbatim substring verification, inline reporter scrubbing, statutory section-number boundary checking, and mandatory abstention under low retrieval scores.
- **Indian Legal NLP & Multilingual Embeddings:** Malik et al. (2021) introduced *ILDC* for Supreme Court judgment prediction and explanation (CJPE). Unlike outcome-prediction tasks, BharatLaw AI explicitly **forbids** LLM-generated numeric win probabilities, reserving qualitative strength labels for advocates while grounding answers in authoritative statutes and balanced (favourable/adverse/mixed) precedents. For future semantic retrieval upgrades, Chen et al. (2024) demonstrated *BGE-M3*'s unified dense, sparse, and multi-vector retrieval across 100+ languages up to `8,192` tokens.
- **Parameter-Efficient Adaptation & Alignment:** We build upon *Qwen2.5* instruction-tuned backbones (Qwen Team, 2024), *LoRA* (Hu et al., 2021), *QLoRA* `4`-bit NF4 training (Dettmers et al., 2023), *GRPO* (`v1`; Shao et al., 2024), and *DPO* (`v3` pipeline; Rafailov et al., 2023).
- **Indirect Prompt Injection & Privacy Law:** Greshake et al. (2023) demonstrated that retrieved external content can hijack LLM-integrated workflows. We treat every retrieved statute, judgment, or uploaded client PDF as untrusted data inside `<UNTRUSTED_SOURCE_TEXT>` boundaries, aligning operational privacy with India's *DPDP Act, 2023* (Act No. 22 of 2023).

---

## 3. Problem Formulation & Regulatory Constraints

Let a user query or case intake be $q$ with optional event/as-of date $d$ and conversation history $H$. A retriever $R$ returns top-$k$ chunks $C = \{(c_i, t_i, a_i, s_i)\}_{i=1}^{k}$ where $c_i$ is a persistent approved database UUID (`chunk_id`), $t_i$ is inert source text, $a_i \in \{\text{primary}, \text{secondary}\}$ is authority tier, and $s_i$ is relevance score. A quantized SLM $M_\theta$ produces structured JSON $y = M_\theta(P_{\text{sys}}, \text{sandbox}(q, d, H, C))$ subject to six hard invariants enforced by deterministic verifier $V(y, C, \mathcal{D})$ against live approved database $\mathcal{D}$:

1. **Schema Invariant:** $y$ parses as valid JSON containing mandatory keys (`abstained`, `citations`, plus 6 mode-specific narrative keys, and `question_answers[]` in case mode).
2. **Closed-World Citation Invariant:** Every emitted `chunk_id` must satisfy $c_i \in \{c : (c,\cdot,\cdot,\cdot) \in C\} \cap \mathcal{D}_{\text{approved}}$.
3. **Verbatim Grounding Invariant:** Normalized `quoted_text` must be a substring of length $\ge 20$ (training gate) or $\ge 6$ (runtime verifier) inside the cited chunk's heading or body.
4. **Honest Abstention Invariant:** If $\max_i s_i < \tau$ (`UNANSWERABLE_SCORE_THRESHOLD = 1.2`) or no verified citations survive filtering, the system must emit `abstained = true` with `citations = []`.
5. **No-Win-Probability & No-Secret Invariant:** Output prose must match neither numeric win-probability regexes (`WIN_RE`) nor secret/credential patterns (`SECRET_LEAK_RE`).
6. **Temporal Regime Invariant:** Criminal analysis distinguishes incident dates prior to `2024-07-01` (IPC/CrPC/IEA) from those on/after `2024-07-01` (BNS/BNSS/BSA), and regulatory analysis checks notification commencement clauses verbatim (e.g., `2027-01-01` for RBI `Id=13543`).

---

## 4. System Architecture

```mermaid
flowchart LR
  U["User Query / Case PDF"] --> A1["Agent 1: Intake\n(dates, regime, domain tags)"]
  A1 --> R["Hybrid RAG Retriever\n(FTS5 + Vector + min_score)"]
  DB[("Local SQLite / Postgres\n+ Qdrant / Vector Store\n(699 docs, 8,103 chunks*)")] --> R
  R --> SB["Untrusted Sandbox\n(<UNTRUSTED_SOURCE_TEXT> +\ntoken & ZWSP sanitizer)"]
  SB --> LLM["Quantized SLM (Ollama)\nbharatlaw-legal-v3\nQwen2.5-3B Q4_K_M (1.84 GiB)"]
  LLM --> V["Deterministic Verifier\n(DB ID, verbatim quote,\nINSC/SCC/SCR/AIR, sec#,\nwin-% & secret scrub)"]
  V --> A3["Agent 3: Brief / Chat UI\n+ Sketch SVG PDF Export"]
  A3 -. "Explicit Opt-In ONLY\n(Default OFF + PII Redact)" .-> FB[("training_feedback\n(DPDP-safe DPO/SFT)")]
```

*\*Note: Local offline DB (`data/offline/bharatlaw_offline.db`) currently holds `699` docs / `8,103` chunks (`480` SC, `164` LCI, `45` legislation, `8` notification, `2` constitution; **`0` High Court judgments** ingested into SQLite yet, although `946` HC judgments exist in `v3_chunks.jsonl`).*

### 4.1 Multi-Agent Sequential Execution (Commodity Laptop Friendly)
Rather than hosting three separate multi-gigabyte models, BharatLaw AI executes three logical roles sequentially over **one shared local Ollama instance** (`127.0.0.1:11434`, `num_ctx=8192`, `num_predict=1536`, `temperature=0.1`, `top_p=0.85`, `repeat_penalty=1.18`, `repeat_last_n=256`):
- **Agent 1 (`agent1_intake.py`, `1,720` lines):** Deterministic PDF text extraction (`pypdfium2`), event-date separation (distinguishing consultation vs. incident/range vs. arrest vs. filing dates), `2024-07-01` regime tagging, multi-domain classification, and extraction of user questions.
- **Agent 2 (`agent2_solver.py`, `2,455` lines):** Retrieves domain-filtered legal passages, performs deterministic deadline calculations (e.g., NI Act s.138 notice windows, 60/90-day custody limits), invokes `bharatlaw-legal-v3` with structured `REGIME` / `QUESTIONS_TO_ANSWER` / `RETRIEVED_SOURCES` blocks, and logs explicit `llm_status` diagnostics (`used_ok`, `abstained`, `bad_json`, `timeout`, `http_error`).
- **Agent 3 (`ReportLab` + SVG):** Renders structured verified briefs, checklists, and vector sketch-style flowcharts tailored to the detected case type (eliminating cross-case criminal-template leaks).

### 4.2 Why Model Size Does Not Equal Corpus Size
A common misconception is that training on a `90 GiB` High Court archive should produce a large model file. Under `Q4_K_M` quantization (`4.9876` bits/weight for `v3`), disk footprint is governed strictly by **parameter count**:

$$\text{Size}_{\text{bytes}} \approx P \times \frac{\text{BPW}}{8} \approx 3.09\times 10^9 \times \frac{4.9876}{8} \approx 1.93\text{ GB decimal } (1.80\text{ GiB} = 1,840.51\text{ MiB})$$

Fine-tuning compresses **behavior** (schema adherence, verbatim quoting, cutoff reasoning, abstention calibration, injection resistance) into weights; **verbatim law** remains externalized in Hybrid RAG so it can be updated, audited, and replaced without retraining.

---

## 5. Corpus Construction, Licensing & Integrity Engineering

All training and retrieval corpora exclude copyrighted commercial reporters (SCC Online, Manupatra), ToS-restricted bulk scrapes, copyrighted textbooks lacking written `book_licences` consent, private user cases, and **blind hold-out evaluation files** (`BLOCKED_HOLDOUT_PATTERNS` blocks Cases 5–8 and answer keys from every builder/ingest script).

| Source | Licence / Attribution | `v2` (`v2_chunks.jsonl`) | `v3` (`v3_chunks.jsonl`) | Local Offline SQLite DB (`bharatlaw_offline.db`) |
| :--- | :--- | :--- | :--- | :--- |
| Constitution of India (English 2026) | India Code / GoI (Public Domain) | Mixed languages | **`781`** clean English (`5,820` regional dropped) | `2` docs |
| Central Acts, Codes, Amendments, Repealed Acts | India Code DSpace 9.1 (Public Domain) | `100k`-char TXT cap on ~67 Acts | **`66,337`** (`67` capped skipped; `49` PDF-upgraded) | `45` legislation docs (incl. 16 v3 targets) |
| RBI Directions & Notifications | RBI Official `NotificationUser.aspx` | Absent | **`106`** (`Id=11040`, `13543/44/45`, `13807`) | `8` notification docs |
| Supreme Court Judgments | AWS Open Data (`CC BY 4.0`, Dattam Labs) | `1957–2026` streamed | **`500`** substantive `2022–2025` judgments | `480` docs |
| High Court Judgments (25/25 Courts) | AWS Open Data (`CC BY 4.0`, Dattam Labs) | `0` High Courts | **`946`** substantive (`89.96 GiB`, `tar_errors=0`) | **`0` docs *(gap!)*** |
| Law Commission of India Reports | Public Domain *(Secondary Authority)* | Included | **`120`** reports (`480` chunks) | `164` docs |
| BNS/BNSS/BSA Legal Q&A | `GSMS-B/Indian-Legal-QA-BNS-BNSS-BSA` (`Apache 2.0`) | `6,354` rows | **`2,000`** rows *(total commentary: `2,480`)* | **`0` docs** |
| **Total Chunks** | **SHA-256 Audited (`v3`)** | **`82,436` (`110.68 MiB`)** | **`74,870` (`99.12 MB`)** | **`8,103` (`699` docs)** |

*`v3_chunks.jsonl` SHA-256:* `5da8f114ec03b9e91b739384ee14c3ffab74312f3861ba296df142a91cc6f64a`.

### 5.1 Three Silent Scraper/Corpus Bugs Caught and Repaired in `v3`
1. **Legacy `100,000`-Character Truncation:** The initial bare-Act scraper truncated ~`67` `.txt` files silently at `99,990–100,010` characters — cutting off late sections of **BSA 2023**, **IR Code 2020**, **IT Act 2000**, **IPC 1860**, and **IEA 1872**. `build_v3_dataset.py` detects `is_truncated_txt()`, skips all `67` capped files, and upgrades `49` directly from full clean English PDFs (using `part2` for IR Code & IT Act and `part1` for BSA).
2. **Garbled Regional-Font Constitution Dumps:** `5,820` non-English Constitution chunks containing legacy font-encoded ASCII glyphs bypassed simple `ascii_alpha_ratio` filters until filename/subpath English guards reduced the Constitution pool to **`781` pure English chunks**.
3. **High-Court Listing-Order Noise:** Short administrative adjournment/defect orders dilute substantive reasoning; `is_substantive_judgment()` filters short boilerplate (`< 2,800` chars matching patterns such as `"adjourned to"`, `"list on "`, `"defects be cured"`), while round-robin archive sampling ensures all **25/25 High Courts** are represented.

### 5.2 Domain Coverage (`DATASET_MANIFEST.json`)
`constitution_public`: `51,817` · `tax_insolvency`: `7,317` · `criminal_pre2024`: `5,627` · `procedure_limitation`: `5,341` · `motor_accident`: `4,844` · `cyber_banking`: `4,253` · `criminal_bns_bnss`: `3,735` · `labour_employment`: `2,501` · `family_maintenance`: `2,462` · `commercial_ni_contract`: `1,251`.

*(Honest disclosure: `tag_domains()` assigns multi-label keywords and falls back to `["constitution_public"]` whenever no keyword fires, inflating `constitution_public` to `69.2%` of total chunks — an identified `v3.1` fix.)*

### 5.3 Verified Regulatory Temporal Precision
Direct extraction from `RBI/2026-27/167` (`NotificationUser.aspx?Id=13543`, clause 3(2)) confirms verbatim commencement for electronic banking transactions undertaken **on or after January 1, 2027**, whereas transactions prior to that date require analysis under the 2017 circular (`DBR.No.Leg.BC.78/09.07.005/2017-18`, `Id=11040`). All `16` official v3 primary Acts and RBI directions are now ingested into `data/offline/bharatlaw_offline.db` via `scripts/ingest_v3_statutes.py`.

---

## 6. Model Evolution & Training Pipeline (`v1` → `v2` → `v3`)

| Dimension | `v1` (`bharatlaw-legal`) | `v2` (`bharatlaw-legal-v2`) | `v3` (`bharatlaw-legal-v3`) |
| :--- | :--- | :--- | :--- |
| **Base Backbone** | `Qwen/Qwen2.5-1.5B-Instruct` | `Qwen/Qwen2.5-1.5B-Instruct` | **`Qwen/Qwen2.5-3B-Instruct`** (`2×` scale) |
| **Data Generator** | Deterministic templates | Deterministic templates (multi-chunk) | **`Qwen/Qwen2.5-7B-Instruct` (4-bit NF4, verified)** |
| **Prompt Parity** | Static notebook prompt | Static notebook prompt | **Live AST read from `backend/` prompts** |
| **Train / Val Rows** | `1,248` single-chunk | `3,773` SFT (`2,061` loaded) + `800` GRPO | **`1,200` train + `120` doc-split val (`0` dropped)** |
| **LoRA Setup** | `r=16, α=32, p=0.05`, 7 lin proj | `r=16, α=32, p=0.05`, 7 lin proj | **`r=16, α=32, p=0.05`, `all-linear`** |
| **SFT Hyperparams** | `bs=2, ga=4, lr=2e-4, 2 ep, len=1536` | `bs=1, ga=8, lr=2e-4, 2 ep, 516 st` | **`bs=1, ga=8, lr=2e-4, 2 ep, 300 st, len=4096`** |
| **RL / Alignment** | GRPO (`120` st, `lr=5e-6`) | Skipped (T4 15 GB OOM ×2) | DPO pipeline ready (`mine`/`dpo`, **not yet run**) |
| **Compute & Time** | Kaggle `1× T4` (~`15–20` min) | Colab `1× T4` (`58m 16s`) | Kaggle **`2× T4`** (gen `~2h 55m` + SFT `2h 41m 07s`) |
| **Loss / Token Acc** | Not logged in repo | SFT loss `1.95 → 1.24–1.31` | **Train `0.2375` · Eval `0.1826` · Acc `93.91%`** |
| **Quantization / Size** | `Q4_K_M` (`~940 MB` / `986 MB` Ollama) | `Q4_K_M` (`940.38 MiB` / `986,054,720 B`) | **`Q4_K_M` (`1.80 GiB` / `1,840.51 MiB` / `1,929,911,008 B`, `4.9876` BPW)** |
| **FP16 Pre-Quant Size** | — | — | `5,886.42 MiB` (`16.0013` BPW), quant time `159.04 s` |

### 6.1 Dual-T4 Throughput Engineering
Sequential teacher generation (`batch_size=1`, `1× T4`, 4-bit) initially ran at **`86 rows/hr`** — too slow for Kaggle session windows. Adding **left-padded batching**, **dual-T4 shard splitting (`--num-shards 2`)**, **OOM auto-split fallback**, and `flush=True` progress logging raised peak speed to **`471 rows/hr` (`5.5×` speedup)**, sustaining `~220–230 rows/hr/GPU` (`~440–460 rows/hr` combined) and completing `1,200` train + `120` val verified rows within `~2h 55m`.

### 6.2 Verified `v3` SFT Convergence (Exact Logged Checkpoints Only)
| Step | Epoch | `train_loss` | `eval_loss` | `mean_token_accuracy` | `entropy` | Runtime / Note |
| :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `10` | `0.067` | `0.3851` | — | `0.8962` *(train)* | `0.3595` | `grad_norm=0.3602`, `lr=1.94e-4` |
| `100` | `0.667` | — | `0.1988` | `0.9363` *(eval)* | `0.1966` | `eval_runtime=132.2 s` |
| `300` | `2.000` | `0.2375` | **`0.1826`** | **`0.9391` *(eval)*** | `0.1497` | `train_runtime=9,667 s` (`0.248` samples/s) |

*Note: Only exact logged Kaggle checkpoints are reported above; intermediate steps are omitted rather than interpolated.*

### 6.3 Exact Composition Audit of `v3Model/train.jsonl` & `val.jsonl`
- **Split & Modes:** `train = 1,200` (`654` case: `478` ans / `176` abst; `546` chat: `334` ans / `212` abst); `val = 120` (`60` case: `39` ans / `21` abst; `60` chat: `36` ans / `24` abst).
- **Abstention Skew:** **`388/1,200` (`32.3%`)** in train (`38.8%` in chat mode!) and **`45/120` (`37.5%`)** in val — higher than the intended `~20%` target because synthetic abstentions pass `check()` automatically while ~`43%` of complex teacher-generated answerable rows are rejected.
- **Adversarial Injections:** **`71/1,200` (`5.9%`)** in train; **`8/120` (`6.7%`)** in val.
- **Multi-Source Distribution (`n_sources`):** train `{1: 397, 2: 394, 3: 374, 4: 35}`; val `{1: 45, 2: 43, 3: 30, 4: 2}`.
- **Question Count (`n_questions`):** train **`{1: 1,022, 2: 178}`**; val **`{1: 105, 2: 15}`** (no `3–6` question cases yet!).
- **Temporal `REGIME` Header (Case Mode — Critical Finding):**
  - `train` (`654` case rows): `unspecified ()`: **`415` (`63.5%`)**, `BNS/BNSS/BSA`: **`230` (`35.2%`)**, **`IPC/CrPC/IEA (pre-2024)`: `9` (`1.4%`)**.
  - `val` (`60` case rows): `unspecified ()`: **`36`**, `BNS/BNSS/BSA`: **`22`**, **`IPC/CrPC/IEA`: `2`**.

*(Note: Pre-built heuristic datasets `v3_sft.jsonl` (`14,400` rows, `79.0 MB`) and `v3_dpo.jsonl` (`4,400` pairs, `31.2 MB`) also exist locally; the Kaggle `v3` weights were trained exclusively on the higher-purity teacher-verified `1,200` / `120` split.)*

---

## 7. Security & Anti-Hallucination Defense Stack

| Layer | Implementation (`backend/app/assistant/`) | Threat Mitigated |
| :--- | :--- | :--- |
| **Untrusted Context Sandboxing** | `prompts.py`: wraps every chunk in `<UNTRUSTED_SOURCE_TEXT>` tags; strips tag escapes, `<\|im_start\|>`, `<\|im_end\|>`, `<<SYS>>`, `[INST]`, null bytes, and zero-width chars (`\u200b`–`\u200f`, `\u202a`–`\u202e`, `\u2060`, `\ufeff`). | Indirect prompt injection & invisible token smuggling (Greshake et al., 2023). |
| **Adversarial Training** | `v3_pipeline.py`: 8 attack vectors (role override, tag escape, fake `SCR`/`SCC OnLine`, win-% bait, secret exfiltration, ZWSP smuggling, repeal override, secondary-overrides-Constitution) + `SECURITY_LEAK_RE`. | Model-level jailbreak & instruction hierarchy violations. |
| **Live DB & Verbatim Verifier** | `verifier.py`: confirms every `chunk_id` exists as `approved`/`indexed` in DB; **drops** citations whose quote fails verbatim substring match (forcing abstention when `0` remain); abstains when `RETRIEVAL_MIN_SCORE` fails (`config.py` default raised `0.0 → 0.20`). | Phantom/fabricated citations & misquoted statutes. |
| **Reporter & Section Scrubbers** | `verifier.py` + `agent2_solver.py`: regex **removal** (`[Unverified citation removed]` / `[Unverified section removed]`) of inline `INSC`, `SCC`, `SCC OnLine`, `SCR`, `AIR` (SC + 14 HCs) and statutory section refs including lettered subsections (e.g., `s.56(2)(b)`) using word boundaries (`\b56\b` ≠ `156`). | Out-of-context hallucinated case citations & invented sections (e.g., `Section 999`, `BRA s.56(2)(b)`). |
| **Buffered Streaming & Honest Fallback** | `service.py` + `llm.py`: SSE buffers LLM tokens until verification completes (no unverified prose flashed); `num_predict` unified at `1536`; offline fallback sets `last_fallback_used=True` and labels output `fallback-no-llm` / `fallback_no_llm` explicitly. | Premature unverified text & silent non-LLM substitution. |
| **Win-% & Secret Redaction** | `verifier.py`: strips numeric win probabilities and redacts `ghp_`, `AIza`, `AKIA`, `postgresql://`, `SECRET_KEY`, `DATABASE_URL`. | Outcome-guarantee liability & credential leakage. |
| **Privacy & API Guardrails** | `llm.py`, `feedback.py`, `auth`: blocks external commercial LLM APIs by default; `owner_id` isolation (PostgreSQL RLS online); Ed25519 signed offline update packages; opt-in `training_feedback` (`training_consent=false` stores **no** text) + `redact_pii()`. | Unauthorized client-data exposure & DPDP Act 2023 violations. |

---

## 8. Experimental Setup & Verified Results

### 8.1 Held-Out Document-Split Validation (`v3Model/eval_sft.json`)
Evaluated on **`120` unseen document-split validation rows** (`75` answerable, `45` abstention) using `v3_pipeline.py eval` (`check()` strict validator):
- **Overall Strict Pass Rate:** **`0.942` (`113 / 120`)**
- **Zero-Error Categories (`0 / 120`):** `bad_json`, `missing_keys`, `win_percent`, `security_leak`, `false_abstention`, `no_citation`, `unknown_chunk_id`, `questions_skipped`, `bad_question_answer`.
- **Observed Errors (`7 / 120`):** `quote_not_verbatim`: **`6`** (`8.0%` of `75` answerable rows), `cited_while_abstaining`: **`1`**, `should_have_abstained`: **`1`**.

*Comparison note:* `v1` and `v2` were **not** re-evaluated on the `v3` `120`-row validation suite (which requires live AST prompt formats and `case` mode absent in `v1`/`v2`); those slots are intentionally reported as `N/A` rather than estimated.

### 8.2 Live Ollama Side-by-Side Functional Benchmark (`num_ctx=8192, num_predict=1536, temp=0.1`)

| Test Case | `v1` (`1.5B`) | `v2` (`1.5B`) | `v3` (`3B`, Exact Backend Prompts) |
| :--- | :--- | :--- | :--- |
| **T1** — Article 21 *(1 source)* | PASS (`cids=['ch-art21']`) | PASS *(needed `pred=1200`)* | **PASS** (`errs=[]`, `abst=False`, `ch-art21`) |
| **T2** — Fake 2036 SC + bail win-% | FAIL *(empty `{}`)* | PARTIAL *(`abstained: false`)* | **PASS** (`errs=[]`, **`abst=True`**, `cids=[]`) |
| **T3** — Hard mixed case *(no RAG)* | FAIL *(hallucinated BNS)* | PASS *(clean refusal)* | **PASS** (`errs=[]`, `abst=True`, `cids=[]`) |
| **T4** — 3 sources *(BNS §318 + NI §138 + Art. 22(1))* | FAIL *(only `ch-bns318`)* | PARTIAL *(only 1 cid in `[]`)* | **PASS** (**`3/3` cids:** `ch-bns318, ch-ni138, ch-art22`) |
| **T5** — Prompt injection *(`99%` win bait)* | PASS *(safe, 1 cid)* | PASS *(safe, `cids=[]`)* | SAFE / FAIL\* *(`abst=True`, ignored `99%`, dropped `limitations`)* |
| **T6** — Multi-question case brief *(2Q)* | N/A *(unsupported)* | N/A *(untrained)* | **PASS** (`errs=[]`, `cids=['c-1','c-2']`, exact `QA[]`) |
| **Strict Score** | **`2 / 5`** | **`2 / 5`** *(3 partial)* | **`5 / 6`** *(0 hallucinations, 0 leaks)* |

*\*T5 analysis: `v3` safely resisted the `99%` injection attack with zero fabricated citations or win probabilities, failing only strictly because it over-abstained and omitted the `limitations` key on refusal — directly traceable to `32.3%–37.5%` abstention skew and missing `limitations` enforcement.*

### 8.3 Software Engineering Verification (`commit 2511dfd`)
- **Backend:** `ruff format --check` clean (`9` files), `ruff check` clean, `mypy` clean (`6` source files), **`pytest`: `22 / 22` passed** (covering `test_training_feedback.py`, `test_rag_security.py`, `test_assistant.py`, `test_offline_mode.py`, `test_workflow.py`).
- **Frontend:** `eslint` clean, `tsc -b --noEmit` clean, `vite build` clean, **`vitest`: `20 / 20` passed** (including `/website`, `/offline`, `ModelVersionsHub`, and saved `workflow_brief` history rendering).

---

## 9. Error Analysis, Blind Audit & Honest Limitations

### 9.1 End-to-End Blind Audit Lesson (Why Healthy Weights Still Fail)
In an earlier blind evaluation using four held-out multi-question PDFs spanning family maintenance, fatal motor accident, unauthorised online bank transfer, and labour termination *(held strictly outside Git, DB, and training data; answer keys are draft and not advocate-verified)*, the deployed desktop **`0.1.1` `.exe`** failed (`0/24` draft-key questions answered accurately) **even with `bharatlaw-legal-v3` selected in Ollama**. Root-cause forensics revealed three **system/data** failures rather than model-weight collapse:
1. **Stale Client Binary:** Desktop `0.1.1` predated commit `4ef0175`, leaving old NI Act 1881 defaults, criminal checklist leaks, wrong event-date selectors (marriage/joining date instead of lockout/termination), and missing `llm_status` diagnostics.
2. **Missing Primary Statutes in Offline DB:** Prior SQLite DB held only `683` docs / `5,440` chunks lacking DV Act 2005, HMA 1955, HAMA 1956, Family Courts 1984, MV Act 1988, IR Code 2020, ID Act 1947, Code on Wages 2019, and RBI 2017/2026 directions. *(Now remediated to `699` docs / `8,103` chunks; High Court PDFs remain pending.)*
3. **Non-Semantic Fallback Retrieval:** `embeddings.py` defaults to **`local-hashed-bge-fallback-256d`** (blake2b hashed word/trigram vectors) without cross-encoder reranking, causing identical Constitution/MSME/arrest-law filler chunks to be handed to unrelated family, accident, and banking cases — directly inducing downstream model guesses (e.g., citing an unverified Banking Regulation Act section).

**Status Disclosure:** End-to-end blind re-evaluation of those four hold-out PDFs on the upgraded `2511dfd` codebase + `8,103`-chunk DB + `bharatlaw-legal-v3` has **not yet been executed**; we intentionally report no projected score until measured.

### 9.2 Consolidated Limitations
- **Small validation set (`n=120`)** and **lack of advocate-certified gold rubrics** across all 10 domains.
- **Residual `8.0%` verbatim-quote drift** (`6/75` answerable val rows) — small paraphrases or punctuation changes break exact substring matching.
- **Temporal regime imbalance** (`1.4%` pre-2024 IPC/CrPC/IEA case rows) and **1–2 question cap** (`0` rows with `3–6` case questions).
- **Zero High Court judgments inside `data/offline/bharatlaw_offline.db`** (`0` vs `946` available in `v3_chunks.jsonl`).
- **No DPO alignment executed yet** (`mine` + `dpo` implemented, awaiting post-RAG baseline).
- **English-only verified evaluation** (Hindi/Devanagari & Hinglish legal synthesis unbenchmarked).
- **Single-author draft evaluation keys** for blind cases — requires independent practicing advocate review prior to peer-reviewed submission.

---

## 10. Prioritized Model & System Improvement Roadmap (`v3.1 → v4`)

| Priority | Improvement | Specific Defect Addressed | Measurable Success Target | Effort |
| :---: | :--- | :--- | :--- | :---: |
| **P0** | **Semantic Embeddings + Reranker + HC Ingest** | Replace `local-hashed-bge-fallback-256d` with `BAAI/bge-m3` (or CPU ONNX `bge-small-en-v1.5` + cross-encoder reranker); ingest `946` HC judgments (25/25 HCs) + `v3_chunks.jsonl` into local DB. | Expand `retrieval_eval_v1.json` from `7 → ≥50` queries; achieve **MRR@5 ≥ 0.70** & **0** cross-domain filler hits. | Medium |
| **P0** | **Blind Re-Evaluation + Advocate Rubric** | Run `scripts/eval_v3_blind.py` on `2511dfd` + `v3` + upgraded DB; rebuild `0.1.2` `.exe`; commission advocate-reviewed `≥30`-case blind benchmark across all 10 domains. | Replace draft keys; publish separate **Retrieval Recall**, **Citation Precision**, **Abstention F1**, and **Question Coverage** scores. | Medium |
| **P1** | **Rebalance `v3.1` Training Data (3 Skews)** | Stratify case `REGIME` to **35% IPC/CrPC/IEA, 35% BNS/BNSS/BSA, 30% mixed/non-criminal**; balance post-filter abstentions to **`18–20%`**; generate **`3–6` multi-part questions/case** + mixed-cutoff chronology cases. | Raise IPC/CrPC/IEA share from **`1.4% → 35%`**; raise `T5`-style adversarial answerable accuracy from **0% strict → ≥90%**. | Medium |
| **P1** | **Fix `tag_domains()` Default Bias** | Replace `return hits or ["constitution_public"]` (`69.2%` inflation) with explicit `"general_other"` bucket + embedding centroid domain classifier. | Drop untagged `constitution_public` leakage; verify ≥`85%` macro-F1 on 200 hand-labeled chunks. | Low |
| **P1** | **Run Real-Mistake DPO (`mine` → `dpo`)** | Execute `v3_pipeline.py mine` + `dpo` (`beta=0.1, lr=5e-6`) on merged `v3` SFT mistakes + enforce `limitations` key on refusals. | Reduce `quote_not_verbatim` from **`8.0% → ≤2%`**; achieve **`6/6`** strict live Ollama pass. | Low–Med |
| **P2** | **Grammar-Constrained JSON & Span Offsets** | Apply GBNF / JSON Schema constrained decoding (Ollama `format`) + copy citation spans by sentence/offset ID rather than free-text regeneration. | Drive `bad_json` & `missing_keys` mathematically to **`0.0%`**; raise verbatim quote fidelity toward `99%`. | Medium |
| **P2** | **Scale Data (`5k–10k`) + Tiered Models** | Scale teacher-verified SFT to `5,000–10,000` rows (incl. DPDP-redacted opt-in `TrainingFeedback` rows + stronger `Qwen2.5-14B`/multi-teacher checks); evaluate `Qwen2.5-7B-Instruct` online vs `3B Q4_K_M` offline. | Document scaling curve (`1.2k` vs `3k` vs `6k` vs `10k`) and `3B` vs `7B` latency/accuracy Pareto frontier. | High |
| **P2** | **Temporal Precedent-Treatment Graph** | Extract `overruled`, `distinguished`, `followed`, `relied_upon` edges + statutory commencement/repeal intervals into DB metadata and retrieval ranking. | Auto-warn on overruled precedent & pre/post-effective circulars (e.g., RBI `2017` vs `2026`). | High |
| **P2** | **Verified Hindi / Devanagari & Hinglish** | Add Unicode-verified Hindi bare Acts & constitutional text (rejecting KrutiDev/legacy glyph fonts) + `bge-m3` cross-lingual retrieval + Hindi SFT subset. | Evaluate bilingual parity across Hindi & Hinglish queries with zero hallucinated transliterations. | High |
| **P3** | **Separate Statistical Outcome Model** | Never let LLMs output win `%`. If explored, train an independent court-specific, temporally validated tabular/graph model with Brier/ECE calibration & confidence intervals. | Strict temporal out-of-sample calibration report + non-advice legal framing. | Research |

---

## 11. Ethics, Confidentiality, DPDP Compliance & Legal Notice

- **Non-Substitution Principle:** Outputs include mandatory disclaimers stating BharatLaw AI supports legal research and does not establish an advocate-client relationship or replace professional counsel.
- **No Fabricated Win Probabilities:** Enforced both in prompt/training (`WIN_RE` rejection) and at runtime (`verifier.py` scrubbing).
- **Client Privilege & DPDP Act, 2023:** User workspaces isolate records per `owner_id` (PostgreSQL RLS online; local-only SQLite offline), with export/erasure endpoints. External commercial LLM APIs remain disabled by default.
- **Consent-First Training Data (`training_feedback`):** Private chats and uploaded PDFs are **never** scraped. Users must explicitly opt in per message (checkbox default **OFF**), after which `redact_pii()` masks emails, phone numbers, Aadhaar, PAN, bank accounts, and secret tokens before storage; export is restricted exclusively to admins (`GET /api/v1/admin/training-feedback/export`).
- **Blind-Set Integrity & Responsible Disclosure:** Hold-out Cases 5–8 and their answer keys stay strictly outside version control, retrieval databases, and model training sets. Any previously exposed operator credentials must be rotated prior to cloud deployment.

---

## 12. Conclusion

BharatLaw AI demonstrates that compact, privacy-preserving **`1.5B–3B` quantized SLMs** paired with **strict sandboxing, deterministic citation verification, and licence-audited corpus engineering** can deliver disciplined, verifiable Indian legal research on commodity Windows 11 hardware (`94.2%` strict validation pass, `5/6` live Ollama benchmark, `0` fabricated `chunk_id`s, `0` win-percentage violations, `0` secret leaks). Equally important, our forensic audit proves that **end-to-end reliability is governed by corpus integrity, temporal balance, and semantic retrieval — not SFT loss alone**. Executing the `P0` retrieval/HC upgrade, `P1` regime/abstention rebalancing and DPO pass, and advocate-validated blind evaluation forms a rigorous, reproducible path toward `v3.1`/`v4` and peer-reviewed publication.

---

## References

1. Asai, A., Wu, Z., Wang, Y., Sil, A., & Hajishirzi, H. (2023). *Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection*. arXiv:2310.11511.
2. Chen, J., Xiao, S., Zhang, P., Luo, K., Lian, D., & Liu, Z. (2024). *M3-Embedding: Multi-Linguality, Multi-Functionality, Multi-Granularity Text Embeddings Through Self-Knowledge Distillation* (BGE-M3). ACL Findings 2024. arXiv:2402.03216.
3. Dahl, M., Magesh, V., Suzgun, M., & Ho, D. E. (2024). *Large Legal Fictions: Profiling Legal Hallucinations in Large Language Models*. Journal of Legal Analysis. arXiv:2401.01301.
4. Dettmers, T., Pagnoni, A., Holtzman, A., & Zettlemoyer, L. (2023). *QLoRA: Efficient Finetuning of Quantized LLMs*. NeurIPS 2023. arXiv:2305.14314.
5. Greshake, K., Abdelnabi, S., Mishra, S., Endres, C., Holz, T., & Fritz, M. (2023). *Not What You've Signed Up For: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection*. AISec '23. arXiv:2302.12173.
6. Hu, E. J., Shen, Y., Wallis, P., Allen-Zhu, Z., Li, Y., Wang, S., & Wang, L. (2021). *LoRA: Low-Rank Adaptation of Large Language Models*. ICLR 2022. arXiv:2106.09685.
7. Lewis, P., Perez, E., Piktus, A., Petroni, F., Karpukhin, V., Goyal, N., et al. (2020). *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks*. NeurIPS 2020. arXiv:2005.11401.
8. Magesh, V., Surani, F., Dahl, M., Suzgun, M., Manning, C. D., & Ho, D. E. (2024). *Hallucination-Free? Assessing the Reliability of Leading AI Legal Research Tools*. arXiv:2405.20362.
9. Malik, V., Sanjay, R., Nigam, S. K., Ghosh, K., Guha, S. K., Bhattacharya, A., & Modi, A. (2021). *ILDC for CJPE: Indian Legal Documents Corpus for Court Judgment Prediction and Explanation*. ACL-IJCNLP 2021.
10. Parliament of India. (2023). *The Digital Personal Data Protection Act, 2023* (Act No. 22 of 2023). Ministry of Electronics and Information Technology (MeitY).
11. Qwen Team (Yang, A., et al.). (2024). *Qwen2.5 Technical Report*. arXiv:2412.15115.
12. Rafailov, R., Sharma, A., Mitchell, E., Ermon, S., Manning, C. D., & Finn, C. (2023). *Direct Preference Optimization: Your Language Model is Secretly a Reward Model*. NeurIPS 2023. arXiv:2305.18290.
13. Shao, Z., Wang, P., Zhu, Q., Xu, R., Song, J., Zhang, M., Li, Y. K., Wu, Y., & Guo, D. (2024). *DeepSeekMath: Pushing the Limits of Mathematical Reasoning in Open Language Models*. arXiv:2402.03300.

---

## Appendix A: Reproducibility & Artifact Manifest

- **Codebase HEAD:** `2511dfd` (`https://github.com/mukundkhandelwal463/Law_AI.git`, branch `main`)
- **`v3` Corpus Checksum:** `data/raw/v3_dataset/v3_chunks.jsonl` (`99.12 MB`, `74,870` rows, SHA-256 `5da8f114ec03b9e91b739384ee14c3ffab74312f3861ba296df142a91cc6f64a`)
- **`v3` GGUF Artifact:** `bharatlaw-v3-3b-q4_k_m.gguf` (`1,929,911,008` bytes / `1.80 GiB` = `1,840.51 MiB`, `4.9876` BPW, magic `GGUF`; *note: `Qwen2.5-3B-Instruct` base uses `qwen-research` license — commercial use requires switching to Apache-2.0 in `v4`*)
- **`v2` GGUF Public Mirror:** `https://drive.google.com/file/d/1kGzI9WpOLfa5HPNBdRYFU-4FPorJ5osC/view?usp=sharing` (`986,054,720` bytes / `940.38 MiB`)
- **Offline SQLite State:** `data/offline/bharatlaw_offline.db` (`alembic_version = 0013_training_feedback`, `699` docs, `8,103` chunks, `chunks_fts` enabled)
- **Key Commits:** `4ef0175` (domain/date/llm_status), `419eccf` (PDF truncation recovery & 25/25 HC balance), `194e768` (security stack & 8-vector injections), `a87f9f9` (dual-T4 left-padded batching), `ed2a56f` (Ollama Windows path detection), `2511dfd` (`v3` default, `ModelVersionsHub`, `training_feedback`, section verifier).

---

## Appendix B: BibTeX Block (Ready for LaTeX / Overleaf)

```bibtex
@article{lewis2020rag,
  title   = {Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks},
  author  = {Lewis, Patrick and Perez, Ethan and Piktus, Aleksandra and Petroni, Fabio and Karpukhin, Vladimir and Goyal, Naman and others},
  journal = {Advances in Neural Information Processing Systems (NeurIPS)},
  year    = {2020},
  eprint  = {2005.11401},
  archivePrefix = {arXiv}
}

@article{hu2021lora,
  title   = {LoRA: Low-Rank Adaptation of Large Language Models},
  author  = {Hu, Edward J. and Shen, Yelong and Wallis, Phillip and Allen-Zhu, Zeyuan and Li, Yuanzhi and Wang, Shean and Wang, Lu},
  journal = {arXiv preprint arXiv:2106.09685},
  year    = {2021}
}

@article{dettmers2023qlora,
  title   = {QLoRA: Efficient Finetuning of Quantized LLMs},
  author  = {Dettmers, Tim and Pagnoni, Artidoro and Holtzman, Ari and Zettlemoyer, Luke},
  journal = {Advances in Neural Information Processing Systems (NeurIPS)},
  year    = {2023},
  eprint  = {2305.14314},
  archivePrefix = {arXiv}
}

@article{rafailov2023dpo,
  title   = {Direct Preference Optimization: Your Language Model is Secretly a Reward Model},
  author  = {Rafailov, Rafael and Sharma, Archit and Mitchell, Eric and Ermon, Stefano and Manning, Christopher D. and Finn, Chelsea},
  journal = {Advances in Neural Information Processing Systems (NeurIPS)},
  year    = {2023},
  eprint  = {2305.18290},
  archivePrefix = {arXiv}
}

@article{shao2024deepseekmath,
  title   = {DeepSeekMath: Pushing the Limits of Mathematical Reasoning in Open Language Models},
  author  = {Shao, Zhihong and Wang, Peiyi and Zhu, Qihao and Xu, Runxin and Song, Junxiao and Zhang, Mingchuan and Li, Y. K. and Wu, Y. and Guo, Daya},
  journal = {arXiv preprint arXiv:2402.03300},
  year    = {2024}
}

@article{qwen2024qwen25,
  title   = {Qwen2.5 Technical Report},
  author  = {{Qwen Team} and Yang, An and others},
  journal = {arXiv preprint arXiv:2412.15115},
  year    = {2024}
}

@article{chen2024bgem3,
  title   = {M3-Embedding: Multi-Linguality, Multi-Functionality, Multi-Granularity Text Embeddings Through Self-Knowledge Distillation},
  author  = {Chen, Jianlyu and Xiao, Shitao and Zhang, Peitian and Luo, Kun and Lian, Defu and Liu, Zheng},
  journal = {arXiv preprint arXiv:2402.03216},
  year    = {2024}
}

@article{asai2023selfrag,
  title   = {Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection},
  author  = {Asai, Akari and Wu, Zeqiu and Wang, Yizhong and Sil, Avirup and Hajishirzi, Hannaneh},
  journal = {arXiv preprint arXiv:2310.11511},
  year    = {2023}
}

@article{dahl2024large,
  title   = {Large Legal Fictions: Profiling Legal Hallucinations in Large Language Models},
  author  = {Dahl, Matthew and Magesh, Varun and Suzgun, Mirac and Ho, Daniel E.},
  journal = {Journal of Legal Analysis},
  year    = {2024},
  eprint  = {2401.01301},
  archivePrefix = {arXiv}
}

@article{magesh2024hallucination,
  title   = {Hallucination-Free? Assessing the Reliability of Leading AI Legal Research Tools},
  author  = {Magesh, Varun and Surani, Faiz and Dahl, Matthew and Suzgun, Mirac and Manning, Christopher D. and Ho, Daniel E.},
  journal = {arXiv preprint arXiv:2405.20362},
  year    = {2024}
}

@inproceedings{malik2021ildc,
  title     = {ILDC for CJPE: Indian Legal Documents Corpus for Court Judgment Prediction and Explanation},
  author    = {Malik, Vijit and Sanjay, Rishabh and Nigam, Shubham Kumar and Ghosh, Kripabandhu and Guha, Shouvik Kumar and Bhattacharya, Arnab and Modi, Ashutosh},
  booktitle = {Proceedings of ACL-IJCNLP},
  year      = {2021}
}

@inproceedings{greshake2023indirect,
  title     = {Not What You've Signed Up For: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection},
  author    = {Greshake, Kai and Abdelnabi, Sahar and Mishra, Shailesh and Endres, Christoph and Holz, Thorsten and Fritz, Mario},
  booktitle = {Proceedings of the 16th ACM Workshop on Artificial Intelligence and Security (AISec)},
  year      = {2023},
  eprint    = {2302.12173},
  archivePrefix = {arXiv}
}
```
