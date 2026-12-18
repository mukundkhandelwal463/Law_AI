"""Chapter- and page-aware structure parser for legal textbooks and commentaries."""

import re
from dataclasses import dataclass

_PAGE_RE = re.compile(r"^\[Page\s+(\d+)(?:\s+·\s+OCR)?\]$", re.IGNORECASE)
_CHAPTER_RE = re.compile(r"^(?:CHAPTER|Chapter)\s+([0-9]+|[IVXLCDM]+)\s*(?:[:.\-—]+\s*(.+))?$")
_SUBHEADING_RE = re.compile(r"^(?:\d+(?:\.\d+)+|[A-Z][A-Z0-9\s,&'\-]{4,60})\s*$")

_ROMAN_MAP: dict[str, int] = {
    "I": 1,
    "V": 5,
    "X": 10,
    "L": 50,
    "C": 100,
    "D": 500,
    "M": 1000,
}


def _parse_chapter_number(raw: str, fallback: int) -> int:
    if raw.isdigit():
        return int(raw)
    total = 0
    prev = 0
    for ch in reversed(raw.upper()):
        val = _ROMAN_MAP.get(ch, 0)
        if val == 0:
            return fallback
        if val < prev:
            total -= val
        else:
            total += val
            prev = val
    return total if total > 0 else fallback


@dataclass(frozen=True)
class ParsedBookChapter:
    """Single parsed chapter with inclusive page range and extracted text."""

    chapter_number: int
    chapter_title: str
    section_heading: str | None
    page_from: int | None
    page_to: int | None
    text: str


def parse_book_chapters(raw_text: str) -> list[ParsedBookChapter]:
    """Split book text into chapters while preserving [Page N] boundaries."""
    cleaned = raw_text.strip()
    if not cleaned:
        return []

    chapters: list[ParsedBookChapter] = []
    current_page: int | None = None
    cur_num = 1
    cur_title = "Full Text"
    cur_subheading: str | None = None
    cur_pages: list[int] = []
    cur_lines: list[str] = []
    chapter_seen = False

    def flush_chapter() -> None:
        nonlocal cur_lines, cur_pages
        body = "\n".join(line for line in cur_lines).strip()
        if not body:
            cur_lines = []
            cur_pages = []
            return
        p_from = min(cur_pages) if cur_pages else None
        p_to = max(cur_pages) if cur_pages else None
        chapters.append(
            ParsedBookChapter(
                chapter_number=cur_num,
                chapter_title=cur_title[:480],
                section_heading=cur_subheading[:480] if cur_subheading else None,
                page_from=p_from,
                page_to=p_to,
                text=body,
            )
        )
        cur_lines = []
        cur_pages = []

    for line in cleaned.splitlines():
        stripped = line.strip()
        page_m = _PAGE_RE.match(stripped)
        if page_m:
            current_page = int(page_m.group(1))
            if current_page is not None:
                cur_pages.append(current_page)
            continue

        chap_m = _CHAPTER_RE.match(stripped)
        if chap_m:
            if chapter_seen or cur_lines:
                flush_chapter()
            chapter_seen = True
            next_num = _parse_chapter_number(chap_m.group(1), len(chapters) + 1)
            cur_num = next_num
            cur_title = (chap_m.group(2) or f"Chapter {next_num}").strip()
            cur_subheading = None
            if current_page is not None:
                cur_pages.append(current_page)
            continue

        if current_page is not None and (not cur_pages or cur_pages[-1] != current_page):
            cur_pages.append(current_page)

        if cur_subheading is None and stripped and _SUBHEADING_RE.match(stripped) and not cur_lines:
            cur_subheading = stripped
            continue

        cur_lines.append(line)

    flush_chapter()
    return chapters
