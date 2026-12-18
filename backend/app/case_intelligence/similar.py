"""Balanced similar-case precedent discovery separating favourable, adverse & mixed cases."""

import re
import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.case_intelligence.models import OutcomeBucket
from app.cases.models import CaseWorkspace
from app.ingestion.models import SEARCHABLE_DOCUMENT_STATUSES, Document
from app.judgments.models import Judgment, PrecedentTreatment

_WORD_RE = re.compile(r"[A-Za-z0-9]{3,}")
_SEC_RE = re.compile(r"\bSection(?:s)?\s+(\d+[A-Z]?)\b", re.IGNORECASE)
_ART_RE = re.compile(r"\bArticle(?:s)?\s+(\d+[A-Z]?)\b", re.IGNORECASE)

_RELIEF_SEEKING_ROLES: frozenset[str] = frozenset(
    {"petitioner", "appellant", "plaintiff", "complainant", "accused"}
)


@dataclass(frozen=True)
class SimilarPrecedentCandidate:
    """Comparable judicial decision evaluated with explicit outcome bucket & treatments."""

    judgment_id: uuid.UUID
    outcome_bucket: str
    similarity_score: float
    similarities: list[str] = field(default_factory=list)
    differences: list[str] = field(default_factory=list)
    arguments_accepted: list[str] = field(default_factory=list)
    arguments_rejected: list[str] = field(default_factory=list)
    relevant_paragraphs: list[int] = field(default_factory=list)
    subsequent_treatment_summary: str | None = None


def _classify_outcome_bucket(
    *,
    disposal: str | None,
    user_role: str,
    treatments_received: list[PrecedentTreatment],
) -> str:
    """Classify precedent as favourable, unfavourable, or mixed without predicting odds."""
    treatment_types = {t.relation.lower() for t in treatments_received}
    if "overruled" in treatment_types or "reversed" in treatment_types:
        return OutcomeBucket.UNFAVOURABLE.value

    disp = (disposal or "").strip().lower()
    seeking = user_role.strip().lower() in _RELIEF_SEEKING_ROLES

    if not disp or "partly" in disp or "modified" in disp or "remand" in disp:
        return OutcomeBucket.MIXED.value

    relief_granted = any(
        kw in disp for kw in ("allowed", "granted", "quashed", "acquitted", "decreed")
    )
    relief_denied = any(
        kw in disp for kw in ("dismissed", "rejected", "convicted", "refused", "denied")
    )

    if relief_granted and not relief_denied:
        return OutcomeBucket.FAVOURABLE.value if seeking else OutcomeBucket.UNFAVOURABLE.value
    if relief_denied and not relief_granted:
        return OutcomeBucket.UNFAVOURABLE.value if seeking else OutcomeBucket.FAVOURABLE.value
    return OutcomeBucket.MIXED.value


