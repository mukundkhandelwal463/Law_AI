# BharatLaw AI — Fine-Tuning & Reinforcement Learning Pipeline (`ml/`)

This directory implements the reproducible, lawful post-training workflow for BharatLaw AI:

1. **Prepare Approved Legal Datasets** (from an Ed25519-signed BharatLaw knowledge package `.zip` — never private cases or proprietary SCC/Manupatra data):
   ```powershell
   python ml/data_prep.py --package-zip path\to\bharatlaw-kb.zip --out-dir ml\datasets
   ```
2. **Stage 1 — QLoRA Supervised Fine-Tuning (GPU required):**
   ```bash
   pip install -r ml/requirements-ml.txt
   python ml/train_sft_qlora.py --base-model Qwen/Qwen2.5-7B-Instruct --dataset ml/datasets/sft_train.jsonl
   ```
3. **Stage 2 — Reinforcement Learning (DPO or GRPO with verifiable citation rewards):**
   ```bash
   # Option A: DPO preference optimization
   python ml/train_rl_grpo_dpo.py --method dpo --sft-model ml/outputs/bharatlaw-sft-merged --dataset ml/datasets/dpo_pairs.jsonl

   # Option B: GRPO verifiable reward RL (+exact chunk_id, +verbatim quote, +abstention, -hallucinated win%)
   python ml/train_rl_grpo_dpo.py --method grpo --sft-model ml/outputs/bharatlaw-sft-merged --dataset ml/datasets/grpo_prompts.jsonl
   ```
4. **Export GGUF → Local Windows 11 Ollama (100% Offline):**
   Convert the merged Hugging Face checkpoint via `llama.cpp` (`convert_hf_to_gguf.py` + `llama-quantize`), generate the Modelfile, and register in Ollama:
   ```powershell
   python ml/export_ollama_modelfile.py --gguf-path C:\models\bharatlaw-q4_k_m.gguf
   ollama create bharatlaw-legal -f ml\outputs\Modelfile
   ```
   Then set `LLM_MODEL=bharatlaw-legal` in `.env.offline` and restart BharatLaw AI.

See [`ml/RESOURCE_REQUIREMENTS.md`](RESOURCE_REQUIREMENTS.md) for GPU/VRAM sizing and exact data checklist.
