"""Agent 3: Pencil-Sketch Hand-Drawn Style SVG Flowcharts + Native Vector ReportLab PDF."""

from __future__ import annotations

import hashlib
import io
import math
import random
import textwrap
import xml.sax.saxutils as sax
from datetime import UTC, datetime

import pdfplumber
from reportlab.graphics.shapes import Drawing, Group, Line, Path, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.reports.pdf_generator import register_legal_fonts
from app.workflows.models import (
    Agent1IntakeResult,
    Agent2AnalysisResult,
    FlowchartDiagram,
    FlowchartEdge,
    FlowchartNode,
    WorkflowAnalysisResponse,
)

# Warm hand-drawn sketchpad palette
_PAPER_HEX = "#FCF8EE"
_GRID_HEX = "#EAE2CF"
_GRAPHITE_HEX = "#2B2E34"
_GRAPHITE_SOFT_HEX = "#5A606A"
_TONE_FILLS: dict[str, tuple[str, str]] = {
    "cream": ("#FFFDF7", "#D8CEB8"),
    "amber": ("#FDF0C4", "#D8B454"),
    "sage": ("#DFF1E3", "#7BA886"),
    "sky": ("#DDEBF8", "#6C9AC4"),
    "rose": ("#F9DFDD", "#C97D77"),
    "slate": ("#E8ECF2", "#7C8BA1"),
}

_SVG_W = 920
_SVG_H = 520
_NODE_W = 240
_NODE_H = 148
_COL_XS = (26, 340, 654)
_ROW_YS = (92, 306)


def _seed_int(seed_text: str) -> int:
    return int(hashlib.blake2b(seed_text.encode("utf-8"), digest_size=4).hexdigest(), 16)


def _wobbly_pts(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    *,
    rng: random.Random,
    amp: float = 1.35,
    step: float = 28.0,
) -> list[tuple[float, float]]:
    dx, dy = x2 - x1, y2 - y1
    dist = math.hypot(dx, dy)
    if dist < 1.0:
        return [(x1, y1), (x2, y2)]
    nx, ny = -dy / dist, dx / dist
    n = max(2, int(dist / step))
    pts: list[tuple[float, float]] = []
    for i in range(n + 1):
        t = i / n
        edge_fade = math.sin(t * math.pi)
        offset = rng.uniform(-amp, amp) * (0.35 + 0.65 * edge_fade)
        pts.append((x1 + dx * t + nx * offset, y1 + dy * t + ny * offset))
    return pts


def _pts_to_svg_path(pts: list[tuple[float, float]]) -> str:
    if not pts:
        return ""
    parts = [f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"]
    for x, y in pts[1:]:
        parts.append(f"L {x:.1f} {y:.1f}")
    return " ".join(parts)


def _seeded_rng(seed_text: str) -> random.Random:
    return random.Random(_seed_int(seed_text))  # noqa: S311 - visual pencil jitter only


def _wobbly_rect_svg_paths(x: float, y: float, w: float, h: float, seed: str) -> tuple[str, str]:
    rng = _seeded_rng(seed)
    edges = [
        (x, y, x + w, y),
        (x + w, y, x + w, y + h),
        (x + w, y + h, x, y + h),
        (x, y + h, x, y),
    ]
    p1_parts = [_pts_to_svg_path(_wobbly_pts(*e, rng=rng, amp=1.35)) for e in edges]
    p2_parts = [
        _pts_to_svg_path(
            _wobbly_pts(
                e[0] + rng.uniform(-0.8, 0.8),
                e[1] + rng.uniform(-0.8, 0.8),
                e[2] + rng.uniform(-0.8, 0.8),
                e[3] + rng.uniform(-0.8, 0.8),
                rng=rng,
                amp=1.6,
            )
        )
        for e in edges
    ]
    return " ".join(p1_parts), " ".join(p2_parts)


def _node_rect(node: FlowchartNode) -> tuple[float, float, float, float]:
    col = max(0, min(2, node.col))
    row = max(0, min(1, node.row))
    return float(_COL_XS[col]), float(_ROW_YS[row]), float(_NODE_W), float(_NODE_H)


def _edge_endpoints(src: FlowchartNode, dst: FlowchartNode) -> tuple[float, float, float, float]:
    sx, sy, sw, sh = _node_rect(src)
    dx, dy, dw, dh = _node_rect(dst)
    if src.row == dst.row:
        if dst.col > src.col:
            return sx + sw + 2, sy + sh / 2, dx - 3, dy + dh / 2
        return sx - 2, sy + sh / 2, dx + dw + 3, dy + dh / 2
    if dst.row > src.row:
        return sx + sw / 2, sy + sh + 2, dx + dw / 2, dy - 3
    return sx + sw / 2, sy - 2, dx + dw / 2, dy + dh + 3


def _esc(raw: str) -> str:
    return sax.escape(raw, {'"': "&quot;"})


def _render_sketch_svg(
    title: str, subtitle: str, nodes: list[FlowchartNode], edges: list[FlowchartEdge]
) -> str:
    """Render a crisp, warm hand-drawn pencil-sketch SVG flowchart with zero clipping."""
    out: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_SVG_W} {_SVG_H}" '
        f'width="100%" height="auto" role="img" aria-label="{_esc(title)}" '
        "style=\"font-family: 'Segoe Print', 'Comic Sans MS', 'Bradley Hand', Georgia, serif;\">",
        f'<rect x="0" y="0" width="{_SVG_W}" height="{_SVG_H}" rx="14" fill="{_PAPER_HEX}" stroke="{_GRAPHITE_HEX}" stroke-width="1.6" stroke-dasharray="10,2,6,2"/>',
    ]

    # Subtle pencil graph paper grid
    for gx in range(30, _SVG_W, 32):
        out.append(
            f'<line x1="{gx}" y1="12" x2="{gx}" y2="{_SVG_H - 12}" stroke="{_GRID_HEX}" stroke-width="0.7"/>'
        )
    for gy in range(28, _SVG_H, 32):
        out.append(
            f'<line x1="12" y1="{gy}" x2="{_SVG_W - 12}" y2="{gy}" stroke="{_GRID_HEX}" stroke-width="0.7"/>'
        )

    # Handwritten title header
    out.append(
        f'<text x="34" y="40" font-size="20" font-weight="700" fill="{_GRAPHITE_HEX}">{_esc(title)}</text>'
    )
    out.append(
        f'<text x="34" y="61" font-size="11.5" fill="{_GRAPHITE_SOFT_HEX}">{_esc(subtitle)}</text>'
    )
    rng_hdr = _seeded_rng(title)
    hdr_line = _pts_to_svg_path(_wobbly_pts(32, 70, _SVG_W - 34, 70, rng=rng_hdr, amp=0.9))
    out.append(
        f'<path d="{hdr_line}" fill="none" stroke="{_GRAPHITE_SOFT_HEX}" stroke-width="1.1"/>'
    )

    node_map = {n.id: n for n in nodes}

    # Draw edges first so arrowheads stay clean outside nodes
    for ed in edges:
        src = node_map.get(ed.source)
        dst = node_map.get(ed.target)
        if not src or not dst:
            continue
        x1, y1, x2, y2 = _edge_endpoints(src, dst)
        rng = _seeded_rng(f"{ed.source}->{ed.target}")
        pts = _wobbly_pts(x1, y1, x2, y2, rng=rng, amp=1.2)
        out.append(
            f'<path d="{_pts_to_svg_path(pts)}" fill="none" stroke="{_GRAPHITE_HEX}" stroke-width="1.8" stroke-linecap="round"/>'
        )
        ang = math.atan2(y2 - y1, x2 - x1)
        ah = 9.0
        lx = x2 - ah * math.cos(ang - 0.5)
        ly = y2 - ah * math.sin(ang - 0.5)
        rx = x2 - ah * math.cos(ang + 0.5)
        ry = y2 - ah * math.sin(ang + 0.5)
        out.append(
            f'<path d="M {lx:.1f} {ly:.1f} L {x2:.1f} {y2:.1f} L {rx:.1f} {ry:.1f}" '
            f'fill="none" stroke="{_GRAPHITE_HEX}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
        )
        if ed.label:
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2 - 11
            bw = max(48, len(ed.label) * 5.8 + 12)
            out.append(
                f'<rect x="{mx - bw / 2:.1f}" y="{my - 10:.1f}" width="{bw:.1f}" height="15" rx="4" fill="{_PAPER_HEX}" stroke="{_GRID_HEX}" stroke-width="0.9"/>'
            )
            out.append(
                f'<text x="{mx:.1f}" y="{my + 1:.1f}" text-anchor="middle" font-size="9.0" font-weight="600" fill="{_GRAPHITE_SOFT_HEX}">{_esc(ed.label)}</text>'
            )

    # Draw pencil-sketch node cards
    for nd in nodes:
        x, y, w, h = _node_rect(nd)
        fill, accent = _TONE_FILLS.get(nd.tone, _TONE_FILLS["cream"])

        # Hand-sketched diagonal hatch shadow underneath
        for sx in range(int(x + 8), int(x + w + 5), 9):
            out.append(
                f'<line x1="{sx}" y1="{y + h + 1}" x2="{sx - 5}" y2="{y + h + 7}" stroke="#CFC5AE" stroke-width="1.0"/>'
            )

        # Organic filled card & highlighter top strip
        out.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="8" fill="{fill}"/>'
        )
        out.append(
            f'<rect x="{x + 3:.1f}" y="{y + 3:.1f}" width="{w - 6:.1f}" height="28" rx="5" fill="{accent}" fill-opacity="0.28"/>'
        )

        p1, p2 = _wobbly_rect_svg_paths(x, y, w, h, nd.id)
        out.append(
            f'<path d="{p1}" fill="none" stroke="{_GRAPHITE_HEX}" stroke-width="1.65" stroke-linejoin="round" stroke-linecap="round"/>'
        )
        out.append(
            f'<path d="{p2}" fill="none" stroke="{_GRAPHITE_SOFT_HEX}" stroke-width="0.7" stroke-opacity="0.6" stroke-linejoin="round"/>'
        )

        title_short = _compact(nd.title, 34).rstrip(".")
        out.append(
            f'<text x="{x + 12:.1f}" y="{y + 22:.1f}" font-size="12" font-weight="700" fill="{_GRAPHITE_HEX}">{_esc(title_short)}</text>'
        )

        wrapped = _wrap_node_lines(nd.body, width=33, max_lines=6)
        for li, line in enumerate(wrapped):
            out.append(
                f'<text x="{x + 12:.1f}" y="{y + 48 + li * 16:.1f}" font-size="10.5" fill="#22252A">{_esc(line)}</text>'
            )

    out.append(
        f'<text x="{_SVG_W - 30}" y="{_SVG_H - 16}" text-anchor="end" font-size="9.5" fill="{_GRAPHITE_SOFT_HEX}">'
        "BharatLaw AI Sketch Flowchart · Research Aid Only · Zero Fabricated Win %</text>"
    )
    out.append("</svg>")
    return "\n".join(out)


