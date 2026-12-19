# Kaggle Step-by-Step Guide: Fine-Tuning + RL (GRPO) for BharatLaw AI

You already have Kaggle open at `kaggle.com/work/overview`. Follow these exact steps:

1. Click **+ Create** → **New Notebook** (or **File → Import Notebook** and upload [`ml/kaggle_bharatlaw_train.ipynb`](kaggle_bharatlaw_train.ipynb)).
2. Open the right-hand **Settings** panel in the Kaggle notebook:
   - **Accelerator:** Select **`GPU T4 x2`** (or `GPU P100`). *(Phone verification is required once in Kaggle settings to unlock free GPUs.)*
   - **Internet:** Toggle **On** (needed to fetch Qwen base weights & AWS Open Data SC judgments).
   - **Persistence:** Optional (`Variables and Files`).
3. *(Optional)* Click **`+ Add Input`** → **`Upload`** to attach any lawful PDFs/TXT files you downloaded from India Code, Legislative Department, e-Gazette, Law Commission of India, Digital Sansad, or eGyanKosh (IGNOU). Everything inside `/kaggle/input/` is automatically parsed in Cell 4!
4. Run **Cells 1 → 7** in order (`Run All`):
   - **Cells 1–2:** Installs dependencies and confirms your Kaggle GPU VRAM.
   - **Cell 3:** Downloads open-access **CC BY 4.0** Supreme Court judgments straight from AWS Open Data (`s3://indian-supreme-court-judgments`).
   - **Cell 4:** Extracts text with `pdfplumber`, optionally pulls `GSMS-B/Indian-Legal-QA-BNS-BNSS-BSA` from Hugging Face (check dataset card licence before commercial distribution), and builds exact-citation SFT + GRPO datasets (including abstention samples).
   - **Cell 5:** Runs **4-bit QLoRA Supervised Fine-Tuning (SFT)** (`Qwen2.5-1.5B-Instruct` by default so it runs fast on your 15.4 GB RAM Windows 11 PC; switch to `Qwen/Qwen2.5-7B-Instruct` for stronger reasoning).
   - **Cell 6:** Runs **GRPO Reinforcement Learning** with verifiable legal rewards (`+chunk_id`, `+verbatim quote`, `+abstention`, `-hallucinated win%`).
   - **Cell 7:** Merges the adapter and creates `/kaggle/working/bharatlaw-merged.zip`.
5. Open the **Output** tab on the right side of Kaggle and download **`bharatlaw-merged.zip`**.
6. On your Windows 11 PC, convert to `.gguf` via `llama.cpp` (`convert_hf_to_gguf.py` + `llama-quantize` `Q4_K_M`), then run:
   ```powershell
   python ml/export_ollama_modelfile.py --gguf-path C:\models\bharatlaw-q4_k_m.gguf
   ollama create bharatlaw-legal -f ml\outputs\Modelfile
   ```
   Set `LLM_MODEL=bharatlaw-legal` inside your local launch environment and restart BharatLaw AI.

## Remember: Put Current Laws in RAG, Skills in Weights
Even after fine-tuning + RL, keep uploading **new Acts, amendments, notifications, and judgments** into BharatLaw AI's **Hybrid RAG database** — that ensures your answers stay current and verifiable without retraining every week.
