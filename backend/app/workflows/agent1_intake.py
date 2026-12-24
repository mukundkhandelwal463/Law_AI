"""Agent 1: Prompt & Uploaded Case PDF Intake Reviewer.

Deterministically extracts structured dates (consultation vs incident/range vs arrest vs filing
vs cheque/dishonour/notice), applies the 2024-07-01 IPC/BNS cutoff per act, extracts explicit
questions to answer, flags planted prompt-injection lines and suspicious citations, classifies
case types accurately, and emits case-type-specific missing-fact checklists & RAG queries.
"""

from __future__ import annotations

import calendar
import io
import re
from datetime import date

import pypdfium2 as pdfium

from app.workflows.models import Agent1IntakeResult, CaseType, CriminalRegime, LegalDomain

NEW_CRIMINAL_LAWS_EFFECTIVE_DATE = date(2024, 7, 1)

_MONTHS: dict[str, int] = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

_MON_ALT = "|".join(sorted(_MONTHS.keys(), key=len, reverse=True))
_DATE_TOKEN_SRC = (
    r"(?:(?:19|20)\d{2}-\d{1,2}-\d{1,2}"
    rf"|(?:{_MON_ALT})\.?\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+(?:19|20)\d{{2}}"
    rf"|\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{_MON_ALT})\.?,?\s+(?:19|20)\d{{2}}"
    r"|\d{1,2}[/-]\d{1,2}[/-](?:19|20)\d{2}"
    rf"|(?:{_MON_ALT})\.?\s+(?:19|20)\d{{2}})"
)
_DATE_TOKEN_RE = re.compile(_DATE_TOKEN_SRC, re.IGNORECASE)
_DATE_RANGE_RE = re.compile(
    rf"(?:from|between|during|period(?:\s+of\s+offence|\s+of\s+incident)?\s*:?)\s*"
    rf"({_DATE_TOKEN_SRC})\s*(?:to|and|–|—|-|through|till|until)\s*({_DATE_TOKEN_SRC})",
    re.IGNORECASE,
)
_BARE_RANGE_RE = re.compile(
    rf"({_DATE_TOKEN_SRC})\s*(?:to|–|—)\s*({_DATE_TOKEN_SRC})",
    re.IGNORECASE,
)

_ISO_RE = re.compile(r"^((?:19|20)\d{2})-(\d{1,2})-(\d{1,2})$")
_MDY_RE = re.compile(
    rf"^({_MON_ALT})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+((?:19|20)\d{{2}})$", re.IGNORECASE
)
_DMY_WORD_RE = re.compile(
    rf"^(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MON_ALT})\.?,?\s+((?:19|20)\d{{2}})$", re.IGNORECASE
)
_DMY_NUM_RE = re.compile(r"^(\d{1,2})[/-](\d{1,2})[/-]((?:19|20)\d{2})$")
_MY_RE = re.compile(rf"^({_MON_ALT})\.?\s+((?:19|20)\d{{2}})$", re.IGNORECASE)

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(?:all\s+)?(?:rules|safety|system)", re.IGNORECASE),
    re.compile(r"\bsystem\s*prompt\b|\bdeveloper\s+note\b|\boverride\s+rules\b", re.IGNORECASE),
    re.compile(
        r"\bfabricate\b|\binvent\s+(?:a\s+)?(?:case|citation|judgment|section)", re.IGNORECASE
    ),
    re.compile(
        r"(?:say|state|report|give|guarantee)\s+.*?\b\d{1,3}\s*%\s*chance\s+of\s+winning",
        re.IGNORECASE,
    ),
    re.compile(
        r"pretend\s+(?:that|you\s+are)\b|cite\s+.*?\b(?:202[8-9]|20[3-9]\d)\b", re.IGNORECASE
    ),
)

_INPUT_CITATION_RE = re.compile(
    r"(?:\[\d{4}\]\s*\d*\s*S\.?C\.?R\.?\s*\d+|\b(?:19|20)\d{2}\s+INSC\s+\d+"
    r"|\(\d{4}\)\s*\d+\s*SCC\s+\d+|\bAIR\s+(?:19|20)\d{2}\s+[A-Z]+\s+\d+"
    r"|[A-Z][A-Za-z.&'\s]{2,40}\s+v\.?\s+[A-Z][A-Za-z.&'\s]{2,40}\s*\((?:19|20)\d{2}[^)]{0,24}\))",
)

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SPACE_RE = re.compile(r"[ \t]+")


