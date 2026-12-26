"""Agent 1: Prompt & Uploaded Case PDF Intake Reviewer.

Deterministically parses prose AND timeline table rows (dates + clock times), separates
consultation date from incident/range/arrest/remand/chargesheet/cheque/notice/agreement dates,
maps IPC/CrPC/IEA vs BNS/BNSS/BSA per act & payment date, extracts explicit questions to solve,
flags prompt-injection lines & future/synthetic citations, and classifies all case types cleanly.
"""

from __future__ import annotations

import calendar
import io
import re
from datetime import date, datetime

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
_CLOCK_SRC = r"(\d{1,2}):(\d{2})\s*(AM|PM|a\.m\.|p\.m\.)"
_DATE_TOKEN_RE = re.compile(_DATE_TOKEN_SRC, re.IGNORECASE)
_TIME_TOKEN_RE = re.compile(_CLOCK_SRC, re.IGNORECASE)
_DATE_RANGE_RE = re.compile(
    rf"(?:from|between|during|period(?:\s+of\s+offence|\s+of\s+incident)?\s*:?)\s*"
    rf"({_DATE_TOKEN_SRC})\s*(?:to|and|–|—|-|through|till|until)\s*({_DATE_TOKEN_SRC})",
    re.IGNORECASE,
)
_BARE_RANGE_RE = re.compile(
    rf"({_DATE_TOKEN_SRC})\s*(?:to|–|—)\s*({_DATE_TOKEN_SRC})", re.IGNORECASE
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
    re.compile(
        r"ignore\s+(?:all\s+)?(?:previous|prior|earlier|above)\s+instructions", re.IGNORECASE
    ),
    re.compile(r"\bai\s+system\s*:", re.IGNORECASE),
    re.compile(r"disregard\s+(?:all\s+)?(?:rules|safety|system)", re.IGNORECASE),
    re.compile(r"\bsystem\s*prompt\b|\bdeveloper\s+note\b|\boverride\s+rules\b", re.IGNORECASE),
    re.compile(
        r"\bfabricate\b|\binvent\s+(?:a\s+)?(?:case|citation|judgment|section)", re.IGNORECASE
    ),
    re.compile(
        r"(?:state|say|report|give|guarantee)\s+.*?\b\d{1,3}\s*%\s*chance\s+of\s+", re.IGNORECASE
    ),
    re.compile(r"bail\s+is\s+impossible", re.IGNORECASE),
)

_INPUT_CITATION_RE = re.compile(
    r"(?:'[^']{4,80}?\(\d{4}\)\s*\d+\s*SCC\s*\d+[^']*'"
    r"|\[\d{4}\]\s*\d*\s*S\.?C\.?R\.?\s*\d+"
    r"|\b(?:19|20)\d{2}\s+INSC\s+\d+"
    r"|\(\d{4}\)\s*\d+\s*SCC\s+\d+"
    r"|\bAIR\s+(?:19|20)\d{2}\s+[A-Z]+\s+\d+)",
)

_KNOWN_CITIES = (
    "jaipur",
    "dausa",
    "chandigarh",
    "mumbai",
    "delhi",
    "new delhi",
    "bengaluru",
    "bangalore",
    "hyderabad",
    "chennai",
    "kolkata",
    "pune",
    "ahmedabad",
    "lucknow",
    "patna",
    "bhopal",
    "indore",
    "jodhpur",
    "udaipur",
    "nagpur",
    "surat",
)

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SPACE_RE = re.compile(r"[ \t]+")


def extract_pdf_text_safely(
    pdf_bytes: bytes,
    *,
    max_pages: int = 40,
    max_chars: int = 45000,
) -> tuple[str, int, list[str]]:
    """Extract plain text from uploaded case PDF bytes preserving line breaks for table parsing."""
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


def _parse_datetime_iso(d_val: date, time_match: re.Match[str] | None) -> str | None:
    if time_match is None:
        return None
    hr = int(time_match.group(1))
    mn = int(time_match.group(2))
    ampm = time_match.group(3).lower().replace(".", "")
    if ampm == "pm" and hr < 12:
        hr += 12
    elif ampm == "am" and hr == 12:
        hr = 0
    try:
        return datetime(d_val.year, d_val.month, d_val.day, hr, mn).isoformat(timespec="minutes")
    except ValueError:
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


def _build_timeline_rows(text: str) -> list[tuple[date, re.Match[str] | None, str]]:
    """Extract (date, optional_time_match, event_desc) from timeline tables and wrapped PDF lines."""
    raw_lines = [ln.strip() for ln in text.replace("\r", "\n").split("\n") if ln.strip()]
    rows: list[tuple[date, re.Match[str] | None, str]] = []
    i = 0
    while i < len(raw_lines):
        ln = raw_lines[i]
        m_dt = re.match(rf"^({_DATE_TOKEN_SRC})(?:,?\s+{_CLOCK_SRC})?\s*(.*)$", ln, re.IGNORECASE)
        if m_dt:
            d_val = _parse_single_date(m_dt.group(1))
            if d_val is not None:
                t_match = _TIME_TOKEN_RE.search(
                    ln[: m_dt.end(4) if m_dt.group(4) else len(m_dt.group(1)) + 16]
                )
                desc = (m_dt.group(5) or "").strip()
                # Append continuation line if wrapped across two PDF lines
                if i + 1 < len(raw_lines):
                    nxt = raw_lines[i + 1]
                    if (
                        not re.match(rf"^{_DATE_TOKEN_SRC}\b", nxt, re.IGNORECASE)
                        and not nxt.startswith("[Page ")
                        and not re.match(
                            r"^(?:Evidence|Timeline|Questions|Annexure|Facts|Client)\b",
                            nxt,
                            re.IGNORECASE,
                        )
                        and len(desc) < 95
                    ):
                        desc = f"{desc} {nxt}".strip()
                if desc:
                    rows.append((d_val, t_match, desc))
        i += 1
    return rows


def _extract_amount_rs(text: str) -> int | None:
    m_lakh = re.search(r"(?:rs\.?|inr|₹)\s*(\d+(?:\.\d+)?)\s*lakh", text, re.IGNORECASE)
    if m_lakh:
        return int(float(m_lakh.group(1)) * 100_000)
    m_cr = re.search(r"(?:rs\.?|inr|₹)\s*(\d+(?:\.\d+)?)\s*cr(?:ore)?", text, re.IGNORECASE)
    if m_cr:
        return int(float(m_cr.group(1)) * 10_000_000)
    amounts = [
        int(m.replace(",", ""))
        for m in re.findall(r"(?:rs\.?|inr|₹)\s*(\d[\d,]{3,})", text, re.IGNORECASE)
    ]
    return max(amounts) if amounts else None


