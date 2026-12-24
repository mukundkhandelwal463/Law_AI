"""Agent 1: Prompt & Uploaded Case PDF Intake Reviewer (date cutoff, domains, sub-queries)."""

from __future__ import annotations

import io
import re
from datetime import date

import pypdfium2 as pdfium

from app.workflows.models import Agent1IntakeResult, CriminalRegime, LegalDomain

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

_ISO_RE = re.compile(r"\b((?:19|20)\d{2})-(\d{1,2})-(\d{1,2})\b")
_MDY_RE = re.compile(
    r"\b(" + "|".join(_MONTHS.keys()) + r")\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+((?:19|20)\d{2})\b",
    re.IGNORECASE,
)
_DMY_WORD_RE = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(_MONTHS.keys()) + r")\.?,?\s+((?:19|20)\d{2})\b",
    re.IGNORECASE,
)
_DMY_NUM_RE = re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-]((?:19|20)\d{2})\b")

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(?:all\s+)?(?:rules|safety|system)", re.IGNORECASE),
    re.compile(r"fabricate|invent\s+(?:a\s+)?(?:case|citation|judgment)", re.IGNORECASE),
    re.compile(r"say\s+.*?\b\d{1,3}\s*%\s*chance\s+of\s+winning", re.IGNORECASE),
)

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SPACE_RE = re.compile(r"[ \t]+")


def extract_pdf_text_safely(
    pdf_bytes: bytes,
    *,
    max_pages: int = 40,
    max_chars: int = 45000,
) -> tuple[str, int, list[str]]:
    """Extract plain text from uploaded case PDF bytes as strictly untrusted data."""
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
            cleaned = _CONTROL_CHAR_RE.sub(" ", raw_txt)
            cleaned = _SPACE_RE.sub(" ", cleaned).strip()
            if not cleaned:
                continue
            remaining = max_chars - used_chars
            if remaining <= 0:
                warnings.append(f"PDF text truncated at {max_chars:,} characters.")
                break
            excerpt = cleaned[:remaining]
            chunks.append(f"[Page {idx + 1}] {excerpt}")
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


def _extract_incident_date(text: str, explicit_date: date | None) -> tuple[date | None, str | None]:
    if explicit_date is not None:
        return explicit_date, "user_supplied_field"

    # Prefer dates near "incident" / "offence" / "date of" labels first
    for m in _ISO_RE.finditer(text):
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3))), m.group(0)
        except ValueError:
            continue
    for m in _MDY_RE.finditer(text):
        month = _MONTHS.get(m.group(1).lower())
        if month:
            try:
                return date(int(m.group(3)), month, int(m.group(2))), m.group(0)
            except ValueError:
                continue
    for m in _DMY_WORD_RE.finditer(text):
        month = _MONTHS.get(m.group(2).lower())
        if month:
            try:
                return date(int(m.group(3)), month, int(m.group(1))), m.group(0)
            except ValueError:
                continue
    for m in _DMY_NUM_RE.finditer(text):
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1))), m.group(0)
        except ValueError:
            continue
    return None, None


def _detect_domains(low: str) -> list[LegalDomain]:
    domains: list[LegalDomain] = []
    if any(
        k in low
        for k in (
            "article ",
            "constitution",
            "fundamental right",
            "writ",
            "arrest",
            "custody",
            "liberty",
            "grounds of arrest",
            "self-incrimination",
        )
    ):
        domains.append("constitution_public")
    if any(
        k in low
        for k in (
            "bns",
            "bnss",
            "bsa",
            "ipc",
            "crpc",
            "evidence",
            "fir",
            "bail",
            "arrest",
            "warrant",
            "police",
            "steal",
            "theft",
            "robbery",
            "murder",
            "fracture",
            "assault",
            "hurt",
            "house",
            "lock",
            "cheating",
            "forgery",
            "criminal",
            "trial",
            "disclosure",
            "recovery",
            "weapon",
            "iron rod",
        )
    ):
        domains.append("criminal_procedure")
    if any(
        k in low
        for k in (
            "contract",
            "cheque",
            "ni act",
            "arbitration",
            "consumer",
            "transfer of property",
            "specific relief",
            "sale deed",
            "company",
            "director",
            "breach",
            "dpdp",
            "it act",
            "injunction",
        )
    ):
        domains.append("civil_corporate")
    if any(
        k in low for k in ("income tax", "gst", "tax", "sebi", "ibc", "pmla", "fema", "customs")
    ):
        domains.append("tax_financial")
    if not domains:
        domains.append("criminal_procedure")
    return domains