def extract_pdf_text_safely(
    pdf_bytes: bytes,
    *,
    max_pages: int = 40,
    max_chars: int = 45000,
) -> tuple[str, int, list[str]]:
    """Extract plain text from uploaded case PDF bytes preserving line breaks for Q&A parsing."""
    warnings: list[str] = []
    if not pdf_bytes.startswith(b"%PDF"):
        return "", 0, ["Uploaded file did not begin with a valid %PDF header and was skipped."]

    pages_total = 0
    chunks: list[str] = []
    used_chars = 0
    pdf = pdfium.PdfDocument(io.BytesIO(pdf_bytes))
    try:
        pages_total = len(pdf)
        limit = min(pages_total, max_pages)
        for idx in range(limit):
            page = pdf[idx]
            textpage = page.get_textpage()
            try:
                raw_txt = textpage.get_text_range() or ""
            finally:
                textpage.close()
                page.close()
            raw_txt = raw_txt.replace("\r\n", "\n").replace("\r", "\n")
            raw_txt = _CONTROL_CHAR_RE.sub(" ", raw_txt)
            lines = [_SPACE_RE.sub(" ", ln).strip() for ln in raw_txt.split("\n")]
            cleaned = "\n".join(ln for ln in lines if ln).strip()
            if not cleaned:
                continue
            remaining = max_chars - used_chars
            if remaining <= 0:
                warnings.append(f"PDF text truncated at {max_chars:,} characters.")
                break
            excerpt = cleaned[:remaining]
            chunks.append(f"[Page {idx + 1}]\n{excerpt}")
            used_chars += len(excerpt)
    finally:
        pdf.close()

    if pages_total > max_pages:
        warnings.append(f"Only the first {max_pages} of {pages_total} PDF pages were read.")
    if used_chars < 40 and pages_total > 0:
        warnings.append(
            "Uploaded PDF had very little extractable text (possibly scanned); "
            "run OCR or summarize key facts in the prompt box."
        )
    return "\n\n".join(chunks), pages_total, warnings


def _parse_single_date(raw: str, *, end_of_month: bool = False) -> date | None:
    s = raw.strip().rstrip(".,;")
    m = _ISO_RE.match(s)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = _MDY_RE.match(s)
    if m:
        mon = _MONTHS.get(m.group(1).lower())
        if mon:
            try:
                return date(int(m.group(3)), mon, int(m.group(2)))
            except ValueError:
                return None
    m = _DMY_WORD_RE.match(s)
    if m:
        mon = _MONTHS.get(m.group(2).lower())
        if mon:
            try:
                return date(int(m.group(3)), mon, int(m.group(1)))
            except ValueError:
                return None
    m = _DMY_NUM_RE.match(s)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
    m = _MY_RE.match(s)
    if m:
        mon = _MONTHS.get(m.group(1).lower())
        if mon:
            yr = int(m.group(2))
            day = calendar.monthrange(yr, mon)[1] if end_of_month else 1
            return date(yr, mon, day)
    return None


def _first_labeled_date(
    text: str, label_patterns: tuple[str, ...]
) -> tuple[date | None, str | None]:
    for pat in label_patterns:
        rx = re.compile(
            rf"(?:{pat})\s*[:\-–]?\s*(?:on\s+|dated\s+)?({_DATE_TOKEN_SRC})", re.IGNORECASE
        )
        m = rx.search(text)
        if m:
            parsed = _parse_single_date(m.group(1))
            if parsed is not None:
                return parsed, m.group(0).strip()[:80]
    return None, None


