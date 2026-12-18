"""Query language detection, legal entity extraction, and temporal hints."""

import re
from dataclasses import dataclass
from datetime import date

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_ARTICLE_RE = re.compile(r"\bArticle(?:s)?\s+(\d+[A-Z]?)\b", re.IGNORECASE)
_SECTION_RE = re.compile(r"\bSection(?:s)?\s+(\d+[A-Z]?)\b", re.IGNORECASE)
_CITATION_RE = re.compile(
    r"(?:\b\d{4}\s+INSC\s+\d+\b|\(\d{4}\)\s+\d+\s+SCC\s+\d+\b|\bAIR\s+\d{4}\s+SC\s+\d+\b)"
)
_ISO_DATE_RE = re.compile(r"\b((?:19|20)\d{2}-\d{2}-\d{2})\b")
_CRIMINAL_KEYWORDS = (
    "ipc",
    "bns",
    "crpc",
    "bnss",
    "bsa",
    "evidence act",
    "murder",
    "cheating",
    "fir",
    "bail",
    "theft",
    "offence",
    "penal",
)


@dataclass(frozen=True)
class QueryAnalysis:
    """Extracted linguistic, legal, and temporal query signals."""

    language: str
    articles: list[str]
    sections: list[str]
    citations: list[str]
    detected_event_date: date | None
    is_criminal_query: bool
    warnings: list[str]


def detect_language(text: str) -> str:
    """Classify input text as 'en', 'hi', or 'mixed'."""
    hi_count = len(_DEVANAGARI_RE.findall(text))
    en_count = len(_LATIN_RE.findall(text))
    if hi_count > 0 and en_count > 0:
        if hi_count >= 3 and en_count >= 3:
            return "mixed"
        return "hi" if hi_count > en_count else "en"
    if hi_count > 0:
        return "hi"
    return "en"


def analyze_query(query: str, explicit_as_of_date: date | None = None) -> QueryAnalysis:
    """Extract Articles, Sections, citations, language, and date cues."""
    language = detect_language(query)
    articles = sorted({m.upper() for m in _ARTICLE_RE.findall(query)})
    sections = sorted({m.upper() for m in _SECTION_RE.findall(query)})
    citations = sorted({" ".join(m.split()) for m in _CITATION_RE.findall(query)})

    detected_date = explicit_as_of_date
    if detected_date is None:
        date_match = _ISO_DATE_RE.search(query)
        if date_match:
            try:
                detected_date = date.fromisoformat(date_match.group(1))
            except ValueError:
                detected_date = None

    lowered = query.lower()
    is_criminal = any(kw in lowered for kw in _CRIMINAL_KEYWORDS)
    warnings: list[str] = []
    if is_criminal and detected_date is None:
        warnings.append(
            "Criminal law transition note: BNS/BNSS/BSA took effect on 2024-07-01. "
            "Supply as_of_date to resolve pre- vs post-July 2024 provisions."
        )

    return QueryAnalysis(
        language=language,
        articles=articles,
        sections=sections,
        citations=citations,
        detected_event_date=detected_date,
        is_criminal_query=is_criminal,
        warnings=warnings,
    )