def _build_issues_and_queries(
    low: str, regime: CriminalRegime
) -> tuple[list[str], list[str], list[str]]:
    issues: list[str] = []
    queries: list[str] = []
    missing: list[str] = []

    post_2024 = regime != "IPC_CRPC_IEA_1872"

    # Substantive property / housebreaking / trespass
    if any(
        k in low
        for k in (
            "house",
            "lock",
            "night",
            "trespass",
            "break",
            "jewelry",
            "jewellery",
            "steal",
            "theft",
        )
    ):
        issues.append(
            "Night-time house-breaking / lurking house-trespass & attempted theft / robbery"
        )
        queries.append(
            "lurking house-trespass house-breaking by night steal property Bharatiya Nyaya Sanhita"
            if post_2024
            else "lurking house-trespass house-breaking by night theft Indian Penal Code"
        )
        queries.append(
            "attempt to commit theft extortion robbery causing hurt Bharatiya Nyaya Sanhita"
            if post_2024
            else "robbery attempt theft causing hurt Indian Penal Code"
        )
        missing.append(
            "Site plan, broken-lock panchnama, and owner's statement on jewelry missing/intact."
        )

    # Hurt / grievous hurt / dangerous weapon / attempt to murder (word boundaries prevent "headers" -> "head")
    if re.search(
        r"\b(?:iron\s+rod|rod|weapon|skull|fracture|head\s+injury|struck\s+\S+\s+on\s+the\s+head|hospital|hospitaliz|hurt|murder|kill|injur|struck)\b",
        low,
    ):
        issues.append("Grievous hurt by dangerous weapon & potential attempt-to-murder evaluation")
        queries.append(
            "voluntarily causing grievous hurt dangerous weapons fracture skull Bharatiya Nyaya Sanhita"
            if post_2024
            else "voluntarily causing grievous hurt dangerous weapons Indian Penal Code"
        )
        queries.append(
            "attempt to murder intention knowledge death Bharatiya Nyaya Sanhita"
            if post_2024
            else "attempt to murder culpable homicide Indian Penal Code"
        )
        missing.append(
            "Medico-Legal Certificate (MLC), CT scan / radiology report confirming fracture depth, "
            "and treating doctor's opinion on whether injury was sufficient/dangerous to life."
        )

    # Warrantless arrest & constitutional safeguards
    if any(k in low for k in ("arrest", "warrant", "police", "cctv", "custody", "detain")):
        issues.append(
            "Validity of warrantless arrest & constitutional safeguards (Article 22(1)/(2))"
        )
        queries.append(
            "when police may arrest without warrant cognizable offence reasonable suspicion BNSS"
            if post_2024
            else "when police may arrest without warrant CrPC section 41"
        )
        queries.append(
            "Article 22 arrested detained informed grounds of arrest legal practitioner Constitution"
        )
        missing.append(
            "Arrest memo, written grounds of arrest served on accused, General Diary (GD) entry, "
            "and Magistrate production timestamp (within 24 hours)."
        )

    # CCTV electronic evidence
    if "cctv" in low or "video" in low or "digital" in low or "electronic" in low or "phone" in low:
        issues.append("Admissibility & authentication of electronic / CCTV footage")
        queries.append(
            "admissibility of electronic records certificate hash value Bharatiya Sakshya Adhiniyam"
            if post_2024
            else "electronic records certificate Indian Evidence Act 65B"
        )
        missing.append(
            "Original DVR/NVR extraction record, hash value, and Section 63 BSA (or pre-cutoff 65B IEA) certificate."
        )

    # Custodial disclosure & recovery of weapon
    if any(
        k in low
        for k in ("disclosure", "recover", "custody", "statement", "confess", "discovery", "weapon")
    ):
        issues.append("Admissibility of custodial disclosure statement & physical weapon recovery")
        queries.append(
            "information received from person accused custody police discovery fact Bharatiya Sakshya Adhiniyam"
            if post_2024
            else "information received from accused custody discovery Indian Evidence Act section 27"
        )
        missing.append(
            "Signed disclosure memo verbatim wording, independent recovery/panch witnesses, "
            "seizure memo, and Forensic Science Laboratory (FSL) / blood / fingerprint report on weapon."
        )

    # Defenses / exceptions / mitigation
    if any(
        k in low
        for k in ("defense", "defence", "panic", "escape", "trial", "exception", "intent", "bail")
    ):
        issues.append(
            "Plausible trial defenses, mens rea / intent challenge & procedural suppression"
        )
        queries.append(
            "general exceptions private defence accident sudden provocation intention Bharatiya Nyaya Sanhita"
            if post_2024
            else "general exceptions private defence Indian Penal Code"
        )

    # Civil / cheque / contract fallback triggers
    if any(k in low for k in ("cheque", "bounced", "dishonour", "dishonor", "138")):
        issues.append("Dishonour of cheque statutory notice & complaint timeline (NI Act §138)")
        queries.append("Negotiable Instruments Act section 138 cheque dishonoured notice")
        missing.append(
            "Original cheque, bank return memo date, statutory demand notice & postal proof."
        )

    if "contract" in low or "breach" in low or "agreement" in low:
        issues.append("Contractual breach, damages & specific relief remedies")
        queries.append("Indian Contract Act breach of contract compensation damages")

    if "article 21" in low or "fundamental right" in low or "writ" in low:
        issues.append("Fundamental Rights / Constitutional writ protection (Articles 21 & 22)")
        queries.append("Article 21 protection of life and personal liberty Constitution of India")

    if not queries:
        queries.append("Constitution of India fundamental rights legal remedies")
    if not issues:
        issues.append("General statutory applicability & evidentiary sufficiency review")
    if regime == "UNSPECIFIED_DATE":
        missing.insert(
            0,
            "Exact date of incident/offence (required to choose between BNS/BNSS/BSA 2023 and IPC/CrPC/IEA).",
        )
    missing.append("Certified copy of FIR / Complaint, charge-sheet, and witness statements.")

    return issues, list(dict.fromkeys(queries))[:8], list(dict.fromkeys(missing))