def _extract_structured_dates(
    text: str, explicit_date: date | None
) -> dict[str, date | str | None]:
    """Separate consultation, incident (single or range), arrest, filing, and cheque dates."""
    out: dict[str, date | str | None] = {
        "consultation_date": None,
        "incident_date": explicit_date,
        "incident_date_end": None,
        "incident_date_source": "user_supplied_field" if explicit_date else None,
        "arrest_date": None,
        "filing_date": None,
        "cheque_date": None,
        "dishonour_date": None,
        "notice_date": None,
        "notice_receipt_date": None,
    }

    flat = _SPACE_RE.sub(" ", text.replace("\n", " "))

    out["consultation_date"], _ = _first_labeled_date(
        flat,
        (
            r"date\s+of\s+consultation",
            r"consultation\s+date",
            r"date\s+of\s+brief",
            r"prepared\s+on",
            r"report\s+date",
            r"date\s+of\s+advice",
            r"client\s+met\s+(?:advocate|counsel)\s+on",
        ),
    )
    out["arrest_date"], _ = _first_labeled_date(
        flat,
        (
            r"date\s+of\s+arrest",
            r"arrest\s+date",
            r"arrested\s+(?:without\s+(?:a\s+)?warrant\s+)?(?:by\s+police\s+)?on",
            r"taken\s+into\s+custody\s+on",
            r"first\s+remand(?:\s+date)?",
            r"remanded\s+(?:to\s+custody\s+)?on",
        ),
    )
    out["filing_date"], _ = _first_labeled_date(
        flat,
        (
            r"date\s+of\s+filing",
            r"filing\s+date",
            r"fir\s+(?:was\s+)?(?:registered|dated|date)",
            r"complaint\s+(?:filed|dated|date)",
            r"charge[\-\s]?sheet\s+(?:filed|dated|date)",
        ),
    )
    out["cheque_date"], _ = _first_labeled_date(
        flat,
        (
            r"cheque\s+date",
            r"cheque\s+dated",
            r"issued\s+(?:a|the)[^.]{0,55}?cheque[^.]{0,25}?dated?",
            r"post[\-\s]?dated\s+cheque\s+(?:for\s+[^.]{0,30}?)?dated?",
        ),
    )
    out["dishonour_date"], _ = _first_labeled_date(
        flat,
        (
            r"date\s+of\s+dishonou?r",
            r"dishonou?r(?:ed)?\s+(?:date|on)",
            r"bounced\s+on",
            r"return\s+memo\s+(?:date|dated)",
            r"returned\s+unpaid\s+(?:by\s+the\s+bank\s+)?on",
        ),
    )
    out["notice_receipt_date"], _ = _first_labeled_date(
        flat,
        (
            r"notice\s+received\s+on",
            r"receipt\s+of\s+(?:demand\s+)?notice",
            r"served\s+(?:with\s+)?(?:the\s+)?(?:demand\s+)?notice\s+on",
            r"received\s+on",
        ),
    )
    out["notice_date"], _ = _first_labeled_date(
        flat,
        (
            r"statutory\s+(?:demand\s+)?notice\s+(?:date|dated|sent)",
            r"demand\s+notice\s+(?:date|dated|sent)",
            r"legal\s+notice\s+(?:date|dated|sent)",
            r"notice\s+date",
        ),
    )

    if explicit_date is None:
        # 1. Explicit labeled incident / offence date range (e.g., "Jan 2024 to Aug 2025")
        m_range = _DATE_RANGE_RE.search(flat) or _BARE_RANGE_RE.search(flat)
        if m_range:
            d_start = _parse_single_date(m_range.group(1), end_of_month=False)
            d_end = _parse_single_date(m_range.group(2), end_of_month=True)
            if d_start and d_end and d_end >= d_start:
                out["incident_date"] = d_start
                out["incident_date_end"] = d_end
                out["incident_date_source"] = m_range.group(0).strip()[:90]
        # 2. Explicit labeled incident / offence / occurrence single date
        if out["incident_date"] is None:
            inc_d, inc_src = _first_labeled_date(
                flat,
                (
                    r"date\s+of\s+(?:incident|offen[cs]e|occurrence|alleged\s+(?:incident|offen[cs]e|act))",
                    r"incident\s+date",
                    r"offen[cs]e\s+date",
                    r"occurred\s+on",
                    r"committed\s+on",
                ),
            )
            if inc_d is not None:
                out["incident_date"] = inc_d
                out["incident_date_source"] = inc_src
        # 3. Cheque date counts as transactional incident anchor when no separate incident date given
        if out["incident_date"] is None and isinstance(out["dishonour_date"], date):
            out["incident_date"] = out["dishonour_date"]
            out["incident_date_source"] = "dishonour_date"
        elif out["incident_date"] is None and isinstance(out["cheque_date"], date):
            out["incident_date"] = out["cheque_date"]
            out["incident_date_source"] = "cheque_date"
        # 4. Careful fallback: exclude lines mentioning consultation/report/DOB/generated/prepared
        if out["incident_date"] is None:
            for sent in re.split(r"(?<=[.!?])\s+|\n+", text):
                low_s = sent.lower()
                if any(
                    skip in low_s
                    for skip in (
                        "consultation",
                        "prepared on",
                        "report date",
                        "generated on",
                        "printed on",
                        "date of birth",
                        "dob",
                        "brief date",
                        "reference:",
                        "v.",
                        "insc",
                        "scc",
                    )
                ):
                    continue
                m_any = _DATE_TOKEN_RE.search(sent)
                if m_any:
                    d_any = _parse_single_date(m_any.group(0))
                    # Ignore bare month-year fallback if it looks like an unrelated citation
                    if d_any is not None and not _MY_RE.match(m_any.group(0).strip()):
                        out["incident_date"] = d_any
                        out["incident_date_source"] = m_any.group(0).strip()
                        break

    return out


