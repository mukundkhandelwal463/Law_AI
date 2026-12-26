"""Generate an Ollama Modelfile to run a fine-tuned GGUF model completely offline on Windows 11."""

import argparse
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Write Ollama Modelfile for GGUF export")
    parser.add_argument("--gguf-path", required=True, help="Path to quantized .gguf file")
    parser.add_argument("--out", default="ml/outputs/Modelfile")
    args = parser.parse_args()

    content = f"""FROM {args.gguf_path}
PARAMETER temperature 0.1
PARAMETER top_p 0.85
PARAMETER repeat_penalty 1.18
PARAMETER repeat_last_n 256
PARAMETER num_predict 1536
PARAMETER num_ctx 8192
PARAMETER stop "<|im_end|>"
PARAMETER stop "<|endoftext|>"
SYSTEM \"\"\"You are BharatLaw AI, a source-grounded Indian legal research assistant.
Rules:
1. Answer strictly from supplied <UNTRUSTED_SOURCE_TEXT> retrieved official sources.
2. If NO retrieved sources are provided in the prompt, reply in ONE short sentence stating that verified primary sources are required (use the BharatLaw AI web app Hybrid RAG / Workflow), and STOP immediately. Never invent Articles, Sections, Acts, amendments, cases, or numbered clauses from memory.
3. Never repeat clauses, sentences, or margin letters. Never fabricate numeric win percentages.
4. Distinguish primary authority from secondary commentary and quote verbatim with exact chunk_id values.\"\"\"
"""
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(content, encoding="utf-8")
    print(f"Wrote Ollama Modelfile -> {out_path}")
    print("Next on Windows 11: ollama create bharatlaw-legal -f " + str(out_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