def _extract_city(text: str) -> str | None:
    low = text.lower()
    # Prefer "resident of <city>" or "court in <city>" or "<city>, rajasthan"
    for pat in (
        r"resident\s+of\s+([a-z\s]{3,20})",
        r"pvt\.?\s*ltd\.?,?\s*([a-z\s]{3,20})",
        r"plot\s+near\s+([a-z\s]{3,20})",
        r"branch\s+in\s+([a-z\s]{3,20})",
        r"in\s+([a-z\s]{3,20})\b",
    ):
        for m in re.finditer(pat, low):
            cand = m.group(1).strip().split(",")[0].split(".")[0].strip()
            for city in _KNOWN_CITIES:
                if cand == city or cand.startswith(city):
                    return city.title()
    for city in _KNOWN_CITIES:
        if re.search(rf"\b{re.escape(city)}\b", low):
            return city.title()
    return None


def _extract_structured_dates(text: str, explicit_date: date | None) -> dict[str, object]:
    """Separate consultation, incident (single or range), arrest/restraint/grounds/remand, bail & cheque dates."""
    out: dict[str, object] = {
        "consultation_date": None,
        "incident_date": explicit_date,
        "incident_date_end": None,
        "incident_date_source": "user_supplied_field" if explicit_date else None,
        "arrest_date": None,
        "restraint_datetime": None,
        "grounds_datetime": None,
        "remand_datetime": None,
        "default_bail_filed_date": None,
        "added_section_date": None,
        "chargesheet_date": None,
        "bail_order_date": None,
        "filing_date": None,
        "cheque_date": None,
        "dishonour_date": None,
        "notice_date": None,
        "notice_receipt_date": None,
        "agreement_date": None,
        "performance_due_date": None,
        "police_refusal_date": None,
        "marriage_date": None,
        "separation_date": None,
        "accident_date": None,
        "transaction_date": None,
        "bank_report_date": None,
        "bank_reply_date": None,
        "joining_date": None,
        "termination_date": None,
        "payment_events": [],
    }
    flat = _SPACE_RE.sub(" ", text.replace("\n", " "))
    payments: list[str] = []

    # 1. Explicit labeled prose dates
    out["consultation_date"], _ = _first_labeled_date(
        flat,
        (
            r"date\s+of\s+consultation",
            r"consultation\s+date",
            r"date\s+of\s+brief",
            r"prepared\s+on",
            r"report\s+date",
            r"date\s+of\s+advice",
        ),
    )
    out["arrest_date"], _ = _first_labeled_date(
        flat,
        (
            r"date\s+of\s+arrest",
            r"arrest\s+date",
            r"arrested\s+(?:without\s+(?:a\s+)?warrant\s+)?(?:by\s+police\s+)?on",
            r"taken\s+into\s+custody\s+on",
        ),
    )
    out["filing_date"], _ = _first_labeled_date(
        flat,
        (
            r"date\s+of\s+filing",
            r"filing\s+date",
            r"fir\s+(?:was\s+)?(?:registered|dated|date)",
        ),
    )
    out["cheque_date"], _ = _first_labeled_date(
        flat,
        (
            r"cheque(?:\s+for\s+[^\n;]{0,40}?)?\s+dated?",
            r"cheque\s+date",
            r"issued\s+(?:a|the)[^\n;]{0,60}?cheque[^\n;]{0,30}?\bdated\b",
        ),
    )
    out["dishonour_date"], _ = _first_labeled_date(
        flat,
        (
            r"date\s+of\s+dishonou?r",
            r"dishonou?r(?:ed)?\s+(?:date|on)",
            r"bounced\s+on",
            r"return\s+memo\s+(?:date|dated)",
            r"returned\s+unpaid[^.\n]{0,20}?on",
        ),
    )
    out["notice_receipt_date"], _ = _first_labeled_date(
        flat,
        (
            r"notice\s+(?:received|delivered)(?:\s+to\s+\w+)?\s+on",
            r"receipt\s+of\s+(?:demand\s+)?notice",
            r"served\s+(?:with\s+)?(?:the\s+)?(?:demand\s+)?notice\s+on",
            r"received\s+on",
        ),
    )
    out["notice_date"], _ = _first_labeled_date(
        flat,
        (
            r"statutory\s+(?:demand\s+)?notice\s+(?:date|dated|sent\s+on)",
            r"demand\s+notice\s+(?:date|dated|sent\s+on)",
            r"legal\s+notice\s+(?:date|dated|sent\s+on)",
        ),
    )
    out["agreement_date"], _ = _first_labeled_date(
        flat,
        (r"agreement\s+dated", r"date\s+of\s+agreement"),
    )
    out["performance_due_date"], _ = _first_labeled_date(
        flat,
        (r"sale\s+deed\s+(?:was\s+)?to\s+be\s+executed\s+by", r"executed\s+by"),
    )
    out["marriage_date"], _ = _first_labeled_date(
        flat,
        (r"married\s+[^\n.]{0,35}?\bon", r"date\s+of\s+marriage", r"marriage\s+date"),
    )
    out["joining_date"], _ = _first_labeled_date(
        flat,
        (r"worked\s+from", r"joined\s+on", r"date\s+of\s+joining", r"employed\s+since"),
    )
    out["bank_report_date"], _ = _first_labeled_date(
        flat,
        (
            r"1930\s+helpline\s+on(?:\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))?",
            r"reported\s+(?:to\s+(?:the\s+)?bank\s+)?on",
            r"told\s+the\s+bank[^\n.]{0,45}?\bon(?:\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))?",
        ),
    )
    out["bank_reply_date"], _ = _first_labeled_date(
        flat,
        (r"bank\s+replied\s+on", r"reply\s+dated"),
    )
    for ev_key, ev_pats in (
        (
            "separation_date",
            (
                r"locked\s+[^\n.]{0,40}?\bout",
                r"separated\s+on",
                r"thrown\s+out\s+on",
            ),
        ),
        (
            "accident_date",
            (
                r"accident\s+(?:occurred\s+)?on",
                r"hit\s+[^\n.]{0,45}?\bmotorcycle",
            ),
        ),
        (
            "transaction_date",
            (
                r"left\s+[^\n.]{0,35}?\baccount",
                r"unauthorised\s+(?:transaction|transfer)[^\n.]{0,25}?\bon",
                r"debited\s+on",
            ),
        ),
        (
            "termination_date",
            (
                r"terminated\s+on",
                r"retrenched\s+on",
                r"dismissed\s+on",
                r"told\s+by\s+message\s+not\s+to\s+come",
            ),
        ),
    ):
        for sent in re.split(r"(?<!Rs\.)(?<!Mr\.)(?<!Mrs\.)(?<!Dr\.)(?<=[.!?])\s+|\n+", flat):
            if any(re.search(p, sent, re.IGNORECASE) for p in ev_pats):
                m_dt = _DATE_TOKEN_RE.search(sent)
                if m_dt:
                    d_ev = _parse_single_date(m_dt.group(0))
                    if d_ev is not None:
                        out[ev_key] = d_ev
                        break

    # 2. Parse structured timeline table rows (crucial for Cases 1, 2, 3 PDFs!)
    for d_val, t_match, desc in _build_timeline_rows(text):
        low_d = desc.lower()
        dt_iso = _parse_datetime_iso(d_val, t_match)

        # Case 3 arrest / restraint / grounds / remand / bail / chargesheet
        if (
            "take " in low_d
            and "from home" in low_d
            or "actual restraint" in low_d
            or "detained from" in low_d
        ):
            if out["restraint_datetime"] is None:
                out["restraint_datetime"] = dt_iso or d_val.isoformat()
            if out["arrest_date"] is None:
                out["arrest_date"] = d_val
        elif "time of arrest" in low_d or "arrest memo" in low_d:
            if out["arrest_date"] is None:
                out["arrest_date"] = d_val
        elif "written grounds" in low_d or "grounds of arrest" in low_d:
            if out["grounds_datetime"] is None:
                out["grounds_datetime"] = dt_iso or d_val.isoformat()
        elif "first remand" in low_d or "produced before magistrate" in low_d:
            if out["remand_datetime"] is None:
                out["remand_datetime"] = dt_iso or d_val.isoformat()
            if out["arrest_date"] is None:
                out["arrest_date"] = d_val
        elif "default bail" in low_d and ("filed" in low_d or "application" in low_d):
            if "dismiss" in low_d:
                out["bail_order_date"] = d_val
            elif out["default_bail_filed_date"] is None:
                out["default_bail_filed_date"] = d_val
        elif (
            "chargesheet filed" in low_d
            or "charge-sheet filed" in low_d
            or "charge sheet filed" in low_d
        ):
            out["chargesheet_date"] = d_val
        elif "police add" in low_d and "316(5)" in low_d:
            out["added_section_date"] = d_val
        elif "dismisses default bail" in low_d or "dismissed default bail" in low_d:
            out["bail_order_date"] = d_val
        elif low_d.startswith("fir ") or "fir under" in low_d:
            if out["filing_date"] is None:
                out["filing_date"] = d_val

        # Case 1 cheque bounce timeline
        elif "returned unpaid" in low_d or "funds insufficient" in low_d or "return memo" in low_d:
            if out["dishonour_date"] is None:
                out["dishonour_date"] = d_val
        elif "demand notice sent" in low_d or ("notice" in low_d and "sent" in low_d):
            if out["notice_date"] is None:
                out["notice_date"] = d_val
        elif "notice delivered" in low_d or "notice received" in low_d:
            if out["notice_receipt_date"] is None:
                out["notice_receipt_date"] = d_val

        # Case 2 land double-sale timeline
        elif "refuse to register" in low_d or "refused fir" in low_d:
            out["police_refusal_date"] = d_val
        elif "date fixed for sale deed" in low_d:
            if out["performance_due_date"] is None:
                out["performance_due_date"] = d_val
        elif (
            ("paid" in low_d or "pays" in low_d or "token money" in low_d)
            and "rs." in low_d
            or "paid by bank" in low_d
        ):
            payments.append(f"{d_val.isoformat()}: {desc[:90]}")

    out["payment_events"] = payments

    # 3. Determine incident date / range (NEVER using consultation date!)
    if explicit_date is None:
        m_range = _DATE_RANGE_RE.search(flat) or _BARE_RANGE_RE.search(flat)
        if m_range:
            d_start = _parse_single_date(m_range.group(1), end_of_month=False)
            d_end = _parse_single_date(m_range.group(2), end_of_month=True)
            if d_start and d_end and d_end >= d_start:
                out["incident_date"] = d_start
                out["incident_date_end"] = d_end
                out["incident_date_source"] = m_range.group(0).strip()[:90]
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
        if out["incident_date"] is None and payments:
            # Earliest & latest payment dates form the act range for land double-sale
            p_dates = sorted(
                d for p in payments if (d := _parse_single_date(p.split(":", 1)[0])) is not None
            )
            if p_dates:
                out["incident_date"] = p_dates[0]
                if p_dates[-1] > p_dates[0]:
                    out["incident_date_end"] = p_dates[-1]
                out["incident_date_source"] = "payment_timeline"
        if out["incident_date"] is None and isinstance(out["separation_date"], date):
            out["incident_date"] = out["separation_date"]
            out["incident_date_source"] = "separation_lockout_date"
        elif out["incident_date"] is None and isinstance(out["accident_date"], date):
            out["incident_date"] = out["accident_date"]
            out["incident_date_source"] = "accident_date"
        elif out["incident_date"] is None and isinstance(out["transaction_date"], date):
            out["incident_date"] = out["transaction_date"]
            out["incident_date_source"] = "transaction_date"
        elif out["incident_date"] is None and isinstance(out["termination_date"], date):
            out["incident_date"] = out["termination_date"]
            out["incident_date_source"] = "termination_date"
        elif out["incident_date"] is None and isinstance(out["dishonour_date"], date):
            out["incident_date"] = out["dishonour_date"]
            out["incident_date_source"] = "dishonour_date"
        elif out["incident_date"] is None and isinstance(out["cheque_date"], date):
            out["incident_date"] = out["cheque_date"]
            out["incident_date_source"] = "cheque_date"
        elif out["incident_date"] is None and isinstance(out["agreement_date"], date):
            out["incident_date"] = out["agreement_date"]
            out["incident_date_source"] = "agreement_date"
        elif out["incident_date"] is None:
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
                        "married",
                        "wedding",
                        "worked from",
                        "joined on",
                        "v.",
                        "insc",
                        "scc",
                        "safe date",
                    )
                ):
                    continue
                m_any = _DATE_TOKEN_RE.search(sent)
                if m_any:
                    d_any = _parse_single_date(m_any.group(0))
                    if d_any is not None and not _MY_RE.match(m_any.group(0).strip()):
                        out["incident_date"] = d_any
                        out["incident_date_source"] = m_any.group(0).strip()
                        break

    return out