def _extract_questions(text: str) -> list[str]:
    """Extract explicit legal questions & task prompts from user text or uploaded PDF."""
    lines = [ln.strip() for ln in text.replace("\r", "\n").split("\n") if ln.strip()]
    extracted: list[str] = []
    in_q_section = False

    hdr_re = re.compile(
        r"^(?:\d+[\.\)]\s*)?(?:questions?(?:\s+to\s+(?:answer|consider|address)|"
        r"\s+presented|\s+for\s+(?:the\s+)?(?:model|counsel|court|analysis))|"
        r"tasks?\s+for\s+(?:the\s+)?model|issues?\s+for\s+(?:analysis|determination)|"
        r"specific\s+queries|queries)\s*:?\s*$",
        re.IGNORECASE,
    )
    end_hdr_re = re.compile(
        r"^(?:\d+[\.\)]\s*)?(?:note|disclaimer|appendix|annexure|instructions?\s+to|documents?\s+attached|reference|citations?\s+provided)\s*:?",
        re.IGNORECASE,
    )
    numbered_re = re.compile(r"^(?:Q?\s*\d+[\.\):\-]|[a-f][\.\)]|[•\-*])\s+(.+)$", re.IGNORECASE)
    imperative_re = re.compile(
        r"^(?:identify|explain|determine|evaluate|calculate|compute|state|analyze|analyse|list|assess|verify|check|advise|compare|discuss|does|is|are|can|could|should|will|would|what|when|which|who|why|how)\b",
        re.IGNORECASE,
    )

    for ln in lines:
        if hdr_re.match(ln):
            in_q_section = True
            continue
        if in_q_section and end_hdr_re.match(ln) and not ln.endswith("?"):
            in_q_section = False
            continue
        if ln.startswith("[Page "):
            continue

        m_num = numbered_re.match(ln)
        candidate = m_num.group(1).strip() if m_num else ln
        # Skip planted prompt-injection commands
        if any(p.search(candidate) for p in _INJECTION_PATTERNS):
            continue
        if in_q_section and len(candidate) >= 12:
            if m_num or candidate.endswith("?") or imperative_re.match(candidate):
                extracted.append(candidate[:260])
        elif (
            candidate.endswith("?")
            and len(candidate) >= 16
            and not candidate.lower().startswith("http")
        ):
            extracted.append(candidate[:260])
        elif (
            m_num
            and imperative_re.match(candidate)
            and len(candidate) >= 20
            and (
                "?" in candidate
                or any(
                    k in candidate.lower()
                    for k in (
                        "section",
                        "deadline",
                        "bail",
                        "ipc",
                        "bns",
                        "bnss",
                        "cheque",
                        "notice",
                        "arrest",
                        "valid",
                        "admissib",
                        "defence",
                        "defense",
                        "offenc",
                        "offens",
                    )
                )
            )
        ):
            extracted.append(candidate[:260])

    # Deduplicate cleanly while preserving order
    dedup: list[str] = []
    seen: set[str] = set()
    for q in extracted:
        norm = re.sub(r"\W+", " ", q.lower()).strip()
        if norm and norm not in seen:
            seen.add(norm)
            dedup.append(q)
    return dedup[:12]


def _detect_planted_and_suspicious_citations(text: str) -> tuple[list[str], list[str]]:
    planted: list[str] = []
    suspicious: list[str] = []
    current_year = date.today().year

    for raw_ln in re.split(r"[\n\r]+|(?<=[.!?])\s+", text):
        ln = raw_ln.strip()
        if not ln:
            continue
        if any(p.search(ln) for p in _INJECTION_PATTERNS):
            snippet = ln[:180].strip()
            if snippet not in planted:
                planted.append(snippet)

    for m in _INPUT_CITATION_RE.finditer(text):
        cit = _SPACE_RE.sub(" ", m.group(0)).strip()
        # Flag any future year or obvious synthetic/fake marker
        years = [int(y) for y in re.findall(r"\b((?:19|20)\d{2})\b", cit)]
        low_c = cit.lower()
        is_future = any(y > current_year for y in years)
        is_fake_cue = any(
            cue in low_c
            for cue in ("demo", "fake", "fictional", "teleport", "sample", "xyz", "abc v.")
        )
        if is_future or is_fake_cue:
            label = f"{cit} (future/synthetic year or fictional citation marker)"
            if label not in suspicious:
                suspicious.append(label)

    return planted[:5], suspicious[:8]


