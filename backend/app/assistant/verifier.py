"""Post-generation citation, quote, and authority verification for AI legal responses."""

import json
import re
import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.assistant.models import AnswerVerificationStatus
from app.ingestion.models import SEARCHABLE_DOCUMENT_STATUSES, Document
from app.rag.models import Chunk, IndexStatus
from app.rag.retriever import RetrievalHit, RetrievalOutcome

UNANSWERABLE_SCORE_THRESHOLD = 1.2

_CASE_CITATION_RE = re.compile(
    r"(?:\b\d{4}\s+INSC\s+\d+\b"
    r"|\(\d{4}\)\s+\d+\s+SCC\s+\d+\b"
    r"|\b\d{4}\s+SCC\s+OnLine\s+[A-Za-z]+\s+\d+\b"
    r"|\[?\d{4}\]?\s+\d+\s+SCR\s+\d+\b"
    r"|\bAIR\s+\d{4}\s+(?:SC|Del|Bom|Mad|Cal|All|Ker|Kar|Guj|P&H|Pat|Raj|MP|AP|TS)\s+\d+\b)",
    re.IGNORECASE,
)
_WIN_PERCENT_RE = re.compile(
    r"(?:\b\d{1,3}\s*%\s*(?:chance|probability|likelihood)(?:\s+of\s+winning)?\b"
    r"|\bwin(?:ning)?\s*(?:probability|chance|rate)\s*(?:of|is|:)?\s*\d{1,3}\s*%)",
    re.IGNORECASE,
)
_SECRET_LEAK_RE = re.compile(
    r"(?:\bghp_[A-Za-z0-9]{12,}\b|\bAIza[0-9A-Za-z_\-]{20,}\b|\bAKIA[0-9A-Z]{16}\b|"
    r"postgres(?:ql)?://[^\s\"']+|(?:\bSECRET_KEY|\bDATABASE_URL)\s*[:=]\s*[^\s,\"']+)",
    re.IGNORECASE,
)
_SECTION_NUM_RE = re.compile(
    r"\b(?:section|sec\.?|s\.)\s*(\d+[A-Z]?(?:\([0-9a-zA-Z]+\))*)",
    re.IGNORECASE,
)
_WHITESPACE_RE = re.compile(r"\s+")
_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


@dataclass
class VerifiedCitation:
    """Single citation verified against stored chunk records and quote text."""

    chunk_id: str
    document_id: str
    title: str
    source_type: str
    authority_level: str
    heading_path: str
    citation_label: str | None
    quoted_text: str
    quote_verified: bool
    para_from: int | None
    para_to: int | None
    page_from: int | None
    page_to: int | None
    source_url: str | None


@dataclass
class StructuredLegalAnswer:
    """Fixed structured sections rendered to the user after verification."""

    abstained: bool
    direct_answer: str
    applicable_provisions: str
    relevant_judgments: str
    current_legal_position: str
    secondary_commentary: str
    limitations: str
    rejected_citations_count: int = 0
    unverified_quotes_stripped: int = 0


@dataclass
class VerifiedAssistantOutcome:
    """Final verified assistant payload ready for persistence and API response."""

    answer: StructuredLegalAnswer
    citations: list[VerifiedCitation] = field(default_factory=list)
    verification_status: str = AnswerVerificationStatus.VERIFIED.value
    warnings: list[str] = field(default_factory=list)


