"""Deterministic judgment paragraph splitter and legal reference extractor."""

import re
from dataclasses import dataclass

_PAGE_MARKER_RE = re.compile(r"^\[Page\s+(\d+)(?:\s+·\s+OCR)?\]$", re.IGNORECASE)
_PARA_START_RE = re.compile(r"^(?:\[(\d+)\]|(\d+)\.|Para(?:graph)?\s+(\d+)[.:]?)\s+(.+)$")
_ARTICLE_REF_RE = re.compile(r"\bArticle(?:s)?\s+(\d+[A-Z]?(?:\(\d+\))?)\b", re.IGNORECASE)
_SECTION_REF_RE = re.compile(r"\bSection(?:s)?\s+(\d+[A-Z]?(?:\(\d+\))?)\b", re.IGNORECASE)
_CITATION_REF_RE = re.compile(
    r"\b(?:\d{4}\s+INSC\s+\d+|\(\d{4}\)\s+\d+\s+SCC\s+\d+|"
    r"AIR\s+\d{4}\s+SC\s+\d+|\d{4}\s+SCC\s+OnLine\s+\w+\s+\d+)\b"
)
_ACT_REF_RE = re.compile(
    r"\b([A-Z][A-Za-z0-9,&\s]{2,80}?(?:Act|Sanhita|Adhiniyam|Code),\s*\d{4})\b"
)


@dataclass(frozen=True)
class ParsedParagraph:
    """Paragraph unit with page provenance."""

    para_number: int
    page_number: int | None
    text: str


@dataclass(frozen=True)
class ExtractedLegalRefs:
    """Structured legal references extracted from judgment text."""

    articles: list[str]
    sections: list[str]
    acts: list[str]
    citations: list[str]


def extract_judgment_paragraphs(raw_text: str) -> list[ParsedParagraph]:
    """Split extracted judgment text into numbered paragraphs preserving page provenance."""
    paragraphs: list[ParsedParagraph] = []
    current_page: int | None = 1
    current_num: int | None = None
    current_page_start: int | None = 1
    buffer: list[str] = []
    fallback_counter = 0

    def flush() -> None:
        nonlocal current_num, buffer, fallback_counter
        if not buffer:
            return
        body = " ".join(buffer).strip()
        if not body:
            buffer = []
            return
        if current_num is None:
            fallback_counter += 1
            num = fallback_counter
        else:
            num = current_num
            fallback_counter = max(fallback_counter, num)
        paragraphs.append(
            ParsedParagraph(
                para_number=num,
                page_number=current_page_start,
                text=body,
            )
        )
        current_num = None
        buffer = []

    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line:
            if current_num is None and buffer:
                flush()
            continue

        page_match = _PAGE_MARKER_RE.match(line)
        if page_match:
            current_page = int(page_match.group(1))
            continue

        para_match = _PARA_START_RE.match(line)
        if para_match:
            flush()
            num_str = para_match.group(1) or para_match.group(2) or para_match.group(3)
            current_num = int(num_str)
            current_page_start = current_page
            buffer.append(para_match.group(4).strip())
            continue

        if not buffer:
            current_page_start = current_page
        buffer.append(line)

    flush()
    return paragraphs


def extract_judgment_references(raw_text: str) -> ExtractedLegalRefs:
    """Extract referenced Articles, Sections, named Acts, and case citations."""
    articles = sorted({m.strip() for m in _ARTICLE_REF_RE.findall(raw_text)})
    sections = sorted({m.strip() for m in _SECTION_REF_RE.findall(raw_text)})
    acts = sorted({" ".join(m.split()) for m in _ACT_REF_RE.findall(raw_text)})
    citations = sorted({" ".join(m.split()) for m in _CITATION_REF_RE.findall(raw_text)})
    return ExtractedLegalRefs(
        articles=articles[:100],
        sections=sections[:100],
        acts=acts[:100],
        citations=citations[:100],
    )