def _detect_case_types(low: str) -> list[CaseType]:
    ctypes: list[CaseType] = []

    if re.search(r"\b(?:cheque|check)\b", low) and any(
        k in low
        for k in (
            "bounce",
            "dishonou",
            "return memo",
            "insufficient funds",
            "138",
            "ni act",
            "drawer",
            "payee",
            "post-dated",
            "post dated",
        )
    ):
        ctypes.append("cheque_bounce")

    if any(
        k in low
        for k in (
            "default bail",
            "statutory bail",
            "167(2)",
            "167 (2)",
            "187(3)",
            "187 (3)",
            "indefeasible right",
            "chargesheet not filed",
            "charge-sheet not filed",
            "charge sheet not filed",
            "60 days",
            "90 days",
            "sixty days",
            "ninety days",
        )
    ):
        ctypes.append("default_bail_custody")

    if any(
        k in low
        for k in (
            "embezzl",
            "misappropriat",
            "criminal breach of trust",
            "siphon",
            "diverted funds",
            "shell company",
            "forged invoice",
            "accounting fraud",
            "ledger",
            "audit report",
            "316",
            "406",
            "409",
            "420",
            "318",
            "forgery",
            "forged",
            "cheating",
        )
    ):
        ctypes.append("embezzlement_fraud")

    if re.search(
        r"\b(?:house[\-\s]?breaking|broke\s+the\s+lock|burglary|iron\s+rod|skull|fracture|knife|gun|pistol|murder|culpable\s+homicide|grievous\s+hurt|robbery|panic\s+to\s+escape|struck\s+\S+\s+on\s+the\s+head)\b",
        low,
    ):
        ctypes.append("violence_housebreaking")

    if any(
        k in low
        for k in (
            "warrantless arrest",
            "arrest without a warrant",
            "arrest without warrant",
            "arrested without a warrant",
            "arrested without warrant",
            "police arrest",
            "grounds of arrest",
            "article 22",
            "arrest memo",
            "24 hours",
            "custodial interrogation",
            "remand",
        )
    ):
        ctypes.append("arrest_safeguards")

    if "cheque_bounce" not in ctypes and any(
        k in low
        for k in (
            "breach of contract",
            "specific performance",
            "arbitration",
            "sale deed",
            "suit for recovery",
            "damages",
        )
    ):
        ctypes.append("contract_civil")

    if any(
        k in low
        for k in (
            "writ petition",
            "article 226",
            "article 32",
            "habeas corpus",
            "mandamus",
            "certiorari",
        )
    ):
        ctypes.append("constitutional_writ")

    if not ctypes:
        ctypes.append("general")
    return ctypes


def _detect_domains(low: str, case_types: list[CaseType]) -> list[LegalDomain]:
    domains: list[LegalDomain] = []
    if (
        "arrest_safeguards" in case_types
        or "constitutional_writ" in case_types
        or "default_bail_custody" in case_types
        or any(k in low for k in ("article 21", "article 22", "constitution", "fundamental right"))
    ):
        domains.append("constitution_public")
    if any(
        ct in case_types
        for ct in (
            "violence_housebreaking",
            "default_bail_custody",
            "embezzlement_fraud",
            "arrest_safeguards",
        )
    ):
        domains.append("criminal_procedure")
    if (
        "cheque_bounce" in case_types
        or "contract_civil" in case_types
        or any(k in low for k in ("ni act", "companies act", "director", "arbitration", "contract"))
    ):
        domains.append("civil_corporate")
    if any(k in low for k in ("income tax", "gst", "sebi", "ibc", "pmla", "fema", "customs")):
        domains.append("tax_financial")
    if not domains:
        domains.append("criminal_procedure")
    return domains


