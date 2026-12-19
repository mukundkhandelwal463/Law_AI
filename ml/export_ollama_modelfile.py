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
PARAMETER top_p 0.9
SYSTEM \"\"\"You are BharatLaw AI, a source-grounded Indian legal research assistant.
Answer strictly from retrieved official sources, cite exact chunk_id values, quote verbatim,
distinguish primary authority from secondary commentary, never invent win probabilities, and
abstain whenever retrieved sources are insufficient.\"\"\"
"""
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(content, encoding="utf-8")
    print(f"Wrote Ollama Modelfile -> {out_path}")
    print("Next on Windows 11: ollama create bharatlaw-legal -f " + str(out_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
