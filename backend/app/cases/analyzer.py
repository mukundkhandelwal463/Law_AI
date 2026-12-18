"""Deterministic case-understanding engine separating alleged, established & court facts."""

import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime

from app.cases.models import (
    CaseCategory,
    CaseDocType,
    CaseDocument,
    CaseWorkspace,
    EvidenceStatus,
    FactCategory,
    TimelineVerificationStatus,
)
from app.legal.service import assess_criminal_code_regime

_PAGE_RE = re.compile(r"^\[Page\s+(\d+)(?:\s+·\s+OCR)?\]$", re.IGNORECASE)
_ISO_DATE_RE = re.compile(r"\b((?:19|20)\d{2}-\d{2}-\d{2})\b")
_DMY_SLASH_RE = re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-]((?:19|20)\d{2})\b")
_WRITTEN_DATE_RE = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+"
    r"(January|February|March|April|May|June|July|August|September|October|November|December)"
    r",?\s+((?:19|20)\d{2})\b",
    re.IGNORECASE,
)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
_MONTHS: dict[str, int] = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}


@dataclass(frozen=True)
class ExtractedFactDraft:
    """Fact extracted with source document, page number, and epistemic classification."""

    source_document_id: uuid.UUID | None
    page_number: int | None
    fact_category: str
    fact_text: str
    source_quote: str | None


@dataclass(frozen=True)
class ExtractedEventDraft:
    """Timeline entry distinguishing confirmed vs advocate-review dates."""

    source_document_id: uuid.UUID | None
    page_number: int | None
    event_date: date | None
    date_label: str
    event_type: str
    title: str
    description: str
    verification_status: str


@dataclass(frozen=True)
class ExtractedIssueDraft:
    """Legal, jurisdictional, limitation, or evidentiary issue."""

    source_document_id: uuid.UUID | None
    issue_type: str
    title: str
    description: str
    applicable_provisions: list[str]
    missing_facts: list[str]
    severity: str


@dataclass(frozen=True)
class ExtractedEvidenceDraft:
    """Evidence inventory row tracking uploaded vs missing/contradictory records."""

    case_document_id: uuid.UUID | None
    title: str
    evidence_type: str
    document_date: date | None
    source_party: str | None
    relevant_pages: str | None
    legal_issue_supported: str | None
    evidence_status: str
    notes: str | None


@dataclass
class CaseUnderstandingResult:
    """Complete structured output from analyzing a CaseWorkspace and its uploaded files."""

    status: str
    criminal_regime: str | None
    applicable_codes: list[str]
    facts: list[ExtractedFactDraft] = field(default_factory=list)
    issues: list[ExtractedIssueDraft] = field(default_factory=list)
    events: list[ExtractedEventDraft] = field(default_factory=list)
    evidence: list[ExtractedEvidenceDraft] = field(default_factory=list)
    claims: list[str] = field(default_factory=list)
    defences: list[str] = field(default_factory=list)
    relief_requested: list[str] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    summary_text: str = ""


def _iter_page_sentences(raw_text: str) -> list[tuple[int, str]]:
    """Yield (page_number, sentence) pairs tracking [Page N] boundaries accurately."""
    current_page = 1
    out: list[tuple[int, str]] = []
    for line in raw_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        pm = _PAGE_RE.match(stripped)
        if pm:
            current_page = int(pm.group(1))
            continue
        for seg in _SENTENCE_SPLIT_RE.split(stripped):
            s = seg.strip()
            if len(s) >= 8:
                out.append((current_page, s))
    return out


def _extract_dates_in_text(text: str) -> list[tuple[date, str]]:
    found: list[tuple[date, str]] = []
    for m in _ISO_DATE_RE.finditer(text):
        try:
            d = date.fromisoformat(m.group(1))
            found.append((d, m.group(1)))
        except ValueError:
            pass
    for m in _DMY_SLASH_RE.finditer(text):
        try:
            d = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            found.append((d, m.group(0)))
        except ValueError:
            pass
    for m in _WRITTEN_DATE_RE.finditer(text):
        try:
            d = date(int(m.group(3)), _MONTHS[m.group(2).lower()], int(m.group(1)))
            found.append((d, m.group(0)))
        except (ValueError, KeyError):
            pass
    return found