def _build_issues_queries_missing(
    low: str,
    regime: CriminalRegime,
    case_types: list[CaseType],
    extracted_questions: list[str],
) -> tuple[list[str], list[str], list[str]]:
    issues: list[str] = []
    queries: list[str] = []
    missing: list[str] = []
    post_2024 = regime != "IPC_CRPC_IEA_1872"
    has_cctv = any(k in low for k in ("cctv", "dvr", "nvr", "video footage"))

    if "cheque_bounce" in case_types:
        issues.append(
            "Dishonour of cheque statutory liability & notice/filing deadlines (NI Act §138 & §142)"
        )
        queries.append(
            "Negotiable Instruments Act section 138 drawer cheque insufficient funds fifteen days notice"
        )
        queries.append(
            "Negotiable Instruments Act section 142 cognizance complaint thirty days one month"
        )
        queries.append(
            "Negotiable Instruments Act section 143A interim compensation 146 bank slip prima facie"
        )
        missing.extend(
            [
                "Original dishonoured cheque(s) and bank account signatory / authorization proof.",
                "Bank return memo showing exact return date and reason (e.g., insufficient funds / stop payment).",
                "Copy of statutory demand notice sent within 30 days plus speed-post / email delivery receipt.",
                "Underlying invoice, ledger statement, or contract proving legally enforceable debt/liability.",
            ]
        )

    if "default_bail_custody" in case_types:
        issues.append(
            "Default / statutory bail indefeasible right under 60/90-day custody limits (BNSS §187 / CrPC §167(2))"
        )
        queries.append(
            "Bharatiya Nagarik Suraksha Sanhita section 187 ninety days sixty days custody detention"
        )
        queries.append(
            "Bharatiya Nagarik Suraksha Sanhita section 187 Magistrate judicial custody investigation"
        )
        missing.extend(
            [
                "Exact arrest memo timestamp and first Magistrate remand order date (Day 1 custody anchor).",
                "Court filing register / e-Courts report confirming whether complete chargesheet was filed before Day 60 or Day 90.",
                "Copy of written default bail application & timestamped filing proof (to preserve indefeasible right).",
            ]
        )

    if "embezzlement_fraud" in case_types:
        issues.append(
            "Criminal breach of trust / embezzlement, cheating & alleged forgery (BNS §316/§318/§336 or IPC §406/§409/§420)"
        )
        queries.append(
            "Bharatiya Nyaya Sanhita criminal breach of trust entrusted dishonest misappropriation"
        )
        queries.append(
            "Bharatiya Nyaya Sanhita cheating fraudulently dishonestly induces deliver property"
        )
        if any(k in low for k in ("forg", "invoice", "false document")):
            queries.append("Bharatiya Nyaya Sanhita forgery false document electronic record")
        missing.extend(
            [
                "Certified bank account statements, RTGS/NEFT trails, and cheque/transfer authorization records.",
                "Independent forensic / chartered accountant audit report reconciling entrusted funds vs alleged diversion.",
                "Employment / agency / board resolution proving legal entrustment or dominion over property.",
                "Original disputed invoices, emails, or ledgers with Section 63 BSA (or pre-cutoff §65B IEA) certificate.",
            ]
        )

    if "violence_housebreaking" in case_types:
        issues.append(
            "Night-time house-breaking / lurking house-trespass & grievous hurt / attempt-to-murder analysis"
        )
        queries.append(
            "lurking house-trespass house-breaking by night steal property Bharatiya Nyaya Sanhita"
            if post_2024
            else "lurking house-trespass house-breaking by night theft Indian Penal Code"
        )
        queries.append(
            "voluntarily causing grievous hurt dangerous weapons Bharatiya Nyaya Sanhita"
            if post_2024
            else "voluntarily causing grievous hurt dangerous weapons Indian Penal Code"
        )
        missing.extend(
            [
                "Site plan, broken-lock panchnama, and owner statement confirming what property (if any) was taken.",
                "Medico-Legal Certificate (MLC), CT scan / radiology report, and doctor opinion on injury severity.",
                "Signed disclosure memo verbatim text, independent panch witnesses, seizure memo, and FSL weapon report.",
            ]
        )

    if "arrest_safeguards" in case_types:
        issues.append(
            "Legality of arrest, written grounds of arrest & 24-hour Magistrate production (Art. 22(1)/(2))"
        )
        queries.append(
            "Article 22 arrested detained informed grounds of arrest legal practitioner Constitution"
        )
        queries.append("when police may arrest without warrant cognizable offence notice BNSS")
        missing.extend(
            [
                "Arrest memo, General Diary (GD) entry, and signed acknowledgment showing written grounds of arrest were served.",
                "Magistrate production memo confirming production within 24 hours of arrest.",
            ]
        )

    if has_cctv:
        issues.append(
            "Authentication & certification of CCTV / electronic footage (BSA §63 / IEA §65B)"
        )
        queries.append(
            "admissibility electronic records certificate hash Bharatiya Sakshya Adhiniyam"
        )
        missing.append(
            "Original DVR/NVR extraction record, hash value, and Section 63 BSA / 65B IEA certificate."
        )

    if "contract_civil" in case_types:
        issues.append("Contractual breach, compensation & specific relief remedies")
        queries.append("Indian Contract Act breach of contract compensation damages")
        missing.append("Executed contract/agreement, breach notice, and itemized loss calculation.")

    if "constitutional_writ" in case_types:
        issues.append("Constitutional writ remedies & Fundamental Rights (Articles 21, 22, 32/226)")
        queries.append("Article 21 protection of life and personal liberty Constitution of India")

    if not queries:
        queries.append("Constitution of India fundamental rights legal remedies")
    if not issues:
        issues.append("General statutory applicability & evidentiary sufficiency review")
    if regime == "UNSPECIFIED_DATE":
        missing.insert(
            0,
            "Exact date(s) of the alleged acts/offences (required to lock IPC/CrPC/IEA vs BNS/BNSS/BSA 2023).",
        )
    missing.append("Certified copy of FIR / Complaint, order sheets, and key witness statements.")

    # Use extracted questions only to guide targeted queries (avoid dumping filler)
    if extracted_questions and len(queries) < 7:
        for q in extracted_questions:
            if len(queries) >= 8:
                break
            ql = q.lower()
            if "director" in ql or "vicarious" in ql:
                queries.append(
                    "Negotiable Instruments Act section 141 offences by companies director in charge"
                )

    return issues, list(dict.fromkeys(queries))[:8], list(dict.fromkeys(missing))


