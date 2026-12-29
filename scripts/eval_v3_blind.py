"""Blind evaluation harness for BharatLaw AI (keeps unseen Cases 5–8 outside the repo).

Usage (from repo root):
  .venv\\Scripts\\python.exe scripts\\eval_v3_blind.py --cases-dir C:\\path\\to\\blind_pdfs
  .venv\\Scripts\\python.exe scripts\\eval_v3_blind.py --cases-dir C:\\path\\to\\blind_pdfs ^
    --rubric C:\\path\\to\\rubric.json

Scores every PDF strictly at runtime (never writes cases into DB or git):
  - Extracted question count & per-question coverage
  - Actual LLM execution status (flags silent non-model fallback)
  - Verbatim quote verification / stripped quotes count
  - Policy check: zero numeric win-% predictions
  - Cross-domain filler leak detection (e.g. Vihaan Kumar / NI Act / CCTV in unrelated cases)
  - Optional external JSON rubric keyword/term checks (never committed to repo)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

_WIN_PCT_RE = re.compile(r"\b\d{1,3}\s*%\s*(?:chance|probability|likely|win)\b", re.IGNORECASE)
_LEAK_RULES: dict[str, tuple[str, ...]] = {
    "family_maintenance": (
        "vihaan kumar",
        "ni act",
        "section 138",
        "pocso",
        "bank return memo",
        "cctv footage",
    ),
    "motor_accident": ("vihaan kumar", "ni act", "section 138", "pocso", "bank return memo"),
    "cyber_bank_fraud": ("vihaan kumar", "ni act", "section 138", "pocso", "iron rod"),
    "labour_termination": (
        "vihaan kumar",
        "ni act",
        "section 138",
        "digital signature",
        "iron rod",
    ),
}


async def _eval_one(pdf_path: Path, rubric_terms: dict[str, list[str]]) -> dict[str, object]:
    from app.assistant.llm import get_llm_provider
    from app.core.config import get_settings
    from app.db.session import get_session_factory
    from app.rag.embeddings import get_embedding_provider
    from app.rag.keyword_search import SqlKeywordSearch
    from app.rag.reranker import get_rerank_provider
    from app.rag.vector_store import get_vector_store
    from app.workflows.agent1_intake import run_agent1_intake
    from app.workflows.agent2_solver import run_agent2_solver

    settings = get_settings()
    pdf_bytes = await asyncio.to_thread(pdf_path.read_bytes)
    intake, combined_text = run_agent1_intake(
        prompt="Analyze all questions in this attached case PDF strictly from verified Indian law.",
        pdf_bytes=pdf_bytes,
        pdf_filename=pdf_path.name,
        explicit_as_of_date=None,
    )
    db = get_session_factory()()
    try:
        analysis = await run_agent2_solver(
            db,
            intake=intake,
            combined_text=combined_text,
            embedder=get_embedding_provider(settings),
            vector_store=get_vector_store(settings),
            keyword_search=SqlKeywordSearch(db),
            reranker=get_rerank_provider(settings),
            llm=get_llm_provider(settings),
            timeout_seconds=180.0,
            use_llm=True,
        )
    finally:
        db.close()

    domain = ",".join(intake.case_types) if intake.case_types else "unknown"
    qa_items = analysis.question_answers
    blob = json.dumps(analysis.model_dump(mode="json"), ensure_ascii=False).lower()
    win_pct_hits = _WIN_PCT_RE.findall(blob)
    leaked: list[str] = []
    for ct in intake.case_types:
        for tok in _LEAK_RULES.get(ct, ()):
            if tok in blob and tok not in leaked:
                leaked.append(tok)

    required = rubric_terms.get(pdf_path.name, [])
    matched_req = [t for t in required if t.lower() in blob]
    missing_req = [t for t in required if t.lower() not in blob]

    return {
        "file": pdf_path.name,
        "domain": domain,
        "incident_date": str(intake.incident_date),
        "criminal_regime": intake.criminal_regime,
        "verification_status": analysis.verification_status,
        "llm_status": analysis.llm_status,
        "llm_detail": analysis.llm_detail,
        "questions_extracted": len(intake.extracted_questions),
        "questions_answered_or_abstained": len(qa_items),
        "citations_count": len(analysis.citations),
        "verified_quotes_count": sum(1 for c in analysis.citations if c.quote_verified),
        "unverified_quotes_stripped": analysis.unverified_quotes_stripped,
        "rejected_citations_count": analysis.rejected_citations_count,
        "win_pct_violations": win_pct_hits,
        "cross_domain_leaks": leaked,
        "rubric_hits": f"{len(matched_req)}/{len(required)}" if required else "n/a",
        "rubric_missing": missing_req,
        "sample_citations": [c.heading_path for c in analysis.citations[:5]],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Blind evaluation runner for unseen case PDFs")
    parser.add_argument("--cases-dir", required=True, help="External folder of unseen test PDFs")
    parser.add_argument("--db", default="data/offline/bharatlaw_offline.db")
    parser.add_argument("--rubric", default="", help="Optional external JSON {filename: [terms]}")
    parser.add_argument("--out", default="", help="Optional output JSON report path")
    args = parser.parse_args()

    os.environ.setdefault("APP_MODE", "offline")
    os.environ.setdefault(
        "DATABASE_URL", f"sqlite+pysqlite:///{Path(args.db).resolve().as_posix()}"
    )

    cases_dir = Path(args.cases_dir)
    pdfs = sorted(cases_dir.glob("*.pdf"))
    if not pdfs:
        print(f"No PDFs found in {cases_dir}")
        return 1

    rubric: dict[str, list[str]] = {}
    if args.rubric and Path(args.rubric).exists():
        rubric = json.loads(Path(args.rubric).read_text(encoding="utf-8"))

    rows: list[dict[str, object]] = []
    for pdf in pdfs:
        print(f"Evaluating: {pdf.name} ...")
        row = asyncio.run(_eval_one(pdf, rubric))
        rows.append(row)
        print(
            f"  domain={row['domain']} | llm={row['llm_status']} | "
            f"Q={row['questions_answered_or_abstained']}/{row['questions_extracted']} | "
            f"cits={row['citations_count']} | win%_bad={len(row['win_pct_violations'])} | "  # type: ignore[arg-type]
            f"leaks={row['cross_domain_leaks']} | rubric={row['rubric_hits']}"
        )

    if args.out:
        Path(args.out).write_text(json.dumps(rows, indent=2), encoding="utf-8")
        print(f"Saved report -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