def _classify_fact_category(doc_type: str, sentence: str) -> str:
    lowered = sentence.lower()
    if any(kw in lowered for kw in ("court found", "held that", "ordered that", "finding:")):
        return FactCategory.COURT_FOUND.value
    if doc_type in (CaseDocType.COURT_ORDER.value, CaseDocType.JUDGMENT.value):
        if any(kw in lowered for kw in ("directed", "dismissed", "allowed", "observed")):
            return FactCategory.COURT_FOUND.value
    if any(
        kw in lowered
        for kw in ("disputed", "denied", "contested", "rebutted", "contrary to", "denies")
    ):
        return FactCategory.DISPUTED.value
    if any(kw in lowered for kw in ("alleges", "alleged", "claims that", "contends", "accuses")):
        return FactCategory.USER_ALLEGED.value
    if doc_type in (
        CaseDocType.CONTRACT.value,
        CaseDocType.BANK_STATEMENT.value,
        CaseDocType.PROPERTY_RECORD.value,
        CaseDocType.LEGAL_NOTICE.value,
        CaseDocType.MEDICAL_RECORD.value,
        CaseDocType.CHARGE_SHEET.value,
        CaseDocType.COURT_ORDER.value,
    ):
        return FactCategory.DOCUMENT_ESTABLISHED.value
    return FactCategory.USER_ALLEGED.value


def _classify_event_type(doc_type: str, sentence: str) -> str:
    lowered = sentence.lower()
    if "fir" in lowered or doc_type == CaseDocType.FIR.value:
        return "fir"
    if any(kw in lowered for kw in ("incident", "offence occurred", "breach occurred")):
        return "incident"
    if "appeal" in lowered:
        return "appeal"
    if "hearing" in lowered or "listed on" in lowered:
        return "hearing"
    if (
        doc_type in (CaseDocType.COURT_ORDER.value, CaseDocType.JUDGMENT.value)
        or "order" in lowered
    ):
        return "court_order"
    if doc_type == CaseDocType.LEGAL_NOTICE.value or "notice" in lowered:
        return "notice"
    if "filed" in lowered or "filing" in lowered:
        return "filing"
    return "procedural"