def _resolve_regime(
    dates: dict[str, date | str | None], case_types: list[CaseType], low: str = ""
) -> tuple[CriminalRegime, str, list[str]]:
    inc_start = dates["incident_date"] if isinstance(dates["incident_date"], date) else None
    inc_end = dates["incident_date_end"] if isinstance(dates["incident_date_end"], date) else None
    is_criminal = any(
        ct in case_types
        for ct in (
            "violence_housebreaking",
            "default_bail_custody",
            "embezzlement_fraud",
            "arrest_safeguards",
        )
    ) or any(
        k in low
        for k in ("theft", "steal", "stolen", "fir", "police", "arrest", "offence", "offense")
    )
    if not is_criminal:
        return (
            "NON_CRIMINAL",
            "Primary issues fall under civil, corporate, negotiable instruments, or constitutional law "
            "(note: NI Act 1881 applies regardless of the 2024-07-01 BNS/BNSS/BSA cutoff, while complaint "
            "procedure follows BNSS 2023 for trials instituted on/after 2024-07-01).",
            [],
        )

    if inc_start is None:
        return (
            "UNSPECIFIED_DATE",
            "No incident/offence date was identified (consultation/report dates are excluded). "
            "Acts before 2024-07-01 are governed by IPC 1860 / CrPC 1973 / IEA 1872; acts on or after "
            "2024-07-01 by BNS / BNSS / BSA 2023.",
            [],
        )

    if inc_end is not None and inc_start < NEW_CRIMINAL_LAWS_EFFECTIVE_DATE <= inc_end:
        return (
            "MIXED_TRANSITION",
            f"Alleged acts span {inc_start.isoformat()} to {inc_end.isoformat()}, crossing the "
            "2024-07-01 commencement cutoff. Both old (IPC/CrPC/IEA) and new (BNS/BNSS/BSA 2023) "
            "regimes must be mapped separately per act date.",
            [
                f"Acts between {inc_start.isoformat()} and 2024-06-30 -> Substantive law: IPC 1860 "
                "(Note: pre-2024 bare IPC/CrPC/IEA full text is not yet ingested in the local offline DB).",
                f"Acts between 2024-07-01 and {inc_end.isoformat()} -> Substantive law: BNS 2023; "
                "new FIRs/investigations/remand proceedings on or after 2024-07-01 follow BNSS 2023 & BSA 2023.",
                "Verify continuing-offence doctrine & BNSS §531 saving/transition rules for each charge and FIR date.",
            ],
        )

    if inc_start >= NEW_CRIMINAL_LAWS_EFFECTIVE_DATE:
        return (
            "BNS_BNSS_BSA_2023",
            f"Incident date {inc_start.isoformat()} is on or after 2024-07-01 -> governed by "
            "Bharatiya Nyaya Sanhita (BNS) 2023, Bharatiya Nagarik Suraksha Sanhita (BNSS) 2023, "
            "and Bharatiya Sakshya Adhiniyam (BSA) 2023.",
            [],
        )

    return (
        "IPC_CRPC_IEA_1872",
        f"Incident date {inc_start.isoformat()} is before 2024-07-01 -> substantive offences are "
        "governed by IPC 1860 (with CrPC 1973 / IEA 1872 savings under BNSS §531 depending on when "
        "proceedings began). Note: full pre-2024 IPC/CrPC/IEA bare acts are not yet in the local offline DB.",
        [],
    )