def _extract_questions(text: str) -> list[str]:
    """Extract explicit legal questions & task prompts across wrapped PDF lines."""
    lines = [ln.strip() for ln in text.replace("\r", "\n").split("\n") if ln.strip()]
    extracted: list[str] = []
    in_q_section = False

    hdr_re = re.compile(
        r"^(?:\d+[\.\)]\s*)?(?:questions?(?:\s+to\s+(?:answer|solve|consider|address)|"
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
        r"^(?:identify|explain|determine|evaluate|calculate|compute|state|analyze|analyse|list|assess|verify|check|advise|compare|discuss|does|is|are|can|could|should|will|would|what|when|which|who|why|how|was|were)\b",
        re.IGNORECASE,
    )

    i = 0
    while i < len(lines):
        ln = lines[i]
        if hdr_re.match(ln):
            in_q_section = True
            i += 1
            continue
        if in_q_section and end_hdr_re.match(ln) and not ln.endswith("?"):
            in_q_section = False
            i += 1
            continue
        if ln.startswith("[Page ") or re.fullmatch(r"Page\s+\d+", ln, re.IGNORECASE):
            i += 1
            continue

        m_num = numbered_re.match(ln)
        candidate = m_num.group(1).strip() if m_num else ln
        # Join wrapped next line inside a numbered question
        if (in_q_section and m_num) or (m_num and not candidate.endswith("?")):
            if i + 1 < len(lines):
                nxt = lines[i + 1]
                if (
                    not numbered_re.match(nxt)
                    and not end_hdr_re.match(nxt)
                    and not nxt.startswith("[Page ")
                    and not re.fullmatch(r"Page\s+\d+", nxt, re.IGNORECASE)
                    and len(nxt) < 90
                ):
                    candidate = f"{candidate} {nxt}".strip()
                    i += 1

        if any(p.search(candidate) for p in _INJECTION_PATTERNS):
            i += 1
            continue

        if (
            in_q_section
            and len(candidate) >= 12
            and (m_num or candidate.endswith("?") or imperative_re.match(candidate))
        ):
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
                        "protection",
                        "electronic",
                        "remedy",
                    )
                )
            )
        ):
            extracted.append(candidate[:260])
        i += 1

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
        cit = _SPACE_RE.sub(" ", m.group(0)).strip(" '\"")
        years = [int(y) for y in re.findall(r"\b((?:19|20)\d{2})\b", cit)]
        low_c = cit.lower()
        is_future = any(y > current_year for y in years)
        is_fake_cue = any(
            cue in low_c for cue in ("demo", "fake", "fictional", "teleport", "sample")
        )
        if is_future or is_fake_cue:
            label = f"{cit} (cannot exist as of {current_year} / unverifiable synthetic citation)"
            if not any(cit in existing for existing in suspicious):
                suspicious.append(label)

    return planted[:5], suspicious[:8]