def analyze_case_workspace(
    case: CaseWorkspace,
    documents: list[CaseDocument],
) -> CaseUnderstandingResult:
    """Analyze case metadata and uploaded private documents into structured legal intelligence."""
    facts: list[ExtractedFactDraft] = []
    events: list[ExtractedEventDraft] = []
    issues: list[ExtractedIssueDraft] = []
    evidence: list[ExtractedEvidenceDraft] = []
    claims: list[str] = []
    defences: list[str] = []
    relief_requested: list[str] = []
    missing_information: list[str] = []
    warnings: list[str] = []

    if case.summary and case.summary.strip():
        facts.append(
            ExtractedFactDraft(
                source_document_id=None,
                page_number=None,
                fact_category=FactCategory.USER_ALLEGED.value,
                fact_text=f"User case summary statement: {case.summary.strip()}",
                source_quote=case.summary.strip()[:300],
            )
        )

    if case.relief_sought and case.relief_sought.strip():
        relief_requested.append(case.relief_sought.strip())

    detected_dates: list[date] = []
    if case.incident_date is not None:
        detected_dates.append(case.incident_date)
        events.append(
            ExtractedEventDraft(
                source_document_id=None,
                page_number=None,
                event_date=case.incident_date,
                date_label=case.incident_date.isoformat(),
                event_type="incident",
                title="Recorded Incident / Accrual Date",
                description="Date supplied on case workspace intake record.",
                verification_status=TimelineVerificationStatus.CONFIRMED.value,
            )
        )
    if case.filing_date is not None:
        events.append(
            ExtractedEventDraft(
                source_document_id=None,
                page_number=None,
                event_date=case.filing_date,
                date_label=case.filing_date.isoformat(),
                event_type="filing",
                title="Filing / Institution Date",
                description="Filing date recorded in case workspace.",
                verification_status=TimelineVerificationStatus.CONFIRMED.value,
            )
        )

    doc_types_present = {d.case_doc_type for d in documents}
    has_criminal_markers = case.category == CaseCategory.CRIMINAL.value or bool(
        doc_types_present
        & {
            CaseDocType.FIR.value,
            CaseDocType.CHARGE_SHEET.value,
            CaseDocType.BAIL_APPLICATION.value,
        }
    )

    combined_text_lower: list[str] = [case.summary.lower() if case.summary else ""]
    for doc in documents:
        raw_txt = (doc.extracted_text or "").strip()
        combined_text_lower.append(raw_txt.lower())

        # Track uploaded document in evidence inventory honestly
        ev_status = EvidenceStatus.UPLOADED.value
        ev_notes = f"Uploaded as {doc.original_filename}."
        if doc.ocr_used and (doc.ocr_confidence is None or doc.ocr_confidence < 75.0):
            ev_status = EvidenceStatus.NEEDS_VERIFICATION.value
            ev_notes = (
                f"Scanned/image OCR confidence {doc.ocr_confidence or 0.0:.1f}% — verify text."
            )
            warnings.append(f"Low OCR confidence on '{doc.title}'; verify extracted dates/figures.")

        if doc.document_date is not None:
            events.append(
                ExtractedEventDraft(
                    source_document_id=doc.id,
                    page_number=1,
                    event_date=doc.document_date,
                    date_label=doc.document_date.isoformat(),
                    event_type=_classify_event_type(doc.case_doc_type, doc.title),
                    title=f"Document Date: {doc.title}",
                    description=f"Recorded date on {doc.case_doc_type} ({doc.original_filename}).",
                    verification_status=TimelineVerificationStatus.CONFIRMED.value,
                )
            )
            if doc.case_doc_type in (CaseDocType.FIR.value, CaseDocType.COMPLAINT.value):
                detected_dates.append(doc.document_date)

        evidence.append(
            ExtractedEvidenceDraft(
                case_document_id=doc.id,
                title=doc.title,
                evidence_type=doc.case_doc_type,
                document_date=doc.document_date,
                source_party=doc.source_label,
                relevant_pages=f"1–{doc.page_count}" if doc.page_count else "1",
                legal_issue_supported=f"Supports review of {doc.case_doc_type.replace('_', ' ')}",
                evidence_status=ev_status,
                notes=ev_notes,
            )
        )

        # Sentence-level extraction of facts, claims, defences, relief, and dates
        for page_num, sentence in _iter_page_sentences(raw_txt):
            lowered = sentence.lower()
            if any(kw in lowered for kw in ("ipc", "bns", "crpc", "bnss", "bsa", "fir", "bail")):
                has_criminal_markers = True

            fact_cat = _classify_fact_category(doc.case_doc_type, sentence)
            if len(facts) < 40:
                facts.append(
                    ExtractedFactDraft(
                        source_document_id=doc.id,
                        page_number=page_num,
                        fact_category=fact_cat,
                        fact_text=sentence[:700],
                        source_quote=sentence[:350],
                    )
                )

            if any(kw in lowered for kw in ("claims", "seeks", "damages", "compensation", "dues")):
                claims.append(f"{sentence[:250]} ({doc.title}, p. {page_num})")
            if any(kw in lowered for kw in ("defence", "denied", "no liability", "limitation bar")):
                defences.append(f"{sentence[:250]} ({doc.title}, p. {page_num})")
            if any(
                kw in lowered for kw in ("prayer", "relief", "quash", "grant bail", "injunction")
            ):
                relief_requested.append(f"{sentence[:250]} ({doc.title}, p. {page_num})")

            for found_date, label in _extract_dates_in_text(sentence):
                detected_dates.append(found_date)
                ev_type = _classify_event_type(doc.case_doc_type, sentence)
                ver_status = (
                    TimelineVerificationStatus.CONFIRMED.value
                    if doc.case_doc_type
                    in (
                        CaseDocType.COURT_ORDER.value,
                        CaseDocType.JUDGMENT.value,
                        CaseDocType.FIR.value,
                        CaseDocType.CONTRACT.value,
                        CaseDocType.LEGAL_NOTICE.value,
                    )
                    else TimelineVerificationStatus.REQUIRES_ADVOCATE_REVIEW.value
                )
                events.append(
                    ExtractedEventDraft(
                        source_document_id=doc.id,
                        page_number=page_num,
                        event_date=found_date,
                        date_label=label,
                        event_type=ev_type,
                        title=f"{ev_type.replace('_', ' ').title()} Date Reference ({label})",
                        description=f"{sentence[:220]} (Source: {doc.title}, p. {page_num})",
                        verification_status=ver_status,
                    )
                )

    full_blob = " ".join(combined_text_lower)

    # Identify missing expected evidence & information safely
    if not documents:
        missing_information.append(
            "Upload supporting documents to enable document-established analysis."
        )
        evidence.append(
            ExtractedEvidenceDraft(
                case_document_id=None,
                title="Primary Supporting Case Records",
                evidence_type="documentary",
                document_date=None,
                source_party=None,
                relevant_pages=None,
                legal_issue_supported="Foundational facts and maintainability",
                evidence_status=EvidenceStatus.MISSING.value,
                notes="No private case documents uploaded yet.",
            )
        )

    if has_criminal_markers and CaseDocType.FIR.value not in doc_types_present:
        missing_information.append("FIR / Complaint copy has not been uploaded.")
        evidence.append(
            ExtractedEvidenceDraft(
                case_document_id=None,
                title="Copy of FIR / Criminal Complaint",
                evidence_type=CaseDocType.FIR.value,
                document_date=None,
                source_party="Police / Complainant",
                relevant_pages=None,
                legal_issue_supported="Offence sections and incident date verification",
                evidence_status=EvidenceStatus.MISSING.value,
                notes="Required to confirm exact statutory sections and registration date.",
            )
        )

    if (
        case.category in (CaseCategory.CIVIL.value, CaseCategory.CORPORATE.value)
        and CaseDocType.CONTRACT.value not in doc_types_present
        and "agreement" in full_blob
    ):
        missing_information.append(
            "Signed agreement/contract copy referenced in summary is missing."
        )
        evidence.append(
            ExtractedEvidenceDraft(
                case_document_id=None,
                title="Executed Agreement / Contract Copy",
                evidence_type=CaseDocType.CONTRACT.value,
                document_date=None,
                source_party="Contracting Parties",
                relevant_pages=None,
                legal_issue_supported="Contractual breach, arbitration clause, and jurisdiction",
                evidence_status=EvidenceStatus.MISSING.value,
                notes="Referenced in matter; upload for clause and limitation analysis.",
            )
        )

    # Criminal law 1 July 2024 transition check using Phase 3 service helper
    effective_date = case.incident_date or (min(detected_dates) if detected_dates else None)
    criminal_regime: str | None = None
    applicable_codes: list[str] = []

    if has_criminal_markers:
        assessment = assess_criminal_code_regime(effective_date)
        criminal_regime = assessment.regime
        applicable_codes = assessment.applicable_codes
        if assessment.requires_event_date:
            missing_information.append(
                "Incident/offence date is missing; needed for IPC vs BNS determination."
            )
            issues.append(
                ExtractedIssueDraft(
                    source_document_id=None,
                    issue_type="applicable_law",
                    title="Criminal Code Regime Requires Incident Date Verification",
                    description=assessment.guidance,
                    applicable_provisions=["BNS 2023", "BNSS 2023", "BSA 2023", "IPC 1860"],
                    missing_facts=["Confirmed date of alleged offence/incident"],
                    severity="high",
                )
            )
        else:
            issues.append(
                ExtractedIssueDraft(
                    source_document_id=None,
                    issue_type="applicable_law",
                    title=f"Applicable Criminal Regime: {assessment.regime}",
                    description=assessment.guidance,
                    applicable_provisions=assessment.applicable_codes,
                    missing_facts=[],
                    severity="medium",
                )
            )

    if not case.court_name or not case.state:
        missing_information.append("Forum court name or state jurisdiction should be specified.")
        issues.append(
            ExtractedIssueDraft(
                source_document_id=None,
                issue_type="jurisdiction",
                title="Territorial & Subject-Matter Jurisdiction Check Needed",
                description=(
                    "Court name and state are incomplete; verify territorial jurisdiction and "
                    "pecuniary/subject-matter maintainability before filing."
                ),
                applicable_provisions=[],
                missing_facts=["Court forum", "State of cause of action"],
                severity="medium",
            )
        )

    if "limitation" in full_blob or "delay" in full_blob or effective_date is not None:
        issues.append(
            ExtractedIssueDraft(
                source_document_id=None,
                issue_type="limitation",
                title="Limitation Period & Condonation Verification",
                description=(
                    "Limitation must be calculated from confirmed accrual/order date after "
                    "accounting for certified-copy exclusions under Limitation Act, 1963."
                ),
                applicable_provisions=["Limitation Act, 1963"],
                missing_facts=(["Accrual / impugned order date"] if effective_date is None else []),
                severity="medium",
            )
        )

    # Check if disputed facts indicate contradictions needing review
    disputed_count = sum(1 for f in facts if f.fact_category == FactCategory.DISPUTED.value)
    if disputed_count > 0:
        evidence.append(
            ExtractedEvidenceDraft(
                case_document_id=None,
                title="Contested Facts / Disputed Claims Reconciliation",
                evidence_type="review_flag",
                document_date=None,
                source_party=None,
                relevant_pages=None,
                legal_issue_supported="Evidentiary weight and burden of proof",
                evidence_status=EvidenceStatus.CONTRADICTORY.value,
                notes=f"{disputed_count} disputed assertion(s) detected across submitted material.",
            )
        )

    # Deduplicate timeline events on (event_date, title) preserving order
    seen_ev: set[tuple[date | None, str]] = set()
    unique_events: list[ExtractedEventDraft] = []
    for ev in events:
        key = (ev.event_date, ev.title)
        if key not in seen_ev:
            seen_ev.add(key)
            unique_events.append(ev)
    unique_events.sort(key=lambda e: e.event_date or date.max)

    analysis_status = "completed" if (documents or case.summary) else "insufficient_data"
    est_count = sum(1 for f in facts if f.fact_category == FactCategory.DOCUMENT_ESTABLISHED.value)
    alg_count = sum(1 for f in facts if f.fact_category == FactCategory.USER_ALLEGED.value)
    crt_count = sum(1 for f in facts if f.fact_category == FactCategory.COURT_FOUND.value)
    summary_text = (
        f"Analyzed {len(documents)} private document(s): extracted {len(facts)} fact(s) "
        f"({alg_count} user-alleged, {est_count} document-established, {crt_count} court-found, "
        f"{disputed_count} disputed), {len(issues)} legal issue(s), {len(unique_events)} timeline "
        f"event(s), and {len(missing_information)} information gap(s)."
    )

    _ = datetime  # keep import clean if extended later
    return CaseUnderstandingResult(
        status=analysis_status,
        criminal_regime=criminal_regime,
        applicable_codes=applicable_codes,
        facts=facts,
        issues=issues,
        events=unique_events,
        evidence=evidence,
        claims=claims[:10],
        defences=defences[:10],
        relief_requested=relief_requested[:10],
        missing_information=missing_information,
        warnings=warnings,
        summary_text=summary_text,
    )