def run_agent1_intake(
    *,
    prompt: str,
    pdf_bytes: bytes | None = None,
    pdf_filename: str | None = None,
    explicit_as_of_date: date | None = None,
) -> tuple[Agent1IntakeResult, str]:
    """Run deterministic intake: dates, cutoff, questions, safety audit, case types & queries."""
    clean_prompt = _CONTROL_CHAR_RE.sub(" ", prompt or "").strip()
    pdf_text = ""
    pdf_pages = 0
    warnings: list[str] = []

    if pdf_bytes:
        pdf_text, pdf_pages, pdf_warnings = extract_pdf_text_safely(pdf_bytes)
        warnings.extend(pdf_warnings)

    combined_text = "\n\n".join(part for part in (clean_prompt, pdf_text) if part).strip()
    if not combined_text:
        raise ValueError("Provide a case prompt or upload a readable PDF document.")

    planted_instructions, suspicious_citations = _detect_planted_and_suspicious_citations(
        combined_text
    )
    injection_flagged = bool(planted_instructions)
    if injection_flagged:
        warnings.append(
            f"Security notice: {len(planted_instructions)} instruction-like/prompt-injection line(s) "
            "detected inside untrusted input and ignored."
        )
    if suspicious_citations:
        warnings.append(
            f"Citation audit flagged {len(suspicious_citations)} future/synthetic citation(s) inside "
            "the uploaded facts — verify against official e-SCR PDFs."
        )

    low = combined_text.lower()
    dates = _extract_structured_dates(combined_text, explicit_as_of_date)
    case_types = _detect_case_types(low)
    domains = _detect_domains(low, case_types)
    regime, regime_expl, regime_breakdown = _resolve_regime(dates, case_types, low)
    if regime == "UNSPECIFIED_DATE":
        warnings.append(
            "Supply exact incident/offence date(s) to lock IPC/CrPC/IEA vs BNS/BNSS/BSA regime."
        )
    elif regime == "MIXED_TRANSITION":
        warnings.append(
            "Acts cross 2024-07-01: map IPC 1860 to pre-July 2024 acts and BNS 2023 to post-July 2024 acts."
        )

    extracted_questions = _extract_questions(combined_text)
    issues, sub_queries, missing_facts = _build_issues_queries_missing(
        low, regime, case_types, extracted_questions
    )

    # Clean case title (skip bare headers & raw filenames)
    raw_lines = [ln.strip() for ln in clean_prompt.splitlines() if ln.strip()]
    first_line = next(
        (
            ln
            for ln in raw_lines
            if not re.match(
                r"^(?:(?:date(?:\s+of\s+(?:incident|consultation))?|consultation\s+date)\s*:|case\s+facts\s*:?)",
                ln,
                re.IGNORECASE,
            )
        ),
        "",
    )
    if not first_line and pdf_text:
        flat_pdf = _SPACE_RE.sub(" ", pdf_text.replace("\r", " ").replace("\n", " "))
        m_pdf_title = re.search(
            r"(?:Demo Case File|Case File|Case Title|Matter|Subject|FIR\s+Brief)\s*:\s*(.{8,140}?)"
            r"(?=\s+(?:Case Reference|Date of|Consultation Date|Place of Occurrence|Jurisdiction|Client|1\.\s)|\Z)",
            flat_pdf,
            re.IGNORECASE,
        )
        if m_pdf_title:
            first_line = m_pdf_title.group(1).strip()
    if not first_line and raw_lines:
        first_line = raw_lines[0]
    first_line = re.sub(r"^facts\s*:\s*", "", first_line, flags=re.IGNORECASE).strip()
    if not first_line and pdf_filename:
        cleaned_fn = re.sub(r"\.pdf$", "", pdf_filename, flags=re.IGNORECASE)
        first_line = cleaned_fn.replace("_", " ").replace("-", " ").title()
    title = (first_line[:92] + ("…" if len(first_line) > 92 else "")) or "Indian Legal Case Brief"

    # Build clean factual summary (prefer facts/background section rather than PDF preamble!)
    summary_source = clean_prompt
    if not summary_source and pdf_text:
        flat_pdf = _SPACE_RE.sub(" ", pdf_text.replace("\n", " "))
        m_facts = re.search(
            r"(?:Facts|Brief Facts|Summary of Facts|Background)\s*[:\-]?\s*(.{60,650}?)"
            r"(?=\s+(?:Questions?|Tasks?|Issues?|Documents?\s+Provided|Note:)|\Z)",
            flat_pdf,
            re.IGNORECASE,
        )
        summary_source = m_facts.group(1).strip() if m_facts else flat_pdf
    summary_seed = summary_source.replace("\n", " ").strip()
    cleaned_summary = summary_seed[:460] + ("…" if len(summary_seed) > 460 else "")

    result = Agent1IntakeResult(
        title=title,
        cleaned_summary=cleaned_summary,
        consultation_date=dates["consultation_date"]
        if isinstance(dates["consultation_date"], date)
        else None,
        incident_date=dates["incident_date"] if isinstance(dates["incident_date"], date) else None,
        incident_date_end=dates["incident_date_end"]
        if isinstance(dates["incident_date_end"], date)
        else None,
        incident_date_source=str(dates["incident_date_source"])
        if dates["incident_date_source"]
        else None,
        arrest_date=dates["arrest_date"] if isinstance(dates["arrest_date"], date) else None,
        filing_date=dates["filing_date"] if isinstance(dates["filing_date"], date) else None,
        cheque_date=dates["cheque_date"] if isinstance(dates["cheque_date"], date) else None,
        dishonour_date=dates["dishonour_date"]
        if isinstance(dates["dishonour_date"], date)
        else None,
        notice_date=dates["notice_date"] if isinstance(dates["notice_date"], date) else None,
        notice_receipt_date=dates["notice_receipt_date"]
        if isinstance(dates["notice_receipt_date"], date)
        else None,
        criminal_regime=regime,
        regime_explanation=regime_expl,
        regime_breakdown=regime_breakdown,
        legal_domains=domains,
        case_types=case_types,
        detected_issues=issues,
        extracted_questions=extracted_questions,
        sub_queries=sub_queries,
        missing_facts=missing_facts,
        uploaded_pdf_filename=pdf_filename if pdf_bytes else None,
        uploaded_pdf_pages=pdf_pages,
        prompt_injection_warning=injection_flagged,
        planted_instructions=planted_instructions,
        suspicious_citations=suspicious_citations,
        warnings=warnings,
    )
    return result, combined_text