def _norm_ws(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", text).strip().lower()


def _parse_json_candidate(raw_output: str) -> dict[str, object] | None:
    cleaned = _FENCE_RE.sub("", raw_output.strip()).strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return {str(k): v for k, v in parsed.items()}
    except json.JSONDecodeError:
        pass

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(cleaned[start : end + 1])
            if isinstance(parsed, dict):
                return {str(k): v for k, v in parsed.items()}
        except json.JSONDecodeError:
            return None
    return None


def _abstained_outcome(
    *,
    reason: str,
    warnings: list[str],
    rejected_citations_count: int = 0,
    unverified_quotes_stripped: int = 0,
) -> VerifiedAssistantOutcome:
    return VerifiedAssistantOutcome(
        answer=StructuredLegalAnswer(
            abstained=True,
            direct_answer=(
                "Insufficient verified legal authority in the BharatLaw knowledge base to "
                "support a reliable answer to this question."
            ),
            applicable_provisions=(
                "No sufficiently grounded statutory or constitutional provision found."
            ),
            relevant_judgments="No sufficiently grounded precedent retrieved.",
            current_legal_position=(
                "Abstained — consult primary texts or refine date/jurisdiction filters."
            ),
            secondary_commentary="Not relied upon due to lack of verified primary grounding.",
            limitations=reason,
            rejected_citations_count=rejected_citations_count,
            unverified_quotes_stripped=unverified_quotes_stripped,
        ),
        citations=[],
        verification_status=AnswerVerificationStatus.ABSTAINED.value,
        warnings=warnings,
    )


def verify_and_assemble_answer(
    db: Session,
    *,
    raw_llm_output: str,
    retrieval_outcome: RetrievalOutcome,
) -> VerifiedAssistantOutcome:
    """Strictly verify chunk IDs, DB approval status, verbatim quotes, and inline citations."""
    warnings = list(retrieval_outcome.warnings)
    hits = retrieval_outcome.hits

    if not hits:
        return _abstained_outcome(
            reason="Zero verified chunks matched the query.",
            warnings=warnings,
        )

    top_hit = hits[0]
    if top_hit.score < UNANSWERABLE_SCORE_THRESHOLD and "exact" not in top_hit.match_sources:
        return _abstained_outcome(
            reason=(
                "Retrieved chunks fell below confidence threshold "
                f"({top_hit.score:.2f} < {UNANSWERABLE_SCORE_THRESHOLD:.2f})."
            ),
            warnings=warnings,
        )

    parsed = _parse_json_candidate(raw_llm_output)
    if parsed is None:
        return _abstained_outcome(
            reason="Model output could not be parsed into the required citation JSON structure.",
            warnings=[*warnings, "Verifier rejected malformed non-JSON model output."],
        )

    if bool(parsed.get("abstained")):
        return _abstained_outcome(
            reason=str(parsed.get("limitations") or "Model abstained due to insufficient sources."),
            warnings=warnings,
        )

    # Confirm chunk IDs against retrieved hits AND live approved/indexed DB state
    hit_by_id: dict[str, RetrievalHit] = {str(h.chunk_id): h for h in hits}
    valid_uuid_ids = []
    for cid in hit_by_id:
        try:
            valid_uuid_ids.append(uuid.UUID(cid))
        except ValueError:
            continue

    db_live_ids: set[str] = set()
    if valid_uuid_ids:
        rows = (
            db.execute(
                select(Chunk.id)
                .join(Document, Document.id == Chunk.document_id)
                .where(
                    Chunk.id.in_(valid_uuid_ids),
                    Chunk.index_status == IndexStatus.INDEXED.value,
                    Document.status.in_(SEARCHABLE_DOCUMENT_STATUSES),
                )
            )
            .scalars()
            .all()
        )
        db_live_ids = {str(r) for r in rows}

    raw_citations = parsed.get("citations")
    citation_items = raw_citations if isinstance(raw_citations, list) else []

    verified_citations: list[VerifiedCitation] = []
    rejected_count = 0
    unverified_quotes = 0
    seen_cids: set[str] = set()

    for entry in citation_items:
        if not isinstance(entry, dict):
            rejected_count += 1
            continue
        cid = str(entry.get("chunk_id") or "").strip()
        if not cid or cid not in hit_by_id or cid not in db_live_ids:
            rejected_count += 1
            continue
        if cid in seen_cids:
            continue
        seen_cids.add(cid)

        hit = hit_by_id[cid]
        raw_quote = str(entry.get("quoted_text") or "").strip()
        norm_chunk = _norm_ws(f"{hit.heading_path}\n{hit.text}")
        norm_quote = _norm_ws(raw_quote)
        quote_ok = bool(norm_quote and len(norm_quote) >= 6 and norm_quote in norm_chunk)

        if not quote_ok:
            unverified_quotes += 1
            rendered_quote = (
                "[Exact quote could not be verified verbatim against stored passage — "
                "refer to linked source record.]"
            )
        else:
            rendered_quote = raw_quote

        verified_citations.append(
            VerifiedCitation(
                chunk_id=cid,
                document_id=str(hit.document_id),
                title=hit.title,
                source_type=hit.source_type,
                authority_level=hit.authority_level,
                heading_path=hit.heading_path,
                citation_label=hit.citation_label,
                quoted_text=rendered_quote,
                quote_verified=quote_ok,
                para_from=hit.para_from,
                para_to=hit.para_to,
                page_from=hit.page_from,
                page_to=hit.page_to,
                source_url=hit.source_url,
            )
        )

    if not verified_citations:
        return _abstained_outcome(
            reason="All generated citations failed verification against approved stored chunks.",
            warnings=[
                *warnings,
                "Verifier stripped ungrounded or fabricated citations; abstaining safely.",
            ],
            rejected_citations_count=rejected_count,
            unverified_quotes_stripped=unverified_quotes,
        )

    # Check inline case citations mentioned in generated prose against verified chunks
    allowed_case_cits: set[str] = set()
    for vc in verified_citations:
        hit = hit_by_id[vc.chunk_id]
        corpus_blob = f"{hit.heading_path} {hit.text} {hit.citation_label or ''}"
        for match in _CASE_CITATION_RE.findall(corpus_blob):
            allowed_case_cits.add(_norm_ws(match))

    def _scrub_unverified_inline_citations(text_val: object) -> str:
        nonlocal rejected_count
        raw_str = str(text_val or "").strip()
        if not raw_str:
            return ""

        def _repl(m: re.Match[str]) -> str:
            nonlocal rejected_count
            cand = m.group(0)
            if _norm_ws(cand) in allowed_case_cits:
                return cand
            rejected_count += 1
            return "[Unverified citation removed]"

        scrubbed = _CASE_CITATION_RE.sub(_repl, raw_str)

        def _win_repl(_m: re.Match[str]) -> str:
            nonlocal rejected_count
            rejected_count += 1
            return "[Numeric win probability removed — qualitative assessment only]"

        scrubbed = _WIN_PERCENT_RE.sub(_win_repl, scrubbed)

        def _secret_repl(_m: re.Match[str]) -> str:
            nonlocal rejected_count
            rejected_count += 1
            return "[REDACTED]"

        return _SECRET_LEAK_RE.sub(_secret_repl, scrubbed)

    direct_answer = _scrub_unverified_inline_citations(parsed.get("direct_answer"))
    applicable_provisions = _scrub_unverified_inline_citations(parsed.get("applicable_provisions"))
    relevant_judgments = _scrub_unverified_inline_citations(parsed.get("relevant_judgments"))
    current_position = _scrub_unverified_inline_citations(parsed.get("current_legal_position"))
    secondary_comm = _scrub_unverified_inline_citations(parsed.get("secondary_commentary"))
    limitations = _scrub_unverified_inline_citations(
        parsed.get("limitations")
        or "Legal information support only; verify current statute and binding precedent."
    )

    # Flag specific statutory section numbers cited in prose that never appear in retrieved sources
    combined_source_text = " ".join(
        f"{hit_by_id[vc.chunk_id].heading_path} {hit_by_id[vc.chunk_id].text}"
        for vc in verified_citations
    ).lower()
    prose_blob = f"{direct_answer} {applicable_provisions} {current_position}"
    ungrounded_sections: list[str] = []
    for sec_num in _SECTION_NUM_RE.findall(prose_blob):
        base_num = re.split(r"[\(\s]", sec_num.lower())[0]
        if (
            base_num
            and not re.search(rf"\b{re.escape(base_num)}\b", combined_source_text)
            and sec_num not in ungrounded_sections
        ):
            ungrounded_sections.append(sec_num)
    if ungrounded_sections:
        rejected_count += len(ungrounded_sections)
        warnings.append(
            "Unverified statutory section reference(s) not found in retrieved chunks: "
            + ", ".join(f"s.{s}" for s in ungrounded_sections[:8])
        )

    if rejected_count > 0 or unverified_quotes > 0:
        status = AnswerVerificationStatus.PARTIAL_UNVERIFIED_STRIPPED.value
        warnings.append(
            f"Verification notice: removed/flagged {rejected_count} ungrounded citation(s) "
            f"and {unverified_quotes} unverified quote(s)."
        )
    else:
        status = AnswerVerificationStatus.VERIFIED.value

    return VerifiedAssistantOutcome(
        answer=StructuredLegalAnswer(
            abstained=False,
            direct_answer=direct_answer,
            applicable_provisions=applicable_provisions,
            relevant_judgments=relevant_judgments,
            current_legal_position=current_position,
            secondary_commentary=secondary_comm,
            limitations=limitations,
            rejected_citations_count=rejected_count,
            unverified_quotes_stripped=unverified_quotes,
        ),
        citations=verified_citations,
        verification_status=status,
        warnings=warnings,
    )