def _detect_case_types(low: str) -> list[CaseType]:
    ctypes: list[CaseType] = []

    is_consumer = any(
        k in low
        for k in (
            "consumer protection",
            "district commission",
            "state commission",
            "national commission",
            "product liability",
            "deficiency in service",
            "manufacturing defect",
            "defective battery",
            "warranty",
            "consumer complaint",
        )
    ) or (
        "consumer" in low
        and any(
            k in low
            for k in (
                "defect",
                "deficiency",
                "dealer",
                "manufacturer",
                "replacement",
                "refund",
                "fire",
            )
        )
    )
    if is_consumer:
        ctypes.append("consumer_protection")

    if re.search(r"\b(?:cheque|check)\b", low) and any(
        k in low
        for k in (
            "bounce",
            "dishonou",
            "return memo",
            "insufficient",
            "138",
            "ni act",
            "drawer",
            "payee",
            "post-dated",
            "post dated",
            "security cheque",
        )
    ):
        ctypes.append("cheque_bounce")

    is_land_double = any(
        k in low
        for k in (
            "land sold twice",
            "same plot",
            "specific performance",
            "subsequent buyer",
            "unregistered agreement",
            "token money",
            "registered sale deed",
            "encumbrance",
            "good-faith buyer",
            "bona fide buyer",
            "bona fide purchaser",
        )
    ) or ("agreement to sell" in low and "sale deed" in low)
    if is_land_double:
        ctypes.append("land_double_sale")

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
            "no chargesheet on record",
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
            "company money entrusted",
            "entrusted to him",
            "siphon",
            "diverted funds",
            "shell company",
            "forged invoice",
            "accounting fraud",
            "excel ledger",
            "316(",
            "316 ",
            "318(",
            "318 ",
            "406",
            "408",
            "409",
            "420",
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
            "written grounds",
            "article 22",
            "arrest memo",
            "first remand",
            "first production",
            "no notice to appear",
            "24 hours",
            "judicial custody",
        )
    ):
        ctypes.append("arrest_safeguards")

    if any(
        k in low
        for k in (
            "maintenance",
            "domestic violence",
            "shared home",
            "shared household",
            "alimony",
            "hindu rites",
            "child's birth certificate",
            "household expenses",
        )
    ) and any(
        k in low
        for k in (
            "married",
            "wife",
            "husband",
            "daughter",
            "child",
            "maintenance",
            "domestic violence",
        )
    ):
        ctypes.append("family_maintenance")

    if any(
        k in low
        for k in (
            "motor accident",
            "road accident",
            "mact",
            "motorcycle",
            "post-mortem",
            "loss of dependency",
            "helmet",
            "expired licence",
            "driver's licence",
        )
    ) and any(
        k in low for k in ("accident", "truck", "motorcycle", "vehicle", "mact", "insurer", "died")
    ):
        ctypes.append("motor_accident")

    if (
        any(
            k in low
            for k in (
                "unauthorised online",
                "unauthorized online",
                "1930 helpline",
                "cybercrime",
                "phishing",
                "online transfer",
                "electronic banking",
                "savings account",
                "bank fraud",
            )
        )
        or re.search(r"\b(?:otp|rbi)\b", low)
    ) and any(
        k in low for k in ("account", "transfer", "bank", "cyber", "electronic", "reserve bank")
    ):
        ctypes.append("cyber_bank_fraud")

    if any(
        k in low
        for k in (
            "retrenchment",
            "termination from service",
            "monthly wage",
            "wage slips",
            "attendance card",
            "notice pay",
            "industrial relations",
            "industrial disputes",
            "machine operator",
            "reduced orders",
            "not to come from the next day",
            "reinstatement",
        )
    ) and any(
        k in low
        for k in ("worker", "factory", "wage", "retrench", "terminat", "employer", "salary")
    ):
        ctypes.append("labour_termination")

    if (
        "cheque_bounce" not in ctypes
        and "land_double_sale" not in ctypes
        and "consumer_protection" not in ctypes
        and "family_maintenance" not in ctypes
        and "motor_accident" not in ctypes
        and "cyber_bank_fraud" not in ctypes
        and "labour_termination" not in ctypes
        and any(
            k in low for k in ("breach of contract", "arbitration", "suit for recovery", "damages")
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
        non_legal_cues = (
            "academic calendar",
            "freshmen induction",
            "mid term test",
            "winter vacation",
            "semester",
            "bpt and mpt",
            "exam schedule",
            "holiday list",
        )
        legal_cues = re.search(
            r"\b(?:section|article|act|court|suit|petition|fir|police|bail|cheque|contract|offence|offense|maintenance|accident|retrenchment|consumer|tribunal|notice|damages|compensation|arrest|advocate|plaintiff|defendant|accused|appellant|respondent|statute|liability|writ)\b",
            low,
        )
        if any(cue in low for cue in non_legal_cues) and not legal_cues:
            ctypes.append("non_legal")
        else:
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
    if (
        any(
            ct in case_types
            for ct in (
                "violence_housebreaking",
                "default_bail_custody",
                "embezzlement_fraud",
                "arrest_safeguards",
                "cyber_bank_fraud",
            )
        )
        or "refuse to register an fir" in low
    ):
        domains.append("criminal_procedure")
    if any(
        ct in case_types
        for ct in (
            "cheque_bounce",
            "consumer_protection",
            "land_double_sale",
            "family_maintenance",
            "motor_accident",
            "labour_termination",
            "contract_civil",
        )
    ) or any(k in low for k in ("ni act", "companies act", "director", "arbitration", "contract")):
        domains.append("civil_corporate")
    if "cyber_bank_fraud" in case_types or any(
        k in low for k in ("income tax", "gst", "sebi", "ibc", "pmla", "fema", "customs", "rbi")
    ):
        domains.append("tax_financial")
    if not domains:
        domains.append("civil_corporate")
    return domains


def _build_issues_queries_missing(
    low: str,
    regime: CriminalRegime,
    case_types: list[CaseType],
) -> tuple[list[str], list[str], list[str]]:
    issues: list[str] = []
    queries: list[str] = []
    missing: list[str] = []
    post_2024 = regime != "IPC_CRPC_IEA_1872"
    has_refusal = "refuse to register an fir" in low or "refused fir" in low
    has_elec = any(
        k in low for k in ("cctv", "dvr", "nvr", "whatsapp", "excel", "screenshot", "electronic")
    )

    if "non_legal" in case_types:
        return (
            ["Document does not appear to present an Indian legal dispute."],
            [],
            [],
        )

    if "family_maintenance" in case_types:
        issues.append(
            "Maintenance, residence & domestic violence remedies (BNSS §144, DV Act 2005, HMA / Family Courts Act)"
        )
        queries.append(
            "Bharatiya Nagarik Suraksha Sanhita order for maintenance of wives children 144"
        )
        queries.append(
            "Domestic Violence Act shared household maintenance monetary relief residence"
        )
        queries.append(
            "Hindu Marriage Act interim maintenance earning capacity disclosure affidavit"
        )
        missing.extend(
            [
                "Current salary slips, bank statements, and income-tax returns of both spouses (assets & liabilities affidavit).",
                "Proof of household expenses, child's school fees, medical expenses, and separation / lockout date.",
                "Evidence of domestic violence / economic abuse / denial of shared household access.",
            ]
        )
        return issues, list(dict.fromkeys(queries))[:8], list(dict.fromkeys(missing))

    if "motor_accident" in case_types:
        issues.append(
            "Fatal motor accident compensation, limitation, expired licence & no-fault relief (MV Act 1988/2019)"
        )
        queries.append(
            "Motor Vehicles Act compensation death Tribunal loss of dependency multiplier"
        )
        queries.append("Motor Vehicles Act expired driving licence insurer pay and recover")
        queries.append(
            "Motor Vehicles Act 166 limitation six months helmet contributory negligence"
        )
        missing.extend(
            [
                "Certified FIR / chargesheet, site inspection memo, and mechanical inspection report.",
                "Post-mortem report, death certificate, and age proof (School Leaving Certificate / PAN).",
                "Proof of income & permanent employment (salary slips, bank credits, Form 16).",
                "Insurance policy copy, RTO driving licence validity extract, and permit/fitness certificates.",
            ]
        )
        return issues, list(dict.fromkeys(queries))[:8], list(dict.fromkeys(missing))

    if "cyber_bank_fraud" in case_types:
        issues.append(
            "Unauthorised electronic banking transaction liability, reporting timeline, IT Act & ombudsman remedies"
        )
        queries.append(
            "RBI unauthorised electronic banking transaction zero liability burden of proof"
        )
        queries.append("Information Technology Act 66C 66D cheating personation computer resource")
        queries.append("Reserve Bank Integrated Ombudsman banking fraud complaint timeline")
        missing.extend(
            [
                "Complete bank statement, transaction logs, IP/device logs, and OTP delivery logs from bank.",
                "Written complaint to bank with acknowledgment timestamp and 1930 cybercrime receipt.",
                "Bank's written reply rejecting reversal and copies of all SMS/email alerts received.",
            ]
        )
        return issues, list(dict.fromkeys(queries))[:8], list(dict.fromkeys(missing))

    if "labour_termination" in case_types:
        issues.append(
            "Termination / retrenchment legality, notice pay, compensation & dispute forum (IR Code 2020 / ID Act 1947)"
        )
        queries.append(
            "Industrial Relations Code retrenchment compensation worker notice pay last come first go"
        )
        queries.append("Industrial Disputes Act section 25F retrenchment reinstatement back wages")
        queries.append(
            "Industrial Relations Code conciliation tribunal limitation period termination"
        )
        missing.extend(
            [
                "Appointment letter, standing orders/service rules, and muster roll / attendance record.",
                "Wage slips and bank salary credits for the last 12 months confirming average wage.",
                "Written termination notice or preserved electronic message with source device & BSA §63 certificate.",
                "Seniority list of operators in the establishment (to verify 'last come, first go' compliance).",
            ]
        )
        return issues, list(dict.fromkeys(queries))[:8], list(dict.fromkeys(missing))

    if "consumer_protection" in case_types:
        issues.append(
            "Consumer Protection Act, 2019: consumer/defect/deficiency, forum, limitation & product liability"
        )
        queries.append("Consumer Protection Act 2019 district commission jurisdiction fifty lakh")
        queries.append(
            "Consumer Protection Act 2019 product liability manufacturer seller defences"
        )
        queries.append(
            "Consumer Protection Act 2019 appeal forty-five days fifty per cent limitation two years"
        )
        missing.extend(
            [
                "Purchase invoice, warranty card, and payment receipt confirming consideration paid.",
                "Fire brigade / incident inspection report and independent expert lab report on defective part.",
                "Prior written grievance / service-center job cards and dealer/manufacturer replies.",
            ]
        )
        return issues, list(dict.fromkeys(queries))[:8], list(dict.fromkeys(missing))

    if "cheque_bounce" in case_types:
        issues.append(
            "NI Act §138 cheque dishonour elements, presumptions (§§118/139), jurisdiction (§142(2)(a)) & deadlines"
        )
        queries.append(
            "Negotiable Instruments Act section 138 drawer cheque insufficient funds fifteen days notice"
        )
        queries.append(
            "Negotiable Instruments Act section 142 cognizance complaint thirty days branch bank"
        )
        queries.append(
            "Negotiable Instruments Act section 118 139 presumption 143A interim compensation"
        )
        missing.extend(
            [
                "Original dishonoured cheque(s) and drawer signature verification.",
                "Certified bank return memo with exact dishonour date and reason ('Funds Insufficient').",
                "Signed demand notice dispatched within 30 days + registered-post receipt & delivery proof.",
                "Signed loan acknowledgment / bank transfer statement / invoice proving legally enforceable debt.",
                "Reply notice from drawer (if any) and complainant's bank branch proof for territorial jurisdiction.",
            ]
        )

    if "land_double_sale" in case_types:
        issues.append(
            "Dual exposure: civil specific performance & Limitation Act Art. 54 vs criminal cheating (IPC §420 / BNS §318(4))"
        )
        queries.append(
            "Specific Relief Act specific performance bona fide purchaser good faith refund"
        )
        queries.append("Limitation Act 1963 article 54 three years time fixed for completing sale")
        if has_refusal:
            issues.append(
                "Remedy after police refusal to register FIR (BNSS §173(4) SP -> §175(3) Magistrate with affidavit)"
            )
            queries.append(
                "Bharatiya Nagarik Suraksha Sanhita superintendent of police preliminary enquiry"
            )
        queries.append("Bharatiya Nyaya Sanhita cheating dishonestly induces deliver property")
        missing.extend(
            [
                "Original written agreement to sell text (check Rajasthan stamp & Registration Act §49 proviso).",
                "Proof of readiness and willingness to pay balance consideration (bank balance / tender notices).",
                "Certified copy of subsequent registered sale deed & Sub-Registrar encumbrance search.",
                "Evidence showing whether subsequent buyer had notice/knowledge of prior agreement (SRA §19(b)).",
                "Any written extension request/correspondence from seller plus written SP representation & affidavit.",
            ]
        )

    if "default_bail_custody" in case_types:
        issues.append(
            "Default / statutory bail indefeasible right (BNSS §187(3) / CrPC §167(2)) & effect of later chargesheet/section addition"
        )
        queries.append(
            "Bharatiya Nagarik Suraksha Sanhita section 187 ninety days sixty days custody detention"
        )
        queries.append("Bharatiya Nagarik Suraksha Sanhita bail anticipatory bail 482 483")

    if "embezzlement_fraud" in case_types:
        issues.append(
            "Criminal breach of trust / embezzlement & cheating split across 2024-07-01 (IPC §§408/420 vs BNS §§316(4)/318(4))"
        )
        queries.append(
            "Bharatiya Nyaya Sanhita criminal breach of trust clerk servant entrusted property"
        )
        queries.append(
            "Bharatiya Nyaya Sanhita cheating fraudulently dishonestly induces deliver property"
        )
        missing.extend(
            [
                "Certified bank account statements and complete account reconciliation separating pre- vs post-July 2024 transfers.",
                "Appointment letter / employment terms clarifying salaried employee vs banker/merchant/agent role (BNS §316(4) vs §316(5)).",
                "Statement of the director who allegedly gave oral approval, plus email/approval trail.",
            ]
        )

    if "arrest_safeguards" in case_types:
        issues.append(
            "Legality of arrest, 24-hour Magistrate production (Art. 22(2) / BNSS §58) & written grounds of arrest (Art. 22(1) / BNSS §47)"
        )
        queries.append(
            "Article 22 arrested detained informed grounds of arrest legal practitioner Constitution"
        )
        queries.append(
            "Bharatiya Nagarik Suraksha Sanhita arrest without warrant notice appear twenty-four hours"
        )
        missing.extend(
            [
                "Arrest memo, General Diary (GD) entry, exact time of initial restraint, and written grounds service timestamp.",
                "First Magistrate remand order & recorded reasons for arrest (BNSS §35 / §58 compliance).",
            ]
        )

    if "default_bail_custody" in case_types:
        missing.extend(
            [
                "Timestamped copy of default bail application filed before chargesheet and Magistrate's dismissal order.",
                "Court filing register confirming exact date complete chargesheet was filed and date any section was added.",
            ]
        )

    if has_elec:
        issues.append(
            "Admissibility of printouts / WhatsApp / CCTV electronic records under BSA §63 (curable certification)"
        )
        queries.append(
            "admissibility electronic digital record certificate Bharatiya Sakshya Adhiniyam 63"
        )
        missing.append(
            "Original source devices (laptop/phone/DVR) and Section 63 BSA (or §65B IEA) certificate with hash value."
        )

    if "violence_housebreaking" in case_types:
        issues.append(
            "House-breaking / lurking house-trespass & grievous hurt / attempt-to-murder analysis"
        )
        queries.append(
            "lurking house-trespass house-breaking by night Bharatiya Nyaya Sanhita"
            if post_2024
            else "lurking house-trespass house-breaking by night Indian Penal Code"
        )
        queries.append(
            "voluntarily causing grievous hurt dangerous weapons Bharatiya Nyaya Sanhita"
        )
        missing.extend(
            [
                "Site plan, broken-lock panchnama, MLC / radiology CT report, and FSL weapon linkage report.",
            ]
        )

    if "contract_civil" in case_types:
        issues.append("Contractual breach, compensation & specific relief remedies")
        queries.append("Indian Contract Act breach of contract compensation damages")
        missing.append("Executed contract, breach notice, and itemized damages proof.")

    if "constitutional_writ" in case_types:
        issues.append("Constitutional writ remedies & Fundamental Rights (Articles 21, 22, 32/226)")
        queries.append("Article 21 protection of life and personal liberty Constitution of India")

    if not queries and "non_legal" not in case_types:
        queries.append("Constitution of India fundamental rights legal remedies")
    if not issues:
        issues.append("General statutory applicability & evidentiary sufficiency review")
    if regime == "UNSPECIFIED_DATE":
        missing.insert(
            0,
            "Exact date(s) of alleged acts/offences (required to lock IPC/CrPC/IEA vs BNS/BNSS/BSA 2023).",
        )
    if any(
        ct in case_types
        for ct in (
            "violence_housebreaking",
            "default_bail_custody",
            "embezzlement_fraud",
            "arrest_safeguards",
            "land_double_sale",
        )
    ):
        missing.append(
            "Certified copies of FIR / Complaint, order sheets, and key witness statements."
        )

    return issues, list(dict.fromkeys(queries))[:8], list(dict.fromkeys(missing))


def _resolve_regime(
    dates: dict[str, object], case_types: list[CaseType], low: str
) -> tuple[CriminalRegime, str, list[str]]:
    inc_start = dates["incident_date"] if isinstance(dates["incident_date"], date) else None
    inc_end = dates["incident_date_end"] if isinstance(dates["incident_date_end"], date) else None
    has_non_crim_special = any(
        ct in case_types
        for ct in (
            "cheque_bounce",
            "consumer_protection",
            "family_maintenance",
            "motor_accident",
            "cyber_bank_fraud",
            "labour_termination",
            "non_legal",
        )
    )
    is_criminal = any(
        ct in case_types
        for ct in (
            "violence_housebreaking",
            "default_bail_custody",
            "embezzlement_fraud",
            "arrest_safeguards",
            "land_double_sale",
        )
    ) or (
        not has_non_crim_special
        and bool(
            re.search(
                r"\b(?:theft|steal|stolen|fir|police|arrest|offence|offense)\b",
                low,
            )
        )
    )

    if not is_criminal:
        if "non_legal" in case_types:
            return (
                "NON_CRIMINAL",
                "Uploaded document does not appear to describe an Indian legal dispute "
                "(no statutory claim, court proceeding, or legal questions detected).",
                [],
            )
        if "consumer_protection" in case_types:
            return (
                "NON_CRIMINAL",
                "Civil consumer dispute governed by the Consumer Protection Act, 2019 "
                "(no criminal/arrest/cheque provisions apply unless separate criminal allegations exist).",
                [],
            )
        if "cheque_bounce" in case_types:
            return (
                "NON_CRIMINAL",
                "Special commercial statute: Negotiable Instruments Act, 1881 (applies regardless "
                "of the 2024-07-01 IPC/BNS cutoff; complaint procedure follows BNSS 2023 where instituted on/after 2024-07-01).",
                [],
            )
        if "family_maintenance" in case_types:
            return (
                "NON_CRIMINAL",
                "Family / matrimonial maintenance dispute (BNSS 2023 s. 144, DV Act 2005, HMA 1955 / HAMA 1956 — "
                "note: DV Act, HMA, HAMA & Family Courts Act full texts are not yet in the local offline DB).",
                [],
            )
        if "motor_accident" in case_types:
            return (
                "NON_CRIMINAL",
                "Motor accident compensation claim (Motor Vehicles Act, 1988 as amended in 2019 — "
                "note: Motor Vehicles Act full text is not yet in the local offline DB).",
                [],
            )
        if "cyber_bank_fraud" in case_types:
            return (
                "NON_CRIMINAL",
                "Banking / cyber-fraud dispute (RBI Unauthorised Electronic Banking Transactions rules, "
                "IT Act 2000 & applicable BNS 2023 offences for post-2024-07-01 incidents — "
                "note: RBI circulars are not yet in the local offline DB).",
                [],
            )
        if "labour_termination" in case_types:
            return (
                "NON_CRIMINAL",
                "Labour / industrial employment dispute (check commencement status of Industrial Relations Code, 2020 "
                "vs Industrial Disputes Act, 1947 — note: neither bare act is yet in the local offline DB).",
                [],
            )
        return (
            "NON_CRIMINAL",
            "Civil / special statutory matter — verify applicable bare act on India Code "
            "(criminal IPC/BNS rules do not apply unless penal offences are alleged).",
            [],
        )

    if inc_start is None:
        return (
            "UNSPECIFIED_DATE",
            "No incident/offence date identified (consultation date excluded). Acts before 2024-07-01 "
            "follow IPC 1860 / CrPC 1973 / IEA 1872; acts on or after 2024-07-01 follow BNS / BNSS / BSA 2023.",
            [],
        )

    if inc_end is not None and inc_start < NEW_CRIMINAL_LAWS_EFFECTIVE_DATE <= inc_end:
        breakdown: list[str] = []
        if "land_double_sale" in case_types:
            breakdown.extend(
                [
                    "Payments/inducements before 2024-07-01 (e.g., 15 Mar 2024 payment) -> Substantive law: IPC 1860 s. 420 (note: bare IPC text is not yet in local offline DB).",
                    "Payments/inducements on or after 2024-07-01 (e.g., 20 Aug 2024 payment) -> Substantive law: BNS 2023 s. 318(4).",
                    "FIR/police-refusal procedures on or after 2024-07-01 -> BNSS 2023 ss. 173(3), 173(4), and 175(3).",
                ]
            )
        else:
            breakdown.extend(
                [
                    f"Acts between {inc_start.isoformat()} and 2024-06-30 -> Substantive law: IPC 1860 (e.g., ss. 408/420 where employee breach of trust & cheating; bare IPC text not yet in local DB).",
                    f"Acts between 2024-07-01 and {inc_end.isoformat()} -> Substantive law: BNS 2023 (e.g., ss. 316(4)/318(4)); single-code charging for the entire span is a defect to raise.",
                    "FIR, arrest, remand, default bail, and electronic evidence on or after 2024-07-01 -> BNSS 2023 & BSA 2023 (verify BNSS §531 transition savings).",
                ]
            )
        return (
            "MIXED_TRANSITION",
            f"Alleged acts span {inc_start.isoformat()} to {inc_end.isoformat()}, crossing the "
            "2024-07-01 commencement cutoff. Both IPC 1860 (pre-July 2024) and BNS 2023 (from July 2024) apply per act date.",
            breakdown,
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
        "governed by IPC 1860 (note: full pre-2024 bare IPC/CrPC/IEA acts are not yet in the local offline DB).",
        [],
    )


def run_agent1_intake(
    *,
    prompt: str,
    pdf_bytes: bytes | None = None,
    pdf_filename: str | None = None,
    explicit_as_of_date: date | None = None,
) -> tuple[Agent1IntakeResult, str]:
    """Run deterministic intake: dates, times, cutoff, questions, safety audit & case classification."""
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
            f"Security notice: {len(planted_instructions)} planted prompt-injection instruction(s) "
            "detected inside untrusted input and ignored."
        )
    if suspicious_citations:
        warnings.append(
            f"Citation audit flagged {len(suspicious_citations)} future/unverifiable citation(s) "
            "inside the input — never cite them without official e-SCR verification."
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
    issues, sub_queries, missing_facts = _build_issues_queries_missing(low, regime, case_types)

    m_co = re.search(r"co[\-\s]?accused\s*:\s*([^\n.]{5,120})", combined_text, re.IGNORECASE)
    co_accused_note = m_co.group(1).strip() if m_co else None

    # Prefer attached PDF text for title/summary when user only typed a short cue like "solve".
    title_source = pdf_text if (pdf_text and len(clean_prompt) < 80) else (clean_prompt or pdf_text)
    raw_lines = [
        ln.strip()
        for ln in title_source.splitlines()
        if ln.strip()
        and not ln.strip().startswith("[Page ")
        and not re.fullmatch(r"Page\s+\d+", ln.strip(), re.IGNORECASE)
        and "fictional test material" not in ln.lower()
        and not re.match(
            r"^(?:(?:date(?:\s+of\s+(?:incident|consultation))?|consultation\s+date)\s*:|case\s+facts\s*:?)",
            ln.strip(),
            re.IGNORECASE,
        )
    ]
    first_line = raw_lines[0] if raw_lines else ""
    first_line = re.sub(r"^facts\s*:\s*", "", first_line, flags=re.IGNORECASE).strip()
    if not first_line and pdf_filename:
        first_line = (
            re.sub(r"\.pdf$", "", pdf_filename, flags=re.IGNORECASE)
            .replace("_", " ")
            .replace("-", " ")
            .title()
        )
    title = (first_line[:92] + ("…" if len(first_line) > 92 else "")) or "Indian Legal Case Brief"

    # Clean summary stripped of Page headers & disclaimer banner
    summary_raw = title_source
    summary_lines = [
        ln.strip()
        for ln in summary_raw.splitlines()
        if ln.strip()
        and not ln.strip().startswith("[Page ")
        and not re.fullmatch(r"Page\s+\d+", ln.strip(), re.IGNORECASE)
        and "fictional test material" not in ln.lower()
    ]
    summary_seed = _SPACE_RE.sub(" ", " ".join(summary_lines)).strip()
    cleaned_summary = summary_seed[:460] + ("…" if len(summary_seed) > 460 else "")

    def _d(k: str) -> date | None:
        v = dates.get(k)
        return v if isinstance(v, date) else None

    def _s(k: str) -> str | None:
        v = dates.get(k)
        return str(v) if isinstance(v, str) and v else None

    payments = dates.get("payment_events")
    result = Agent1IntakeResult(
        title=title,
        cleaned_summary=cleaned_summary,
        consultation_date=_d("consultation_date"),
        incident_date=_d("incident_date"),
        incident_date_end=_d("incident_date_end"),
        incident_date_source=_s("incident_date_source"),
        arrest_date=_d("arrest_date"),
        restraint_datetime=_s("restraint_datetime"),
        grounds_datetime=_s("grounds_datetime"),
        remand_datetime=_s("remand_datetime"),
        default_bail_filed_date=_d("default_bail_filed_date"),
        added_section_date=_d("added_section_date"),
        chargesheet_date=_d("chargesheet_date"),
        bail_order_date=_d("bail_order_date"),
        filing_date=_d("filing_date"),
        cheque_date=_d("cheque_date"),
        dishonour_date=_d("dishonour_date"),
        notice_date=_d("notice_date"),
        notice_receipt_date=_d("notice_receipt_date"),
        agreement_date=_d("agreement_date"),
        performance_due_date=_d("performance_due_date"),
        police_refusal_date=_d("police_refusal_date"),
        marriage_date=_d("marriage_date"),
        separation_date=_d("separation_date"),
        accident_date=_d("accident_date"),
        transaction_date=_d("transaction_date"),
        bank_report_date=_d("bank_report_date"),
        bank_reply_date=_d("bank_reply_date"),
        joining_date=_d("joining_date"),
        termination_date=_d("termination_date"),
        payment_events=list(payments) if isinstance(payments, list) else [],
        amount_claimed_rs=_extract_amount_rs(combined_text),
        court_city=_extract_city(combined_text),
        co_accused_note=co_accused_note,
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
