"""Structured parser for Indian Constitution and Central/State statutory texts."""

import re
from dataclasses import dataclass, field

from app.legal.models import ActKind, ProvisionKind

_PAGE_MARKER_RE = re.compile(r"^\[Page\s+\d+(?:\s+·\s+OCR)?\]$", re.IGNORECASE)
_PART_RE = re.compile(r"^PART\s+([IVXLCDM]+|[0-9]+[A-Z]?)\b(?:\s*[—:\-–]\s*(.*))?$", re.IGNORECASE)
_CHAPTER_RE = re.compile(
    r"^CHAPTER\s+([IVXLCDM]+|[0-9]+[A-Z]?)\b(?:\s*[—:\-–]\s*(.*))?$", re.IGNORECASE
)
_ARTICLE_RE = re.compile(
    r"^Article\s+(\d+[A-Z]?)\s*(?:[.:—\-–]\s*(.+?))?$",
    re.IGNORECASE,
)
_SECTION_EXPLICIT_RE = re.compile(
    r"^Section\s+(\d+[A-Z]?)\s*(?:[.:—\-–]\s*(.+?))?$",
    re.IGNORECASE,
)
_INDIACODE_ITEM_RE = re.compile(r"^(\d+[A-Z]?)\.\s+([^.—\n]{2,180}?)\.\s*[—\-–]\s*(.*)$")
_SUB_NODE_RE = re.compile(
    r"^(Proviso|Provided that|Explanation(?:\s+\d+)?|"
    r"Illustration(?:\s+[a-z0-9]+)?)\s*[.:—\-–]?\s*(.*)$",
    re.IGNORECASE,
)


@dataclass
class ParsedProvision:
    """Structured constitutional or statutory unit extracted from text."""

    kind: ProvisionKind
    number: str
    heading: str
    text: str
    sort_order: int
    parent_key: str | None = None
    children: list["ParsedProvision"] = field(default_factory=list)


@dataclass
class ParseResult:
    """Parser output including structural validation warnings."""

    provisions: list[ParsedProvision]
    warnings: list[str]


def _numeric_prefix(number: str) -> int | None:
    match = re.match(r"^(\d+)", number)
    return int(match.group(1)) if match else None


def parse_legal_structure(raw_text: str, kind: ActKind) -> ParseResult:
    """Parse Constitution Articles or Act Sections/Chapters/Explanations from text."""
    warnings: list[str] = []
    provisions: list[ParsedProvision] = []

    current_container_key: str | None = None
    current_leaf: ParsedProvision | None = None
    leaf_lines: list[str] = []
    sort_counter = 0

    default_leaf_kind = (
        ProvisionKind.ARTICLE if kind == ActKind.CONSTITUTION else ProvisionKind.SECTION
    )
    seen_leaf_numbers: set[str] = set()
    last_numeric_order = 0

    def flush_leaf() -> None:
        nonlocal current_leaf, leaf_lines
        if current_leaf is not None:
            current_leaf.text = "\n".join(leaf_lines).strip()
            if not current_leaf.text:
                warnings.append(f"empty_provision_text:{current_leaf.number}")
            current_leaf = None
            leaf_lines = []

    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line or _PAGE_MARKER_RE.match(line):
            continue

        part_match = _PART_RE.match(line)
        if part_match:
            flush_leaf()
            sort_counter += 1
            num = part_match.group(1).upper()
            heading = (part_match.group(2) or f"Part {num}").strip()
            node = ParsedProvision(
                kind=ProvisionKind.PART,
                number=num,
                heading=heading,
                text=line,
                sort_order=sort_counter,
            )
            provisions.append(node)
            current_container_key = f"part:{num}"
            continue

        chap_match = _CHAPTER_RE.match(line)
        if chap_match:
            flush_leaf()
            sort_counter += 1
            num = chap_match.group(1).upper()
            heading = (chap_match.group(2) or f"Chapter {num}").strip()
            node = ParsedProvision(
                kind=ProvisionKind.CHAPTER,
                number=num,
                heading=heading,
                text=line,
                sort_order=sort_counter,
                parent_key=current_container_key,
            )
            provisions.append(node)
            current_container_key = f"chapter:{num}"
            continue

        art_match = _ARTICLE_RE.match(line)
        sec_match = _SECTION_EXPLICIT_RE.match(line)
        ic_match = _INDIACODE_ITEM_RE.match(line)

        if art_match or sec_match or ic_match:
            flush_leaf()
            sort_counter += 1
            if art_match:
                leaf_kind = ProvisionKind.ARTICLE
                num = art_match.group(1).upper()
                heading_part = (art_match.group(2) or "").strip()
                heading = heading_part or f"Article {num}"
                initial_body = ""
                if ".—" in heading:
                    h_split, body_rest = heading.split(".—", 1)
                    heading = h_split.strip()
                    initial_body = body_rest.strip()
            elif sec_match:
                leaf_kind = ProvisionKind.SECTION
                num = sec_match.group(1).upper()
                heading_part = (sec_match.group(2) or "").strip()
                heading = heading_part or f"Section {num}"
                initial_body = ""
                if ".—" in heading:
                    h_split, body_rest = heading.split(".—", 1)
                    heading = h_split.strip()
                    initial_body = body_rest.strip()
            elif ic_match is not None:
                leaf_kind = default_leaf_kind
                num = ic_match.group(1).upper()
                heading = ic_match.group(2).strip()
                initial_body = ic_match.group(3).strip()
            else:
                continue

            if num in seen_leaf_numbers:
                warnings.append(f"duplicate_provision_number:{num}")
            seen_leaf_numbers.add(num)

            num_val = _numeric_prefix(num)
            if num_val is not None:
                if num_val < last_numeric_order:
                    warnings.append(f"unordered_provision_numbers:{num}")
                last_numeric_order = num_val

            current_leaf = ParsedProvision(
                kind=leaf_kind,
                number=num,
                heading=heading[:500],
                text="",
                sort_order=sort_counter,
                parent_key=current_container_key,
            )
            provisions.append(current_leaf)
            if initial_body:
                leaf_lines.append(initial_body)
            continue

        if current_leaf is not None:
            leaf_lines.append(line)
            sub_match = _SUB_NODE_RE.match(line)
            if sub_match:
                label = sub_match.group(1).lower()
                sub_kind = ProvisionKind.EXPLANATION
                if "provis" in label:
                    sub_kind = ProvisionKind.PROVISO
                elif "illustration" in label:
                    sub_kind = ProvisionKind.ILLUSTRATION
                current_leaf.children.append(
                    ParsedProvision(
                        kind=sub_kind,
                        number=f"{current_leaf.number}.{len(current_leaf.children) + 1}",
                        heading=sub_match.group(1).strip().title(),
                        text=line,
                        sort_order=len(current_leaf.children) + 1,
                    )
                )

    flush_leaf()

    if not any(p.kind in (ProvisionKind.ARTICLE, ProvisionKind.SECTION) for p in provisions):
        warnings.append("no_structured_provisions_detected")

    return ParseResult(provisions=provisions, warnings=warnings)