def _compact(text: str, limit: int = 165) -> str:
    """Shorten text cleanly to complete sentence or word boundary with ZERO '...' ellipsis."""
    clean = " ".join(text.split()).strip()
    if not clean:
        return ""
    if len(clean) <= limit:
        return clean if clean[-1] in ".!?" else clean.rstrip(" ,;:-") + "."
    # Prefer ending on a sentence boundary inside limit
    sent_end = max(
        clean.rfind(". ", 40, limit), clean.rfind("? ", 40, limit), clean.rfind("! ", 40, limit)
    )
    if sent_end >= 40:
        return clean[: sent_end + 1].strip()
    # Else stop at clean clause/word boundary and terminate with a period
    cut_pos = max(clean.rfind("; ", 40, limit), clean.rfind(", ", 55, limit))
    if cut_pos >= 55:
        return clean[:cut_pos].rstrip(" ,;:-") + "."
    word_cut = clean[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return word_cut + "."


def _wrap_node_lines(body: str, width: int = 33, max_lines: int = 6) -> list[str]:
    """Wrap node body without slicing words mid-way."""
    lines = textwrap.wrap(body, width=width, break_long_words=False, break_on_hyphens=False)
    if len(lines) <= max_lines:
        return lines
    kept = lines[:max_lines]
    # Trim cleanly at the last full sentence/word so it reads completely
    joined = " ".join(kept)
    if joined and joined[-1] not in ".!?":
        end_p = joined.rfind(". ")
        if end_p > 35:
            return textwrap.wrap(joined[: end_p + 1], width=width, break_long_words=False)[
                :max_lines
            ]
        kept[-1] = kept[-1].rstrip(" ,;:-") + "."
    return kept


def _make_diagram(
    did: str, title: str, subtitle: str, nodes: list[FlowchartNode], edges: list[FlowchartEdge]
) -> FlowchartDiagram:
    return FlowchartDiagram(
        id=did,
        title=title,
        subtitle=subtitle,
        nodes=nodes,
        edges=edges,
        svg=_render_sketch_svg(title, subtitle, nodes, edges),
    )


def build_agent3_flowcharts(
    intake: Agent1IntakeResult, analysis: Agent2AnalysisResult
) -> list[FlowchartDiagram]:
    """Dynamically generate 3 to 5 complete-sentence pencil-sketch flowcharts matched to the case."""
    regime_badge = (
        "BNS / BNSS / BSA 2023"
        if intake.criminal_regime == "BNS_BNSS_BSA_2023"
        else (
            "IPC / CrPC / IEA 1872"
            if intake.criminal_regime == "IPC_CRPC_IEA_1872"
            else "Indian Civil & Const. Law"
        )
    )
    date_lbl = intake.incident_date.strftime("%d %b %Y") if intake.incident_date else "Date needed"
    all_cases = (
        analysis.similar_cases_favourable
        + analysis.similar_cases_unfavourable
        + analysis.similar_cases_mixed
    )
    issues_low = " ".join(intake.detected_issues).lower()
    has_arrest = any(
        k in issues_low for k in ("arrest", "article 22", "warrant", "custody", "bail")
    )
    has_ev = any(
        k in issues_low
        for k in ("evidence", "cctv", "electronic", "disclosure", "recovery", "cheque", "invoice")
    )
    has_hurt = any(
        k in issues_low for k in ("house-breaking", "grievous hurt", "murder", "theft", "robbery")
    )
    has_cheque = "cheque" in issues_low or "138" in issues_low

    charts: list[FlowchartDiagram] = []

    # 1. Case Overview & Winning Path (ALWAYS)
    subst_line = (
        "Audit house-breaking, hurt, grievous hurt, and attempt-to-murder ingredients."
        if has_hurt
        else (
            "Check NI Act §138 cheque timeline, debt enforceability, and cheating ingredients."
            if has_cheque
            else "Verify every required statutory element against the actual case record."
        )
    )
    n1 = [
        FlowchartNode(
            id="c1_n1",
            title="1. Facts & Law Cutoff",
            body=f"Incident: {date_lbl}. Law applied: {regime_badge}. Total issues: {len(intake.detected_issues)}.",
            tone="amber",
            col=0,
            row=0,
        ),
        FlowchartNode(
            id="c1_n2", title="2. Core Legal Issues", body=subst_line, tone="sage", col=1, row=0
        ),
        FlowchartNode(
            id="c1_n3",
            title="3. Laws Verified",
            body=f"Matched {len(analysis.citations)} approved extracts across Acts, Constitution, and SC rulings.",
            tone="sky",
            col=2,
            row=0,
        ),
        FlowchartNode(
            id="c1_n6",
            title="6. Final Check",
            body="Licensed advocate verifies official India Code and e-SCR PDFs before filing.",
            tone="slate",
            col=0,
            row=1,
        ),
        FlowchartNode(
            id="c1_n5",
            title="5. Winning Strategy",
            body="Combine procedural safeguards, evidence limits, and precedent lessons lawfully.",
            tone="cream",
            col=1,
            row=1,
        ),
        FlowchartNode(
            id="c1_n4",
            title="4. Case Strength",
            body=f"Label: {analysis.qualitative_strength.replace('_', ' ').title()}. No fake win %.",
            tone="rose",
            col=2,
            row=1,
        ),
    ]
    e1 = [
        FlowchartEdge(source="c1_n1", target="c1_n2", label="Cutoff"),
        FlowchartEdge(source="c1_n2", target="c1_n3", label="Match"),
        FlowchartEdge(source="c1_n3", target="c1_n4", label="Assess"),
        FlowchartEdge(source="c1_n4", target="c1_n5", label="Plan"),
        FlowchartEdge(source="c1_n5", target="c1_n6", label="Verify"),
    ]
    charts.append(
        _make_diagram(
            "case_overview_sketch",
            "1. Case Overview & Winning Path",
            f"{regime_badge} · {len(analysis.citations)} Verified Source Extract(s)",
            n1,
            e1,
        )
    )

    # 2. Arrest, Custody & Constitutional Rights Check (Dynamic!)
    if has_arrest:
        n2 = [
            FlowchartNode(
                id="c2_n1",
                title="1. Arrest Trigger",
                body="Check FIR, CCTV, or complaint giving reasonable suspicion for a cognizable act.",
                tone="amber",
                col=0,
                row=0,
            ),
            FlowchartNode(
                id="c2_n2",
                title="2. BNSS Arrest Test",
                body="Test whether warrantless arrest complied with BNSS statutory necessity rules.",
                tone="sky",
                col=1,
                row=0,
            ),
            FlowchartNode(
                id="c2_n3",
                title="3. Art. 22(1) Grounds",
                body="Were clear written grounds of arrest served so the accused understood them?",
                tone="sage",
                col=2,
                row=0,
            ),
            FlowchartNode(
                id="c2_n6",
                title="6. Police Burden",
                body="Supreme Court holds the agency must prove compliance, not the accused.",
                tone="sage",
                col=0,
                row=1,
            ),
            FlowchartNode(
                id="c2_n5",
                title="5. Bail / Quash Path",
                body="If grounds were missing, arrest and remand are challenged immediately.",
                tone="cream",
                col=1,
                row=1,
            ),
            FlowchartNode(
                id="c2_n4",
                title="4. 24-Hr Magistrate",
                body="Magistrate must check Article 22(1) compliance before ordering remand.",
                tone="rose",
                col=2,
                row=1,
            ),
        ]
        e2 = [
            FlowchartEdge(source="c2_n1", target="c2_n2", label="Power"),
            FlowchartEdge(source="c2_n2", target="c2_n3", label="Rights"),
            FlowchartEdge(source="c2_n3", target="c2_n4", label="Remand"),
            FlowchartEdge(source="c2_n4", target="c2_n5", label="Remedy"),
            FlowchartEdge(source="c2_n5", target="c2_n6", label="Burden"),
        ]
        charts.append(
            _make_diagram(
                "arrest_rights_sketch",
                "2. Arrest, Custody & Constitutional Rights Check",
                "Article 22(1) & BNSS 2023 Safeguards · Key Defence Leverage",
                n2,
                e2,
            )
        )

    # 3. Evidence, Recovery & Admissibility Check (Dynamic!)
    if has_ev:
        n3_item2 = (
            "Require original DVR/NVR, hash value, and BSA Section 63 certificate."
            if not has_cheque
            else "Require raw email headers, PDF invoice source, and BSA §63 certificate."
        )
        n3_item3 = (
            "Exclude confession narrative; limit proof only to discovered physical fact."
            if has_hurt
            else "Check bank return memo, 30-day statutory notice, and postal receipt."
        )
        n3_item4 = (
            "Verify MLC, skull CT scan, panch witnesses, and FSL weapon linkage."
            if has_hurt
            else "Verify pre-dispute emails, ledger balance, and cheque signatory role."
        )
        n3 = [
            FlowchartNode(
                id="c3_n1",
                title="1. Raw Exhibit",
                body="List every CCTV clip, weapon, cheque, invoice, or chat relied upon.",
                tone="slate",
                col=0,
                row=0,
            ),
            FlowchartNode(
                id="c3_n2", title="2. Digital Auth", body=n3_item2, tone="sky", col=1, row=0
            ),
            FlowchartNode(
                id="c3_n3", title="3. Legal Limit", body=n3_item3, tone="amber", col=2, row=0
            ),
            FlowchartNode(
                id="c3_n6",
                title="6. Trial Value",
                body="Weak or uncertified records reduce prosecution weight lawfully at trial.",
                tone="sage",
                col=0,
                row=1,
            ),
            FlowchartNode(
                id="c3_n5",
                title="5. Defence Audit",
                body="Flag missing seals, broken chain of custody, or interested witnesses.",
                tone="cream",
                col=1,
                row=1,
            ),
            FlowchartNode(
                id="c3_n4", title="4. Corroboration", body=n3_item4, tone="rose", col=2, row=1
            ),
        ]
        e3 = [
            FlowchartEdge(source="c3_n1", target="c3_n2", label="Certify"),
            FlowchartEdge(source="c3_n2", target="c3_n3", label="Filter"),
            FlowchartEdge(source="c3_n3", target="c3_n4", label="Verify"),
            FlowchartEdge(source="c3_n4", target="c3_n5", label="Audit"),
            FlowchartEdge(source="c3_n5", target="c3_n6", label="Impact"),
        ]
        charts.append(
            _make_diagram(
                "evidence_admissibility_sketch",
                "3. Evidence, Recovery & Admissibility Check",
                "BSA 2023 Authentication · Forensic & Documentary Proof Chain",
                n3,
                e3,
            )
        )

    # 4. How Similar Supreme Court Cases Were Decided (Dynamic when judgments matched!)
    if all_cases:
        c_first = all_cases[0]
        c_second = all_cases[1] if len(all_cases) > 1 else None
        n4 = [
            FlowchartNode(
                id="c4_n1",
                title="SC Case 1",
                body=_compact(
                    f"{c_first.case_title or c_first.title}. {c_first.neutral_citation or ''}", 135
                ),
                tone="sage",
                col=0,
                row=0,
            ),
            FlowchartNode(
                id="c4_n2",
                title="Issue Raised",
                body=_compact(
                    c_first.issue_summary
                    or c_first.outcome_label
                    or "Constitutional or statutory issue examined.",
                    135,
                ),
                tone="sky",
                col=1,
                row=0,
            ),
            FlowchartNode(
                id="c4_n3",
                title="How Decided",
                body=_compact(
                    c_first.outcome_label
                    or c_first.how_decided
                    or "See full reasoning in Section 5.",
                    135,
                ),
                tone="amber",
                col=2,
                row=0,
            ),
            FlowchartNode(
                id="c4_n6",
                title="Apply To Case",
                body=_compact(
                    c_first.lesson_for_this_case
                    or "Cite verified holding after reading full e-SCR PDF.",
                    135,
                ),
                tone="sage",
                col=0,
                row=1,
            ),
            FlowchartNode(
                id="c4_n5",
                title="SC Case 2 Lesson" if c_second else "Check Opposing View",
                body=_compact(
                    c_second.lesson_for_this_case
                    if (c_second and c_second.lesson_for_this_case)
                    else "Compare facts carefully before relying on any precedent.",
                    135,
                ),
                tone="cream",
                col=1,
                row=1,
            ),
            FlowchartNode(
                id="c4_n4",
                title="SC Case 2" if c_second else "Official PDF Check",
                body=_compact(
                    f"{c_second.case_title or c_second.title}. {c_second.outcome_label or ''}"
                    if c_second
                    else "Download official e-SCR judgment PDF to confirm final order.",
                    135,
                ),
                tone="rose",
                col=2,
                row=1,
            ),
        ]
        e4 = [
            FlowchartEdge(source="c4_n1", target="c4_n2", label="Issue"),
            FlowchartEdge(source="c4_n2", target="c4_n3", label="Ruling"),
            FlowchartEdge(source="c4_n3", target="c4_n4", label="Compare"),
            FlowchartEdge(source="c4_n4", target="c4_n5", label="Takeaway"),
            FlowchartEdge(source="c4_n5", target="c4_n6", label="Strategy"),
        ]
        charts.append(
            _make_diagram(
                "precedents_explained_sketch",
                f"{len(charts) + 1}. How Similar Supreme Court Cases Were Decided",
                "Real Retrieved Precedents · Reasoning -> Outcome -> Your Lesson",
                n4,
                e4,
            )
        )

    # 5. Documents, Reports & Action Roadmap (ALWAYS)
    n5 = [
        FlowchartNode(
            id="c5_n1",
            title="1. Missing Records",
            body=f"Currently {len(intake.missing_facts)} critical record(s) need certified copies or verification.",
            tone="rose",
            col=0,
            row=0,
        ),
        FlowchartNode(
            id="c5_n2",
            title="2. Docs Checklist",
            body=f"Collect all {len(analysis.required_documents)} items listed in Section 4 before drafting.",
            tone="slate",
            col=1,
            row=0,
        ),
        FlowchartNode(
            id="c5_n3",
            title="3. Reports & Books",
            body=f"{len(analysis.reference_reports)} public report(s) linked. Licensed books: {len(analysis.licensed_book_chapters)}.",
            tone="amber",
            col=2,
            row=0,
        ),
        FlowchartNode(
            id="c5_n6",
            title="6. Filing Readiness",
            body="Final review with counsel: exact dates, forum, limitation, and relief sought.",
            tone="sage",
            col=0,
            row=1,
        ),
        FlowchartNode(
            id="c5_n5",
            title="5. Hearing Prep",
            body="Draft chronology, primary submissions, and answers to opponent's points.",
            tone="sky",
            col=1,
            row=1,
        ),
        FlowchartNode(
            id="c5_n4",
            title="4. Opposing Risks",
            body="Anticipate injury, recovery, digital records, or timeline objections early.",
            tone="cream",
            col=2,
            row=1,
        ),
    ]
    e5 = [
        FlowchartEdge(source="c5_n1", target="c5_n2", label="Collect"),
        FlowchartEdge(source="c5_n2", target="c5_n3", label="Support"),
        FlowchartEdge(source="c5_n3", target="c5_n4", label="Test"),
        FlowchartEdge(source="c5_n4", target="c5_n5", label="Draft"),
        FlowchartEdge(source="c5_n5", target="c5_n6", label="Ready"),
    ]
    charts.append(
        _make_diagram(
            "docs_action_roadmap_sketch",
            f"{len(charts) + 1}. Documents, Reports & Final Action Roadmap",
            "Evidence Collection -> Risk Check -> Court Filing Readiness",
            n5,
            e5,
        )
    )
    return charts


def _rl_wobbly_polyline(
    pts: list[tuple[float, float]], *, stroke_color: colors.Color, width: float = 1.15
) -> Path:
    p = Path(
        fillColor=None,
        strokeColor=stroke_color,
        strokeWidth=width,
        strokeLineCap=1,
        strokeLineJoin=1,
    )
    p.moveTo(pts[0][0], pts[0][1])
    for x, y in pts[1:]:
        p.lineTo(x, y)
    return p


def build_sketch_drawing_rl(diagram: FlowchartDiagram, target_w: float, target_h: float) -> Drawing:
    """Render identical pencil-sketch flowchart natively as crisp ReportLab vector graphics."""
    scale = min(target_w / _SVG_W, target_h / _SVG_H)
    dw = _SVG_W * scale
    dh = _SVG_H * scale
    drawing = Drawing(dw, dh)
    grp = Group()
    grp.transform = (scale, 0, 0, scale, 0, 0)

    def _y(svg_y: float) -> float:
        return _SVG_H - svg_y

    paper = colors.HexColor(_PAPER_HEX)
    grid = colors.HexColor(_GRID_HEX)
    graphite = colors.HexColor(_GRAPHITE_HEX)
    soft = colors.HexColor(_GRAPHITE_SOFT_HEX)

    grp.add(
        Rect(
            0,
            0,
            _SVG_W,
            _SVG_H,
            rx=12,
            ry=12,
            fillColor=paper,
            strokeColor=graphite,
            strokeWidth=1.4,
        )
    )
    for gx in range(30, _SVG_W, 32):
        grp.add(Line(gx, 12, gx, _SVG_H - 12, strokeColor=grid, strokeWidth=0.6))
    for gy in range(28, _SVG_H, 32):
        grp.add(Line(12, _y(gy), _SVG_W - 12, _y(gy), strokeColor=grid, strokeWidth=0.6))

    grp.add(
        String(
            32, _y(40), diagram.title, fontName="Helvetica-Bold", fontSize=17, fillColor=graphite
        )
    )
    grp.add(
        String(
            32,
            _y(60),
            diagram.subtitle,
            fontName="Helvetica-Oblique",
            fontSize=10.5,
            fillColor=soft,
        )
    )
    rng_h = _seeded_rng(diagram.title)
    grp.add(
        _rl_wobbly_polyline(
            [(px, _y(py)) for px, py in _wobbly_pts(32, 70, _SVG_W - 34, 70, rng=rng_h, amp=0.9)],
            stroke_color=soft,
            width=1.0,
        )
    )

    node_map = {n.id: n for n in diagram.nodes}
    for ed in diagram.edges:
        src = node_map.get(ed.source)
        dst = node_map.get(ed.target)
        if not src or not dst:
            continue
        x1, y1, x2, y2 = _edge_endpoints(src, dst)
        rng = _seeded_rng(f"{ed.source}->{ed.target}")
        pts = [(px, _y(py)) for px, py in _wobbly_pts(x1, y1, x2, y2, rng=rng, amp=1.15)]
        grp.add(_rl_wobbly_polyline(pts, stroke_color=graphite, width=1.6))
        ang = math.atan2(y2 - y1, x2 - x1)
        ah = 9.0
        lx, ly = x2 - ah * math.cos(ang - 0.5), y2 - ah * math.sin(ang - 0.5)
        rx, ry = x2 - ah * math.cos(ang + 0.5), y2 - ah * math.sin(ang + 0.5)
        grp.add(
            Polygon(
                points=[lx, _y(ly), x2, _y(y2), rx, _y(ry)],
                fillColor=graphite,
                strokeColor=graphite,
                strokeWidth=0.6,
            )
        )
        if ed.label:
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2 - 11
            bw = max(48, len(ed.label) * 5.6 + 10)
            grp.add(
                Rect(
                    mx - bw / 2,
                    _y(my + 5),
                    bw,
                    14,
                    rx=3,
                    ry=3,
                    fillColor=paper,
                    strokeColor=grid,
                    strokeWidth=0.8,
                )
            )
            grp.add(
                String(
                    mx,
                    _y(my + 1),
                    ed.label,
                    textAnchor="middle",
                    fontName="Helvetica-Bold",
                    fontSize=7.8,
                    fillColor=soft,
                )
            )

    for nd in diagram.nodes:
        x, y, w, h = _node_rect(nd)
        fill_hex, acc_hex = _TONE_FILLS.get(nd.tone, _TONE_FILLS["cream"])
        fill_c = colors.HexColor(fill_hex)
        acc_c = colors.HexColor(acc_hex)

        # Diagonal pencil hatch shadow
        for sx in range(int(x + 8), int(x + w + 5), 9):
            grp.add(
                Line(
                    sx,
                    _y(y + h + 1),
                    sx - 5,
                    _y(y + h + 7),
                    strokeColor=colors.HexColor("#CFC5AE"),
                    strokeWidth=0.9,
                )
            )

        grp.add(Rect(x, _y(y + h), w, h, rx=7, ry=7, fillColor=fill_c, strokeColor=None))
        grp.add(
            Rect(
                x + 3,
                _y(y + 30),
                w - 6,
                26,
                rx=4,
                ry=4,
                fillColor=acc_c,
                strokeColor=None,
                fillOpacity=0.26,
            )
        )

        rng = _seeded_rng(nd.id)
        for e in (
            (x, y, x + w, y),
            (x + w, y, x + w, y + h),
            (x + w, y + h, x, y + h),
            (x, y + h, x, y),
        ):
            p1 = [(px, _y(py)) for px, py in _wobbly_pts(*e, rng=rng, amp=1.3)]
            p2 = [
                (px, _y(py))
                for px, py in _wobbly_pts(
                    e[0] + 0.7, e[1] - 0.6, e[2] - 0.6, e[3] + 0.7, rng=rng, amp=1.5
                )
            ]
            grp.add(_rl_wobbly_polyline(p1, stroke_color=graphite, width=1.5))
            grp.add(_rl_wobbly_polyline(p2, stroke_color=soft, width=0.6))

        title_short = _compact(nd.title, 34).rstrip(".")
        grp.add(
            String(
                x + 12,
                _y(y + 22),
                title_short,
                fontName="Helvetica-Bold",
                fontSize=11.5,
                fillColor=graphite,
            )
        )
        for li, line in enumerate(_wrap_node_lines(nd.body, width=33, max_lines=6)):
            grp.add(
                String(
                    x + 12,
                    _y(y + 48 + li * 16),
                    line,
                    fontName="Helvetica",
                    fontSize=9.8,
                    fillColor=colors.HexColor("#22252A"),
                )
            )

    grp.add(
        String(
            _SVG_W - 28,
            _y(_SVG_H - 16),
            "BharatLaw AI Sketch Flowchart · Research Aid Only · Zero Fabricated Win %",
            textAnchor="end",
            fontName="Helvetica-Oblique",
            fontSize=8.8,
            fillColor=soft,
        )
    )
    drawing.add(grp)
    return drawing


def _pdf_footer(canv: canvas.Canvas, doc: SimpleDocTemplate) -> None:
    canv.saveState()
    canv.setStrokeColor(colors.HexColor("#CBD5E1"))
    canv.setLineWidth(0.5)
    canv.line(16 * mm, 15 * mm, A4[0] - 16 * mm, 15 * mm)
    canv.setFont("Helvetica", 7.8)
    canv.setFillColor(colors.HexColor("#486581"))
    canv.drawString(
        16 * mm,
        10.5 * mm,
        "BharatLaw AI · Indian Legal Research & Strategy Brief · Research Aid Only (Not Legal Advice)",
    )
    canv.drawRightString(A4[0] - 16 * mm, 10.5 * mm, f"Page {doc.page}")
    canv.restoreState()


def _friendly_regime(regime: str) -> str:
    return {
        "BNS_BNSS_BSA_2023": "BNS / BNSS / BSA 2023 (post 1 July 2024)",
        "IPC_CRPC_IEA_1872": "IPC 1860 / CrPC 1973 / IEA 1872 (pre 1 July 2024)",
        "UNSPECIFIED_DATE": "Date Required (IPC vs BNS cutoff)",
        "NON_CRIMINAL": "Constitutional / Civil / Commercial Law",
    }.get(regime, regime.replace("_", " "))


def _friendly_domain(domain: str) -> str:
    return {
        "constitution_public": "Constitutional Law",
        "criminal_procedure": "Criminal Law & Procedure",
        "civil_corporate": "Civil & Commercial Law",
        "tax_financial": "Tax & Financial Law",
    }.get(domain, domain.replace("_", " ").title())


def _safe_href(url: str | None, fallback: str = "https://indiacode.gov.in/") -> str:
    candidate = (url or "").strip()
    if candidate.startswith(("https://", "http://")):
        return sax.escape(candidate, {'"': "&quot;"})
    return sax.escape(fallback, {'"': "&quot;"})


def _link_markup(
    url: str | None, label: str = "Official Source", fallback: str = "https://indiacode.gov.in/"
) -> str:
    href = _safe_href(url, fallback)
    return f'<a href="{href}" color="#1D4ED8"><u>{sax.escape(label)}</u></a>'


def _why_provision_matters(heading: str, excerpt: str) -> str:
    hay = f"{heading} {excerpt}".lower()
    if "2025 insc 162" in hay or "vihaan" in hay:
        return "Landmark SC ruling holding grounds of arrest must be communicated effectively under Article 22(1); police carry the burden to prove compliance."
    if "2024 insc 414" in hay or "purkayastha" in hay:
        return "Supreme Court precedent requiring written communication of grounds of arrest/detention."
    if "331" in hay or "house-breaking" in hay or "house-trespass" in hay:
        return "Defines & classifies night house-breaking / lurking house-trespass punishments, cognizability, and bail status."
    if "reasonable suspicion" in hay or "credible information" in hay or "section 35" in hay:
        return "Governs when police may lawfully arrest without a warrant in cognizable offences under BNSS 2023."
    if "sakshya" in hay and ("confession" in hay or "discovery" in hay or "secrecy" in hay):
        return "Restricts admissibility of statements/confessions in police custody strictly to verified legal exceptions and discovered facts."
    if (
        "sakshya" in hay
        or "digital signature" in hay
        or "public documents" in hay
        or "electronic" in hay
    ):
        return "Sets authentication, certification, and documentary proof rules for electronic/CCTV & public records."
    if "114" in hay or "116" in hay or "117" in hay or "118" in hay or "grievous hurt" in hay:
        return "Classifies hurt, grievous hurt, and dangerous-weapon injury offences used to evaluate medical/MLC findings."
    if "138" in hay or "cheque" in hay:
        return "Sets statutory liability and timeline requirements for dishonoured cheques under NI Act 1881."
    if "318" in hay or "cheating" in hay:
        return "Defines ingredients of cheating / dishonest inducement under BNS 2023."
    if "contract" in hay:
        return "Establishes statutory remedies and compensation rules for breach of contract."
    if "attempt" in hay:
        return "Evaluates attempt liability and maximum punishment thresholds."
    return "Primary statutory/judicial authority retrieved directly from the verified legal corpus."


def build_workflow_pdf(payload: WorkflowAnalysisResponse) -> tuple[bytes, str, int]:
    """Render a client-ready Law-Firm Case Research, Winning Strategy & Sketch Flowchart PDF."""
    from reportlab.platypus import KeepTogether

    font_name = register_legal_fonts()
    styles = getSampleStyleSheet()
    navy = colors.HexColor("#0F2942")
    navy_mid = colors.HexColor("#1E3A5F")
    slate = colors.HexColor("#475569")
    border_c = colors.HexColor("#CBD5E1")
    gold_border = colors.HexColor("#D4A12A")
    gold_bg = colors.HexColor("#FFFBEB")
    soft_bg = colors.HexColor("#F8FAFC")
    tint_sage = colors.HexColor("#F0FDF4")
    tint_sky = colors.HexColor("#EFF6FF")
    tint_rose = colors.HexColor("#FEF2F2")

    st_kicker = ParagraphStyle(
        "WKick",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=7.8,
        textColor=colors.HexColor("#B45309"),
        spaceAfter=4,
    )
    st_title = ParagraphStyle(
        "WTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=17.5,
        leading=21.5,
        textColor=navy,
        alignment=0,
        spaceAfter=6,
    )
    st_h = ParagraphStyle(
        "WH",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12.0,
        leading=15,
        textColor=navy,
        spaceBefore=11,
        spaceAfter=5,
    )
    st_sub = ParagraphStyle(
        "WSub",
        parent=styles["Heading3"],
        fontName="Helvetica-Bold",
        fontSize=9.5,
        leading=12.5,
        textColor=navy_mid,
        spaceBefore=4,
        spaceAfter=2,
    )
    st_body = ParagraphStyle(
        "WBody",
        parent=styles["BodyText"],
        fontName=font_name,
        fontSize=8.8,
        leading=12.8,
        textColor=colors.HexColor("#1E293B"),
        spaceAfter=3.5,
    )
    st_small = ParagraphStyle(
        "WSmall",
        parent=st_body,
        fontName=font_name,
        fontSize=8.0,
        leading=11.0,
        textColor=slate,
        spaceAfter=2,
    )
    st_note = ParagraphStyle(
        "WNote",
        parent=styles["Italic"],
        fontName="Helvetica-Oblique",
        fontSize=7.9,
        leading=10.8,
        textColor=colors.HexColor("#78350F"),
        spaceAfter=2,
    )
    st_cell = ParagraphStyle("WCell", parent=st_body, fontSize=8.0, leading=10.8, spaceAfter=0)
    st_cell_b = ParagraphStyle("WCellB", parent=st_cell, fontName="Helvetica-Bold", textColor=navy)
    st_hdr_w = ParagraphStyle(
        "WHdrW", parent=st_cell, fontName="Helvetica-Bold", textColor=colors.white
    )

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=15 * mm,
        bottomMargin=19 * mm,
        title=f"BharatLaw Case Strategy Brief - {payload.intake.title}",
        author="BharatLaw AI",
    )
    content_w = A4[0] - 32 * mm
    story: list[object] = []

    ts = datetime.now(UTC).strftime("%d %b %Y, %H:%M UTC")
    accent_bar = Table([[""]], colWidths=[content_w], rowHeights=[3.5])
    accent_bar.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), navy)]))
    story.append(accent_bar)
    story.append(Spacer(1, 7))
    story.append(
        Paragraph("BHARATLAW AI  ·  CASE RESEARCH, STRATEGY &amp; FLOWCHART BRIEF", st_kicker)
    )
    story.append(Paragraph(sax.escape(payload.intake.title), st_title))

    domains_lbl = ", ".join(_friendly_domain(d) for d in payload.intake.legal_domains)
    inc_lbl = (
        payload.intake.incident_date.strftime("%d %B %Y")
        if payload.intake.incident_date
        else "Not specified"
    )
    strength_lbl = payload.analysis.qualitative_strength.replace("_", " ").title()
    meta_tbl = Table(
        [
            [
                Paragraph("Date of Incident", st_cell_b),
                Paragraph(sax.escape(inc_lbl), st_cell),
                Paragraph("Applicable Law", st_cell_b),
                Paragraph(sax.escape(_friendly_regime(payload.intake.criminal_regime)), st_cell),
            ],
            [
                Paragraph("Area of Law", st_cell_b),
                Paragraph(sax.escape(domains_lbl), st_cell),
                Paragraph("Case Strength", st_cell_b),
                Paragraph(sax.escape(strength_lbl), st_cell),
            ],
            [
                Paragraph("Sources Checked", st_cell_b),
                Paragraph(
                    f"{len(payload.analysis.citations)} verified law / judgment extracts", st_cell
                ),
                Paragraph("Prepared On", st_cell_b),
                Paragraph(sax.escape(ts), st_cell),
            ],
        ],
        colWidths=[29 * mm, 60 * mm, 29 * mm, 60 * mm],
    )
    meta_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), soft_bg),
                ("BACKGROUND", (2, 0), (2, -1), soft_bg),
                ("GRID", (0, 0), (-1, -1), 0.45, border_c),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(meta_tbl)
    story.append(Spacer(1, 6))

    pol_tbl = Table(
        [
            [
                Paragraph(
                    f"<b>Honest Case-Strength Note:</b> {sax.escape(payload.analysis.strength_explanation)} "
                    f"<i>(No numeric '% chance of winning' is fabricated by AI; verify all strategy with a licensed advocate.)</i>",
                    st_note,
                )
            ]
        ],
        colWidths=[content_w],
    )
    pol_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), gold_bg),
                ("BOX", (0, 0), (-1, -1), 0.7, gold_border),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(pol_tbl)

    # 1. Case Overview & Legal Issues
    story.append(Paragraph("1. Case Overview &amp; Key Legal Questions", st_h))
    story.append(Paragraph(sax.escape(payload.intake.cleaned_summary), st_body))
    story.append(
        Paragraph(
            f"<b>Why This Law Applies:</b> {sax.escape(payload.intake.regime_explanation)}",
            st_small,
        )
    )
    if payload.intake.prompt_injection_warning:
        story.append(
            Paragraph(
                "<b>Document Safety Check:</b> An instruction-like line inside the uploaded document was ignored; only factual content was analyzed.",
                st_note,
            )
        )
    for iss in payload.intake.detected_issues:
        story.append(Paragraph(f"&bull;&nbsp; {sax.escape(iss)}", st_body))

    # 2. How to Win / Strengthen the Case — 5-Step Lawful Strategy
    story.append(
        Paragraph("2. How to Win &amp; Strengthen This Case (Step-by-Step Strategy)", st_h)
    )
    story.append(
        Paragraph(
            "Lawful, evidence-driven roadmap covering primary grounds, procedural safeguards, evidence challenges, and trial preparation:",
            st_small,
        )
    )
    for step in payload.analysis.strategy_roadmap:
        bullets = "<br/>".join(f"&bull;&nbsp; {sax.escape(a)}" for a in step.action_steps)
        caution_html = (
            f'<br/><font color="#78350F"><i>Watch out: {sax.escape(step.caution)}</i></font>'
            if step.caution
            else ""
        )
        card = Table(
            [
                [
                    Paragraph(
                        f'<b><font color="#0F2942">{sax.escape(step.phase)} — {sax.escape(step.title)}</font></b><br/>'
                        f'<font size="7.8" color="#475569">{sax.escape(step.legal_basis)}</font><br/>'
                        f"{bullets}{caution_html}",
                        st_cell,
                    )
                ]
            ],
            colWidths=[content_w],
        )
        card.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), soft_bg),
                    ("LINEBEFORE", (0, 0), (0, -1), 2.5, navy_mid),
                    ("BOX", (0, 0), (-1, -1), 0.4, border_c),
                    ("PADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(KeepTogether([card, Spacer(1, 4)]))

    story.append(
        KeepTogether(
            [
                Paragraph("Key Defences &amp; Remedies to Examine", st_sub),
                Paragraph(sax.escape(payload.analysis.defenses_and_remedies), st_body),
            ]
        )
    )

    # 3. Applicable Acts, Sections & Constitutional Provisions (Clean Table + Clickable Links)
    story.append(Paragraph("3. Applicable Acts, Sections &amp; Constitutional Provisions", st_h))
    stat_cits = [c for c in payload.analysis.citations if c.source_type != "judgment"]
    if stat_cits:
        st_rows = [
            [
                Paragraph("Act / Provision", st_hdr_w),
                Paragraph("How It Helps / Verified Extract", st_hdr_w),
                Paragraph("Official Link", st_hdr_w),
            ]
        ]
        for c in stat_cits[:8]:
            why = _why_provision_matters(c.heading_path, c.quoted_text)
            st_rows.append(
                [
                    Paragraph(
                        f"<b>{sax.escape(c.heading_path)}</b><br/><font size='7.2' color='#475569'>{c.authority_level.upper()}</font>",
                        st_cell,
                    ),
                    Paragraph(
                        f"{sax.escape(why)}<br/><i>&ldquo;{sax.escape(c.quoted_text)}&rdquo;</i>",
                        st_cell,
                    ),
                    Paragraph(_link_markup(c.source_url, "Open Source"), st_cell),
                ]
            )
        st_tbl = Table(st_rows, colWidths=[48 * mm, 108 * mm, 22 * mm], repeatRows=1)
        st_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), navy),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, soft_bg]),
                    ("GRID", (0, 0), (-1, -1), 0.4, border_c),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 4.5),
                ]
            )
        )
        story.append(st_tbl)
    else:
        story.append(Paragraph("No statutory provisions retrieved for this query.", st_body))

    # 4. Required Documents Checklist Table
    story.append(Paragraph("4. Documents &amp; Evidence Required to Support the Case", st_h))
    doc_rows = [
        [
            Paragraph("Check", st_hdr_w),
            Paragraph("Required Document / Record", st_hdr_w),
            Paragraph("Status", st_hdr_w),
        ]
    ]
    for item in payload.analysis.required_documents:
        chk_box = Table([[""]], colWidths=[3.8 * mm], rowHeights=[3.8 * mm])
        chk_box.setStyle(
            TableStyle(
                [
                    ("BOX", (0, 0), (-1, -1), 0.75, navy_mid),
                    ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                ]
            )
        )
        doc_rows.append(
            [
                chk_box,
                Paragraph(sax.escape(item), st_cell),
                Paragraph("Collect / Verify", st_small),
            ]
        )
    doc_tbl = Table(doc_rows, colWidths=[15 * mm, 137 * mm, 26 * mm], repeatRows=1)
    doc_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), navy_mid),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, soft_bg]),
                ("GRID", (0, 0), (-1, -1), 0.4, border_c),
                ("ALIGN", (0, 0), (0, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 4.5),
            ]
        )
    )
    story.append(doc_tbl)

    # 5. Similar Cases & Judicial Precedents (Detailed Breakdown: Issue, How Decided, Lesson & Link)
    story.append(
        Paragraph(
            "5. Similar Cases &amp; Court Precedents (How Decided, Lessons &amp; Links)", st_h
        )
    )
    story.append(
        Paragraph(
            "Each precedent below is extracted directly from stored Supreme Court judgment records so you can see the issue raised, how the Court decided it (what won or lost), and the exact takeaway for this case:",
            st_small,
        )
    )
    any_cases = False
    for label, tint, items in (
        ("Favourable / Relief Granted", tint_sage, payload.analysis.similar_cases_favourable),
        ("Adverse / Risk Precedent", tint_rose, payload.analysis.similar_cases_unfavourable),
        ("Key Precedent / Principles", tint_sky, payload.analysis.similar_cases_mixed),
    ):
        for sc in items[:4]:
            any_cases = True
            display_title = sc.case_title or sc.heading_path
            cit_line = " · ".join(x for x in (sc.neutral_citation, sc.decision_date, sc.bench) if x)
            link_html = _link_markup(
                sc.source_url, "Open Official Judgment Archive / e-SCR", "https://scr.sci.gov.in/"
            )
            parts = [
                f"<b><font color='#0F2942'>[{sax.escape(sc.outcome_label or label)}] {sax.escape(display_title)}</font></b>"
            ]
            if cit_line:
                parts.append(
                    f"<font size='7.5' color='#475569'>{sax.escape(cit_line)}</font>  ·  {link_html}"
                )
            else:
                parts.append(link_html)
            if sc.issue_summary:
                parts.append(f"<b>Issue Raised:</b> {sax.escape(sc.issue_summary)}")
            parts.append(
                f"<b>How Decided (Key Reasoning / What Won or Lost):</b> {sax.escape(sc.how_decided or sc.excerpt)}"
            )
            if sc.lesson_for_this_case:
                parts.append(
                    f"<b><font color='#065F46'>{sax.escape(sc.lesson_for_this_case)}</font></b>"
                )
            case_card = Table([[Paragraph("<br/>".join(parts), st_cell)]], colWidths=[content_w])
            case_card.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), tint),
                        ("LINEBEFORE", (0, 0), (0, -1), 2.5, navy_mid),
                        ("BOX", (0, 0), (-1, -1), 0.45, border_c),
                        ("PADDING", (0, 0), (-1, -1), 6.5),
                    ]
                )
            )
            story.append(KeepTogether([case_card, Spacer(1, 5)]))
    if not any_cases:
        story.append(
            Paragraph(
                f"No directly matching judgment was found in the local offline subset yet. Browse official rulings at {_link_markup('https://scr.sci.gov.in/', 'Supreme Court e-SCR')} or {_link_markup('https://registry.opendata.aws/indian-supreme-court-judgments/', 'AWS Open Data SC Archive')}.",
                st_body,
            )
        )

    # 6. Visual Flowcharts Pages (Dynamic 3–5 charts, 2 per A4 page for crisp legibility!)
    if payload.flowcharts:
        for page_start in range(0, len(payload.flowcharts), 2):
            story.append(PageBreak())
            if page_start == 0:
                story.append(
                    Paragraph(
                        f"6. Visual Strategy &amp; Procedure Flowcharts ({len(payload.flowcharts)} Diagrams)",
                        st_h,
                    )
                )
                story.append(
                    Paragraph(
                        "Hand-drawn style diagrams mapping every major issue, safeguard, evidence check, precedent lesson, and action step.",
                        st_small,
                    )
                )
            else:
                story.append(
                    Paragraph(
                        f"6. Visual Strategy Flowcharts (Continued — {page_start + 1} to {min(page_start + 2, len(payload.flowcharts))})",
                        st_sub,
                    )
                )
            for fc in payload.flowcharts[page_start : page_start + 2]:
                story.append(Spacer(1, 4))
                story.append(build_sketch_drawing_rl(fc, target_w=content_w, target_h=112 * mm))
                story.append(Spacer(1, 7))

    # 7. Reference Reports & Legal Books
    story.append(PageBreak())
    story.append(Paragraph("7. Related Reference Reports &amp; Legal Books", st_h))
    if payload.analysis.reference_reports:
        story.append(
            Paragraph("Law Commission of India Reports (Secondary Public-Domain Analysis)", st_sub)
        )
        for rep in payload.analysis.reference_reports:
            story.append(
                KeepTogether(
                    [
                        Paragraph(
                            f"<b>{sax.escape(rep.title)}</b>  ·  {_link_markup(rep.source_url, 'Law Commission Site', 'https://lawcommissionofindia.nic.in/')}<br/>"
                            f"<i>&ldquo;{sax.escape(rep.quoted_text)}&rdquo;</i>",
                            st_body,
                        ),
                        Spacer(1, 2),
                    ]
                )
            )
    else:
        story.append(
            Paragraph(
                f"Browse public-domain reform reports directly at {_link_markup('https://lawcommissionofindia.nic.in/', 'Law Commission of India')}.",
                st_small,
            )
        )

    story.append(
        Paragraph("Legal Books &amp; Commentaries (Licence-Gated Secondary Sources)", st_sub)
    )
    story.append(Paragraph(sax.escape(payload.analysis.book_library_note), st_small))
    for bk in payload.analysis.licensed_book_chapters:
        story.append(
            Paragraph(
                f"&bull;&nbsp; <b>{sax.escape(bk.book_title)}</b> ({sax.escape(bk.edition_label)}) — Ch. {bk.chapter_number}: {sax.escape(bk.chapter_title)} {sax.escape(bk.page_range or '')} [{sax.escape(bk.licence_type)}]",
                st_body,
            )
        )

    # 8. Verified Sources & Links Appendix
    story.append(Spacer(1, 8))
    story.append(Paragraph("8. Source Links &amp; Verification Appendix", st_h))
    if payload.analysis.citations:
        app_rows = [
            [
                Paragraph("#", st_hdr_w),
                Paragraph("Source Title &amp; Clean Extract", st_hdr_w),
                Paragraph("Link", st_hdr_w),
            ]
        ]
        for idx, cit in enumerate(payload.analysis.citations, start=1):
            badge = "PRIMARY" if cit.authority_level == "primary" else "SECONDARY"
            app_rows.append(
                [
                    Paragraph(str(idx), st_cell_b),
                    Paragraph(
                        f"<b>[{badge}] {sax.escape(cit.heading_path)}</b><br/><i>&ldquo;{sax.escape(cit.quoted_text)}&rdquo;</i>",
                        st_cell,
                    ),
                    Paragraph(_link_markup(cit.source_url, "Open"), st_cell),
                ]
            )
        app_tbl = Table(app_rows, colWidths=[9 * mm, 149 * mm, 20 * mm], repeatRows=1)
        app_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), navy),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, soft_bg]),
                    ("GRID", (0, 0), (-1, -1), 0.35, border_c),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(app_tbl)

    story.append(Spacer(1, 8))
    story.append(Paragraph(f"<b>Disclaimer:</b> {sax.escape(payload.disclaimer)}", st_note))

    doc.build(story, onFirstPage=_pdf_footer, onLaterPages=_pdf_footer)
    pdf_bytes = buf.getvalue()
    sha = hashlib.sha256(pdf_bytes).hexdigest()
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as parsed:
        pages = len(parsed.pages)
    return pdf_bytes, sha, pages
