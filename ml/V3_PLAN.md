# BharatLaw AI v3 — Locked Architecture & Training Plan

## Core Rule
- **Vector DB (RAG) = Memory:** Exact statutes, Amendments, Gazette notifications, RBI circulars, Supreme Court 1957–2026, and latest 90 GiB across all 25 High Courts (`C:\BharatLaw_HC_90GB` — currently **379 `.tar` files / 57.23 GiB** downloaded).
- **Fine-Tuned Weights = Skill:** Multi-question PDF reading, exact `chunk_id` citations, verbatim quoting, `2024-07-01` IPC/CrPC/IEA vs BNS/BNSS/BSA reasoning, prompt-injection resistance, zero win-%, and honest abstention when authority is absent.
- **Strict Blind Hold-Out:** **Cases 5–8 and their answer keys MUST NEVER enter the database, prewritten rules, prompts, or v3 training data.** All evaluation runs externally via `scripts/eval_v3_blind.py`.

## The 5 v3 Upgrades (vs v2)
1. **Official Corpus Gaps Closed** (`scripts/download_v3_missing_laws.py`):
   - Family: DV Act 2005, HMA 1955, HAMA 1956, Family Courts Act 1984 (+ verify CrPC §125 / BNSS §144)
   - Motor Accidents: Motor Vehicles Act 1988 & 2019 Amendment Act
   - Labour: Industrial Relations Code 2020, Industrial Disputes Act 1947, Code on Wages 2019 + commencement notifications
   - Banking / Cyber: RBI Unauthorised Electronic Banking Transactions Customer Protection Directions (2017 & 2026/2027 updates + transition rules)
   - Pre-2024 Criminal Codes: IPC 1860, CrPC 1973, IEA 1872
   - High Court Judgment Filtering: Skip 1-page adjournment/defect/listing orders; keep substantive final judgments only.
2. **Real Semantic Retrieval + Reranker + Min Score**:
   - Replace `local-hashed-bge-fallback-256d` with **`BAAI/bge-m3`** (EN + HI, 1024d) via TEI/HTTP online and quantized CPU/ONNX offline.
   - Add **`BAAI/bge-reranker-v2-m3`** cross-encoder reranking with `RETRIEVAL_MIN_SCORE` threshold in `backend/app/core/config.py` / `retriever.py` so irrelevant filler hits return `0` results instead of padding answers.
3. **Dual-Tier Model Upgrade (Replace `1.5B`)**:
   - **Primary (`v3-7B`):** `Qwen2.5-7B-Instruct` (~4.7 GB `Q4_K_M`) for Online GPU & 16 GB+ RAM laptops.
   - **Lightweight Laptop Tier (`v3-3B`):** `Qwen2.5-3B-Instruct` (~2.0 GB `Q4_K_M`) for 8–12 GB CPU laptops.
4. **SFT + DPO Training Pipeline (`ml/build_v3_dataset.py`)**:
   - Fixes v2's Colab T4 15 GB OOM crashes (where online GRPO failed twice).
   - Balanced across **10 Indian legal domains** + abstention (~18%) + prompt-injection (~4%) + multi-question brief JSON + win-% refusal.
   - Uses **DPO** preference pairs (`chosen` = grounded verbatim `chunk_id` / honest abstention; `rejected` = fabricated citation / wrong IPC-vs-BNS date / numeric win-% / cross-domain filler).
   - Optional GRPO only on >= 40 GB VRAM GPUs (`A100`).
5. **Automated Blind Evaluation Gate (`scripts/eval_v3_blind.py`)**:
   - Measures: question coverage, actual LLM execution (`llm_status=ok`), verbatim quote grounding, zero numeric win-%, zero cross-domain template/precedent leakage, and event-date/deadline math.