def discover_similar_precedents(
    db: Session,
    *,
    case: CaseWorkspace,
    limit: int = 12,
) -> list[SimilarPrecedentCandidate]:
    """Search verified public judgments returning balanced favourable, adverse & mixed matches."""
    case_chunks = [
        case.title,
        case.category,
        case.court_name or "",
        case.state or "",
        case.summary or "",
        case.relief_sought or "",
    ]
    for doc in case.documents:
        if doc.extracted_text:
            case_chunks.append(doc.extracted_text[:4000])
    for fact in case.facts:
        case_chunks.append(fact.fact_text)

    case_blob = " ".join(case_chunks)
    case_tokens = {tok.lower() for tok in _WORD_RE.findall(case_blob)}
    case_sections = {m.upper() for m in _SEC_RE.findall(case_blob)}
    case_articles = {m.upper() for m in _ART_RE.findall(case_blob)}

    judgments = (
        db.execute(
            select(Judgment)
            .join(Document, Document.id == Judgment.document_id)
            .options(joinedload(Judgment.court), joinedload(Judgment.paragraphs))
            .where(
                Document.status.in_(SEARCHABLE_DOCUMENT_STATUSES),
                Judgment.verification_status.in_(("approved", "published")),
            )
        )
        .unique()
        .scalars()
        .all()
    )
    if not judgments:
        return []

    j_ids = [j.id for j in judgments]
    treatments = (
        db.execute(
            select(PrecedentTreatment).where(PrecedentTreatment.earlier_judgment_id.in_(j_ids))
        )
        .scalars()
        .all()
    )
    treatments_by_earlier: dict[uuid.UUID, list[PrecedentTreatment]] = {}
    for tr in treatments:
        treatments_by_earlier.setdefault(tr.earlier_judgment_id, []).append(tr)

    scored: list[SimilarPrecedentCandidate] = []
    for jud in judgments:
        j_secs = {str(s).upper() for s in (jud.sections_referenced or [])}
        j_arts = {str(a).upper() for a in (jud.articles_referenced or [])}
        para_texts = [p.text for p in sorted(jud.paragraphs, key=lambda x: x.para_number)]
        j_blob = " ".join([jud.case_title, *para_texts])
        j_secs |= {m.upper() for m in _SEC_RE.findall(j_blob)}
        j_arts |= {m.upper() for m in _ART_RE.findall(j_blob)}

        j_tokens = {tok.lower() for tok in _WORD_RE.findall(j_blob)}
        overlap = case_tokens & j_tokens
        token_sim = len(overlap) / max(1, min(len(case_tokens), len(j_tokens)) or 1)
        sec_overlap = sorted(case_sections & j_secs)
        art_overlap = sorted(case_articles & j_arts)

        score = token_sim + 0.35 * len(sec_overlap) + 0.35 * len(art_overlap)
        if case.state and jud.court and jud.court.state == case.state:
            score += 0.15
        if score < 0.08:
            continue

        tr_list = treatments_by_earlier.get(jud.id, [])
        bucket = _classify_outcome_bucket(
            disposal=jud.disposal,
            user_role=case.user_role,
            treatments_received=tr_list,
        )

        similarities: list[str] = []
        if sec_overlap:
            similarities.append(f"Shared statutory section(s): {', '.join(sec_overlap)}")
        if art_overlap:
            similarities.append(f"Shared Constitutional Article(s): {', '.join(art_overlap)}")
        if overlap:
            top_terms = ", ".join(sorted(overlap)[:6])
            similarities.append(f"Shared legal/factual terminology: {top_terms}")
        if not similarities:
            similarities.append("Comparable subject-matter issues identified in judgment text.")

        differences: list[str] = []
        if jud.decision_date and case.incident_date:
            differences.append(
                f"Judgment decided on {jud.decision_date.isoformat()} vs case incident date "
                f"{case.incident_date.isoformat()}."
            )
        if jud.court:
            differences.append(
                f"Decided by {jud.court.name} ({jud.court.binding_scope}); verify applicability."
            )

        accepted: list[str] = []
        rejected: list[str] = []
        rel_paras: list[int] = []
        for p in sorted(jud.paragraphs, key=lambda x: x.para_number):
            p_toks = {t.lower() for t in _WORD_RE.findall(p.text)}
            if p_toks & case_tokens:
                rel_paras.append(p.para_number)
            lower_p = p.text.lower()
            if any(k in lower_p for k in ("allowed", "upheld", "accepted", "quashed")):
                accepted.append(f"Para {p.para_number}: {p.text[:180]}")
            if any(k in lower_p for k in ("rejected", "dismissed", "declined", "not sustainable")):
                rejected.append(f"Para {p.para_number}: {p.text[:180]}")

        tr_summary = (
            "; ".join(f"{t.relation} (Para {t.evidence_para})" for t in tr_list)
            if tr_list
            else "No adverse subsequent treatment recorded in database."
        )

        scored.append(
            SimilarPrecedentCandidate(
                judgment_id=jud.id,
                outcome_bucket=bucket,
                similarity_score=round(score, 4),
                similarities=similarities,
                differences=differences,
                arguments_accepted=accepted[:3]
                or [f"Final disposal: {jud.disposal or 'See full text'}"],
                arguments_rejected=rejected[:3],
                relevant_paragraphs=rel_paras[:5]
                or ([jud.paragraphs[0].para_number] if jud.paragraphs else []),
                subsequent_treatment_summary=tr_summary[:500],
            )
        )

    scored.sort(key=lambda item: item.similarity_score, reverse=True)
    return scored[:limit]
