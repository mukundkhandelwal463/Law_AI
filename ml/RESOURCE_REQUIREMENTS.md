# Resources Needed for Real BharatLaw AI Fine-Tuning + Reinforcement Learning (SFT → DPO / GRPO)

## 1. Your Current PC Hardware (Checked Live on 2026-12-19)
- **RAM:** 15.4 GB
- **Free Disk (C:):** 540.5 GB
- **NVIDIA GPU (`nvidia-smi`):** Not detected (CPU / integrated graphics only)
- **Ollama Models Already Installed Locally:** `qwen2.5:1.5b` (986 MB) and `qwen3.5:latest` (6.6 GB)

**What this means:**
- Running **local inference** (using the app + RAG + `qwen2.5:1.5b`) works well on your PC right now.
- Running **real QLoRA SFT + RL (DPO / GRPO) training** needs an **NVIDIA CUDA GPU**. CPU-only training on 15.4 GB RAM is too slow / runs out of memory for 3B–7B models.

## 2. Compute Resources to Provide (Pick One Option)

| Option | Target Base Model | Recommended GPU | Typical VRAM | Approximate Cost / Source |
| :--- | :--- | :--- | :--- | :--- |
| **Starter / Free Test** | `Qwen/Qwen2.5-1.5B-Instruct` or `3B` | Google Colab T4 or Kaggle 2×T4 | 15–30 GB | Free tier (time-limited) |
| **Recommended MVP** | `Qwen/Qwen2.5-7B-Instruct` (Apache-2.0) | RTX 4090 / A10G / L4 | 24 GB | RunPod / Vast.ai / Lambda (~$0.35–$0.80/hr) |
| **Heavy Production RL (GRPO)** | `Qwen/Qwen2.5-7B-Instruct` or `14B` | A100 40 GB or 80 GB | 40–80 GB | Cloud GPU (isolated private VPC) |

## 3. Approved Legal Data Checklist to Provide (Per `docs/DATA_SOURCES_RIGHTS.md`)

**Provide ONLY lawful, redistributable / authorized primary data:**
1. **Constitution of India** — Official PDF/text from `legislative.gov.in` / `indiacode.nic.in` (including amendment dates).
2. **Central & State Acts** — Priority initial Acts (BNS 2023, BNSS 2023, BSA 2023, IPC 1860, CrPC 1973, IEA 1872, Contract Act, NI Act 138, Companies Act, IT Act, DPDP Act 2023, Consumer Protection Act) with commencement dates from `egazette.gov.in`.
3. **Supreme Court & High Court Judgments** — AWS Open Data `CC BY 4.0` archive (Dattam Labs) or official `scr.sci.gov.in` / `sci.gov.in` PDFs (retain attribution & neutral citations).
4. **Lawyer-Reviewed Evaluation & RL Benchmark (`>= 100` to `1,000+` items):**
   - Grounded Q&A pairs with exact `chunk_id`, verbatim quote spans, and incident `as_of_date` (including pre/post `1 July 2024` IPC↔BNS items).
   - Unanswerable / out-of-scope questions labeled `should_abstain: true` (essential for RL anti-hallucination reward).
   - Optional secondary book excerpts **only** with signed written permission recorded in `book_licences`.

**Do NOT provide or include:**
- SCC Online or Manupatra exports/scrapes (proprietary copyright / ToS).
- Indian Kanoon bulk scrapes violating ToS.
- CAPTCHA-bypassed downloads.
- Real confidential client/user case files or chat logs.

## 4. Exact Artifacts to Hand Off So We Can Run Training
1. Access/target GPU environment (e.g., Colab/Kaggle notebook or Linux CUDA box with SSH) — or run `ml/train_*.py` directly there using our scripts.
2. Folder/ZIP of approved official legal PDFs or an exported BharatLaw **signed knowledge package** (`.zip` built from `/admin/packages/build`).
3. Lawyer-reviewed Q&A JSONL / CSV (optional for bootstrap; required before production launch claims).
4. Your choice of base model (`Qwen2.5-1.5B-Instruct` for fast Windows CPU offline use, or `Qwen2.5-7B-Instruct` for higher legal accuracy).
