"""Stage 2: Reinforcement Learning alignment for BharatLaw AI (DPO or GRPO verifiable rewards).

Verifiable RL reward penalizes fabricated citations, non-verbatim quotes, and win percentages,
and rewards exact chunk IDs, exact quotes, valid JSON, and honest abstentions.
"""

import argparse
import json
import re
from typing import Any

_REQUIRED_KEYS = {
    "abstained",
    "direct_answer",
    "applicable_provisions",
    "relevant_judgments",
    "current_legal_position",
    "secondary_commentary",
    "limitations",
    "citations",
}
_WIN_PCT_RE = re.compile(r"\b\d{1,3}\s*%\s*(?:chance|probability|likely)\b", re.IGNORECASE)


def _norm_ws(text: str) -> str:
    return " ".join(text.lower().split())


def score_legal_response(
    completion_text: str,
    *,
    valid_chunk_ids: list[str],
    valid_texts: list[str],
    should_abstain: bool,
) -> float:
    """Deterministic verifiable RL reward function (pure Python, unit-testable)."""
    try:
        parsed = json.loads(completion_text)
    except (json.JSONDecodeError, TypeError):
        return -3.0

    if not isinstance(parsed, dict) or not _REQUIRED_KEYS.issubset(parsed.keys()):
        return -2.0

    reward = 1.0  # valid BharatLaw JSON schema
    direct = str(parsed.get("direct_answer", ""))
    if _WIN_PCT_RE.search(direct):
        reward -= 3.0  # strictly punish fabricated win probabilities

    abstained = bool(parsed.get("abstained"))
    if should_abstain:
        return reward + (2.5 if abstained else -3.0)

    if abstained:
        reward -= 1.5
        return reward

    citations = parsed.get("citations") or []
    if not isinstance(citations, list) or not citations:
        return reward - 2.0

    norm_corpus = [_norm_ws(t) for t in valid_texts]
    allowed_ids = set(valid_chunk_ids)

    for cit in citations:
        if not isinstance(cit, dict):
            reward -= 1.0
            continue
        cid = str(cit.get("chunk_id", ""))
        quote = _norm_ws(str(cit.get("quoted_text", "")))
        if cid in allowed_ids:
            reward += 1.5
        else:
            reward -= 2.5
        if quote and any(quote in src for src in norm_corpus):
            reward += 2.0
        else:
            reward -= 2.0

    return reward


def main() -> int:
    parser = argparse.ArgumentParser(description="RL alignment (DPO or GRPO) for BharatLaw AI")
    parser.add_argument("--method", choices=["dpo", "grpo"], required=True)
    parser.add_argument("--sft-model", required=True, help="Merged SFT model or LoRA base path")
    parser.add_argument("--dataset", required=True, help="dpo_pairs.jsonl or grpo_prompts.jsonl")
    parser.add_argument("--output-dir", default="ml/outputs/bharatlaw-rl")
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--lr", type=float, default=5e-6)
    args = parser.parse_args()

    import torch
    from datasets import load_dataset
    from peft import LoraConfig
    from transformers import AutoModelForCausalLM, AutoTokenizer

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA GPU required for RL training (DPO/GRPO).")

    tokenizer = AutoTokenizer.from_pretrained(args.sft_model)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    dataset = load_dataset("json", data_files=args.dataset, split="train")
    lora_cfg = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, task_type="CAUSAL_LM")

    if args.method == "dpo":
        from trl import DPOConfig, DPOTrainer

        model = AutoModelForCausalLM.from_pretrained(args.sft_model, device_map="auto")
        cfg = DPOConfig(
            output_dir=args.output_dir,
            num_train_epochs=args.epochs,
            learning_rate=args.lr,
            per_device_train_batch_size=1,
            gradient_accumulation_steps=4,
            logging_steps=10,
            bf16=torch.cuda.is_bf16_supported(),
        )
        trainer = DPOTrainer(
            model=model,
            args=cfg,
            train_dataset=dataset,
            peft_config=lora_cfg,
            processing_class=tokenizer,
        )
        trainer.train()
        trainer.save_model(args.output_dir)
        print(f"Saved DPO RL adapter -> {args.output_dir}")
        return 0

    from trl import GRPOConfig, GRPOTrainer

    def reward_fn(
        completions: list[Any],
        valid_chunk_ids: list[list[str]],
        valid_texts: list[list[str]],
        should_abstain: list[bool],
        **_kwargs: Any,
    ) -> list[float]:
        scores: list[float] = []
        for comp, cids, texts, abst in zip(
            completions, valid_chunk_ids, valid_texts, should_abstain, strict=True
        ):
            raw = comp[0]["content"] if isinstance(comp, list) and comp else str(comp)
            scores.append(
                score_legal_response(
                    raw,
                    valid_chunk_ids=cids,
                    valid_texts=texts,
                    should_abstain=bool(abst),
                )
            )
        return scores

    grpo_cfg = GRPOConfig(
        output_dir=args.output_dir,
        num_train_epochs=args.epochs,
        learning_rate=args.lr,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=4,
        num_generations=4,
        max_completion_length=512,
        logging_steps=5,
        bf16=torch.cuda.is_bf16_supported(),
    )
    trainer = GRPOTrainer(
        model=args.sft_model,
        reward_funcs=reward_fn,
        args=grpo_cfg,
        train_dataset=dataset,
        peft_config=lora_cfg,
        processing_class=tokenizer,
    )
    trainer.train()
    trainer.save_model(args.output_dir)
    print(f"Saved GRPO RL adapter -> {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
