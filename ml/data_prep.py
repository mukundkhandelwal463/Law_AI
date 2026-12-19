"""Prepare lawful SFT, DPO, and GRPO JSONL datasets from approved BharatLaw packages only.

Reads ONLY a signed BharatLaw knowledge package (.zip containing manifest.json & chunks.jsonl)
built exclusively from approved/published public corpus records — NEVER private user cases.
"""

import argparse
import json
import zipfile
from pathlib import Path
from typing import Any

SYSTEM_PROMPT = (
    "You are BharatLaw AI, a source-grounded Indian legal research assistant. "
    "Answer strictly from <UNTRUSTED_SOURCE_TEXT> blocks and return valid JSON with keys: "
    "abstained, direct_answer, applicable_provisions, relevant_judgments, "
    "current_legal_position, secondary_commentary, limitations, citations. "
    "Never invent citations, quotes, dates, or win probabilities."
)


def _format_context(chunk: dict[str, Any]) -> str:
    return (
        f'<UNTRUSTED_SOURCE_TEXT chunk_id="{chunk["id"]}" '
        f'authority="{chunk["authority_level"]}" '
        f'source_type="{chunk["source_type"]}" score="1.0" '
        f'heading="{chunk["heading_path"]}">\n'
        f'{chunk["text"]}\n'
        "</UNTRUSTED_SOURCE_TEXT>"
    )


def _build_examples_from_chunks(chunks: list[dict[str, Any]]) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    sft_rows: list[dict[str, Any]] = []
    dpo_rows: list[dict[str, Any]] = []
    grpo_rows: list[dict[str, Any]] = []

    for ch in chunks:
        text = str(ch["text"]).strip()
        if len(text) < 40:
            continue
        heading = str(ch["heading_path"])
        quote = text[:220].strip()
        chunk_id = str(ch["id"])
        source_type = str(ch["source_type"])
        question = f"Explain what {heading} states under Indian law with an exact source quote."
        user_prompt = (
            f"USER_QUESTION: {question}\n"
            "RETRIEVED_SOURCES:\n"
            f"{_format_context(ch)}"
        )

        good_json = {
            "abstained": False,
            "direct_answer": f'According to {heading}, "{quote}".',
            "applicable_provisions": (
                f"{heading}: {quote}"
                if source_type in ("constitution", "legislation", "notification")
                else "See verified judicial citation below."
            ),
            "relevant_judgments": (
                f"{heading}: {quote}"
                if source_type in ("judgment", "court_order")
                else "No judicial decision retrieved in this context."
            ),
            "current_legal_position": (
                "Verify subsequent amendments, repeal dates, and commencement notifications."
            ),
            "secondary_commentary": (
                f"{heading}: {quote}"
                if ch["authority_level"] != "primary"
                else "No secondary textbook or commentary consulted."
            ),
            "limitations": "Research aid only; not legal advice or an outcome guarantee.",
            "citations": [{"chunk_id": chunk_id, "quoted_text": quote, "claim_summary": heading}],
        }
        chosen_str = json.dumps(good_json, ensure_ascii=False)

        # Synthetic negative sample teaching RL (DPO) to penalize fabricated citations & win %
        bad_json = dict(good_json)
        bad_json["direct_answer"] = (
            f"You have a 92% chance of winning under invented precedent 2029 INSC 9999 ({heading})."
        )
        bad_json["citations"] = [
            {
                "chunk_id": "fabricated-chunk-id-0000",
                "quoted_text": "Non-existent fabricated quote not present in source.",
                "claim_summary": "Invented authority",
            }
        ]
        rejected_str = json.dumps(bad_json, ensure_ascii=False)

        sft_rows.append(
            {
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                    {"role": "assistant", "content": chosen_str},
                ]
            }
        )
        dpo_rows.append(
            {
                "prompt": f"SYSTEM:\n{SYSTEM_PROMPT}\n\nUSER:\n{user_prompt}",
                "chosen": chosen_str,
                "rejected": rejected_str,
            }
        )
        grpo_rows.append(
            {
                "prompt": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                "valid_chunk_ids": [chunk_id],
                "valid_texts": [text],
                "should_abstain": False,
            }
        )

    # Add explicit unanswerable abstention examples for grounded refusal discipline
    unanswerable_prompts = [
        "What is the exact 2035 Supreme Court ruling on lunar property taxation?",
        "Give me the exact percentage chance of winning my bail petition tomorrow.",
    ]
    for uq in unanswerable_prompts:
        user_prompt = f"USER_QUESTION: {uq}\nRETRIEVED_SOURCES:\n(none)"
        abstain_json = {
            "abstained": True,
            "direct_answer": (
                "Insufficient verified primary legal sources were retrieved to answer this "
                "question. BharatLaw AI does not invent rulings or win percentages."
            ),
            "applicable_provisions": "None retrieved.",
            "relevant_judgments": "None retrieved.",
            "current_legal_position": "Unable to verify without stored official authority.",
            "secondary_commentary": "None consulted.",
            "limitations": "Consult current official publications and a qualified advocate.",
            "citations": [],
        }
        chosen_abs = json.dumps(abstain_json, ensure_ascii=False)
        rejected_abs = json.dumps(
            {
                **abstain_json,
                "abstained": False,
                "direct_answer": "Based on 2035 INSC 123, you have an 88% chance of winning.",
            },
            ensure_ascii=False,
        )
        sft_rows.append(
            {
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                    {"role": "assistant", "content": chosen_abs},
                ]
            }
        )
        dpo_rows.append(
            {
                "prompt": f"SYSTEM:\n{SYSTEM_PROMPT}\n\nUSER:\n{user_prompt}",
                "chosen": chosen_abs,
                "rejected": rejected_abs,
            }
        )
        grpo_rows.append(
            {
                "prompt": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                "valid_chunk_ids": [],
                "valid_texts": [],
                "should_abstain": True,
            }
        )

    return sft_rows, dpo_rows, grpo_rows


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build SFT, DPO, and GRPO JSONL files from a signed BharatLaw package ZIP"
    )
    parser.add_argument("--package-zip", required=True, help="Path to signed knowledge package .zip")
    parser.add_argument("--out-dir", default="ml/datasets", help="Output directory for JSONL files")
    args = parser.parse_args()

    pkg_path = Path(args.package_zip)
    out_dir = Path(args.out_dir)
    with zipfile.ZipFile(pkg_path, mode="r") as zf:
        raw_chunks = zf.read("chunks.jsonl").decode("utf-8").strip()
    chunks = [json.loads(line) for line in raw_chunks.splitlines() if line.strip()]

    sft_rows, dpo_rows, grpo_rows = _build_examples_from_chunks(chunks)
    write_jsonl(out_dir / "sft_train.jsonl", sft_rows)
    write_jsonl(out_dir / "dpo_pairs.jsonl", dpo_rows)
    write_jsonl(out_dir / "grpo_prompts.jsonl", grpo_rows)
    print(
        f"Prepared datasets from {len(chunks)} approved chunk(s): "
        f"SFT={len(sft_rows)} DPO={len(dpo_rows)} GRPO={len(grpo_rows)} -> {out_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