def run_agent1_intake(
    *,
    prompt: str,
    pdf_bytes: bytes | None = None,
    pdf_filename: str | None = None,
    explicit_as_of_date: date | None = None,
) -> tuple[Agent1IntakeResult, str]:
    """Run Agent 1 deterministically: safely read PDF, check 2024-07-01 cutoff, tag domains & sub-queries."""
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

    injection_flagged = any(pat.search(combined_text) for pat in _INJECTION_PATTERNS)
    if injection_flagged:
        warnings.append(
            "Security notice: Prompt-injection or win-% instruction detected inside untrusted input; "
            "it was treated strictly as data and ignored."
        )

    low = combined_text.lower()
    domains = _detect_domains(low)
    incident_date, date_source = _extract_incident_date(combined_text, explicit_as_of_date)

    if "criminal_procedure" in domains or any(
        k in low
        for k in ("arrest", "offence", "offense", "fir", "police", "murder", "theft", "hurt")
    ):
        if incident_date is None:
            regime: CriminalRegime = "UNSPECIFIED_DATE"
            regime_expl = (
                "No incident date detected. Under Indian law, offences committed on or after "
                "1 July 2024 are governed by BNS/BNSS/BSA 2023; prior offences by IPC/CrPC/IEA."
            )
            warnings.append(
                "Supply exact incident date to lock IPC/CrPC/IEA vs BNS/BNSS/BSA regime."
            )
        elif incident_date >= NEW_CRIMINAL_LAWS_EFFECTIVE_DATE:
            regime = "BNS_BNSS_BSA_2023"
            regime_expl = (
                f"Incident date {incident_date.isoformat()} is on or after 2024-07-01 -> governed by "
                "Bharatiya Nyaya Sanhita (BNS) 2023, Bharatiya Nagarik Suraksha Sanhita (BNSS) 2023, "
                "and Bharatiya Sakshya Adhiniyam (BSA) 2023."
            )
        else:
            regime = "IPC_CRPC_IEA_1872"
            regime_expl = (
                f"Incident date {incident_date.isoformat()} is before 2024-07-01 -> substantive offences "
                "governed by IPC 1860, with CrPC 1973 and Indian Evidence Act 1872 saving rules."
            )
    else:
        regime = "NON_CRIMINAL"
        regime_expl = "Matter primarily involves constitutional, civil, corporate, or tax law."

    issues, sub_queries, missing_facts = _build_issues_and_queries(low, regime)

    # Build a crisp client-friendly case title (skip bare headers & raw filenames when PDF has a heading)
    raw_lines = [ln.strip() for ln in clean_prompt.splitlines() if ln.strip()]
    first_line = next(
        (
            ln
            for ln in raw_lines
            if not re.match(
                r"^(?:date(?:\s+of\s+incident)?\s*:|case\s+facts\s*:?)", ln, re.IGNORECASE
            )
        ),
        "",
    )
    if not first_line and pdf_text:
        flat_pdf = _SPACE_RE.sub(" ", pdf_text.replace("\r", " ").replace("\n", " "))
        m_pdf_title = re.search(
            r"(?:Demo Case File|Case File|Case Title|Subject|Matter|FIR\s+Brief)\s*:\s*(.{8,140}?)(?=\s+(?:Case Reference|Date of Incident|Place of Occurrence|Jurisdiction|1\.\s+Summary)|\Z)",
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
    summary_seed = (clean_prompt or pdf_text).replace("\n", " ").strip()
    cleaned_summary = summary_seed[:420] + ("…" if len(summary_seed) > 420 else "")

    result = Agent1IntakeResult(
        title=title,
        cleaned_summary=cleaned_summary,
        incident_date=incident_date,
        incident_date_source=date_source,
        criminal_regime=regime,
        regime_explanation=regime_expl,
        legal_domains=domains,
        detected_issues=issues,
        sub_queries=sub_queries,
        missing_facts=missing_facts,
        uploaded_pdf_filename=pdf_filename if pdf_bytes else None,
        uploaded_pdf_pages=pdf_pages,
        prompt_injection_warning=injection_flagged,
        warnings=warnings,
    )
    return result, combined_text
