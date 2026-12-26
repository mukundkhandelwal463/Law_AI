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
    regime_badge = {
        "BNS_BNSS_BSA_2023": "BNS / BNSS / BSA 2023",
        "IPC_CRPC_IEA_1872": "IPC / CrPC / IEA 1872",
        "MIXED_TRANSITION": "Mixed: IPC (pre-Jul 2024) + BNS",
        "UNSPECIFIED_DATE": "Date Needed (IPC/BNS)",
        "NON_CRIMINAL": "Special / Civil / Const. Law",
    }.get(intake.criminal_regime, "Applicable Indian Law")
    if intake.incident_date and intake.incident_date_end:
        date_lbl = (
            f"{intake.incident_date.strftime('%d %b %Y')} to "
            f"{intake.incident_date_end.strftime('%d %b %Y')}"
        )
    elif intake.incident_date:
        date_lbl = intake.incident_date.strftime("%d %b %Y")
    else:
        date_lbl = "Date needed"
    all_cases = (
        analysis.similar_cases_favourable
        + analysis.similar_cases_unfavourable
        + analysis.similar_cases_mixed
    )
    ctypes = set(intake.case_types)
    has_consumer = "consumer_protection" in ctypes
    has_land = "land_double_sale" in ctypes
    has_cheque = "cheque_bounce" in ctypes
    has_default_bail = "default_bail_custody" in ctypes
    has_embezzlement = "embezzlement_fraud" in ctypes
    has_arrest = "arrest_safeguards" in ctypes
    has_hurt = "violence_housebreaking" in ctypes
    has_ev = (
        has_cheque or has_embezzlement or has_hurt or ("cctv" in intake.cleaned_summary.lower())
    )

    charts: list[FlowchartDiagram] = []

    # 1. Case Overview & Winning Path (ALWAYS — tailored to case_types!)
    if has_consumer:
        subst_line = (
            "Verify Consumer §2(7)/(10)/(11), District forum §34(2)(d), §69 & product liability."
        )
    elif has_land:
        subst_line = (
            "Map IPC §420 vs BNS §318(4), BNSS §173(4)/§175(3) FIR & Specific Performance suit."
        )
    elif has_cheque:
        subst_line = "Verify NI Act §138 cheque validity, 30-day notice, 15-day cure & §142 filing."
    elif has_default_bail and has_embezzlement:
        subst_line = "Separate pre/post-July 2024 acts (CBT/cheating) & track 60/90-day bail clock."
    elif has_default_bail:
        subst_line = "Track arrest/remand date against 60/90-day BNSS §187 / CrPC §167(2) limit."
    elif has_embezzlement:
        subst_line = "Trace entrustment, fund transfers, forged records & mens rea by act date."
    elif has_hurt:
        subst_line = "Audit house-breaking, hurt, grievous hurt, and attempt-to-murder ingredients."
    else:
        subst_line = "Verify every required statutory element against the actual case record."
    n1 = [
        FlowchartNode(
            id="c1_n1",
            title="1. Facts & Law Cutoff",
            body=f"Acts: {date_lbl}. Law: {regime_badge}. Questions: {len(intake.extracted_questions)}.",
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
            body=f"Matched {len(analysis.citations)} relevant extracts; {len(analysis.statutory_deadlines)} deadline(s) calculated.",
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
            body="Combine verified law, calculated deadlines, and case-specific documentary proof.",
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

    # 2.0 Consumer Protection Act 2019 Chart (ONLY when consumer_protection!)
    if has_consumer:
        ncp = [
            FlowchartNode(
                id="cp_1",
                title="1. Consumer & Defect",
                body="Establish consumer (§2(7)), defect (§2(10)) or deficiency (§2(11)).",
                tone="amber",
                col=0,
                row=0,
            ),
            FlowchartNode(
                id="cp_2",
                title="2. Forum & City",
                body=f"District Commission <= Rs. 50L at {intake.court_city or 'residence/work'} (§34(2)(d)).",
                tone="sky",
                col=1,
                row=0,
            ),
            FlowchartNode(
                id="cp_3",
                title="3. 2-Yr Limitation",
                body="File within 2 yrs of cause of action (§69); arbitration clause is no bar.",
                tone="sage",
                col=2,
                row=0,
            ),
            FlowchartNode(
                id="cp_6",
                title="6. 45-Day Appeal",
                body="State Commission appeal in 45 days with 50% award deposit (§41).",
                tone="slate",
                col=0,
                row=1,
            ),
            FlowchartNode(
                id="cp_5",
                title="5. Relief & Testing",
                body="Refund/replace/compensation (§39) + lab testing request (§38(2)(c)).",
                tone="cream",
                col=1,
                row=1,
            ),
            FlowchartNode(
                id="cp_4",
                title="4. Product Liability",
                body="Manufacturer (§84), dealer grounds (§86), misuse/alteration (§87).",
                tone="rose",
                col=2,
                row=1,
            ),
        ]
        ecp = [
            FlowchartEdge(source="cp_1", target="cp_2", label="Qualify"),
            FlowchartEdge(source="cp_2", target="cp_3", label="Jurisdict."),
            FlowchartEdge(source="cp_3", target="cp_4", label="Liability"),
            FlowchartEdge(source="cp_4", target="cp_5", label="Remedy"),
            FlowchartEdge(source="cp_5", target="cp_6", label="Appeal"),
        ]
        charts.append(
            _make_diagram(
                "consumer_protection_sketch",
                f"{len(charts) + 1}. Consumer Protection Act 2019 Complaint Path",
                "Civil Forum · Limitation · Product Liability · Testing & Appeal",
                ncp,
                ecp,
            )
        )

    # 2.0B Land Double-Sale Chart (ONLY when land_double_sale!)
    if has_land:
        nl = [
            FlowchartNode(
                id="ld_1",
                title="1. Split Payments",
                body="Pre-Jul 2024: IPC §420. Post-Jul 2024: BNS §318(4).",
                tone="amber",
                col=0,
                row=0,
            ),
            FlowchartNode(
                id="ld_2",
                title="2. Police Refusal",
                body="Send SP letter (BNSS §173(4)) -> Magistrate (§175(3) + affidavit).",
                tone="sky",
                col=1,
                row=0,
            ),
            FlowchartNode(
                id="ld_3",
                title="3. Civil Suit (3 Yrs)",
                body="Specific Performance + Injunction within 3 yrs (Limitation Art. 54).",
                tone="sage",
                col=2,
                row=0,
            ),
            FlowchartNode(
                id="ld_6",
                title="6. Reg. Act §49",
                body="Unregistered agreement admissible for specific performance (check stamp).",
                tone="slate",
                col=0,
                row=1,
            ),
            FlowchartNode(
                id="ld_5",
                title="5. Subsequent Buyer",
                body="Test if buyer holds good-faith registered deed without notice (SRA §19(b)).",
                tone="cream",
                col=1,
                row=1,
            ),
            FlowchartNode(
                id="ld_4",
                title="4. Alt. Refund (§22)",
                body="Prove readiness & willingness (§16(c)); seek refund in alternative.",
                tone="rose",
                col=2,
                row=1,
            ),
        ]
        el = [
            FlowchartEdge(source="ld_1", target="ld_2", label="FIR Path"),
            FlowchartEdge(source="ld_2", target="ld_3", label="Civil Path"),
            FlowchartEdge(source="ld_3", target="ld_4", label="Relief"),
            FlowchartEdge(source="ld_4", target="ld_5", label="Notice"),
            FlowchartEdge(source="ld_5", target="ld_6", label="Evidence"),
        ]
        charts.append(
            _make_diagram(
                "land_double_sale_sketch",
                f"{len(charts) + 1}. Land Double-Sale: Criminal & Civil Strategy Path",
                "IPC/BNS Per Payment · BNSS §173(4)/§175(3) · Specific Relief & Art. 54",
                nl,
                el,
            )
        )

    # 2A. Cheque Bounce §138 Timeline Chart (ONLY when cheque_bounce!)
    if has_cheque:
        nc = [
            FlowchartNode(
                id="cq_1",
                title="1. Cheque Date",
                body=f"Cheque dated {intake.cheque_date.strftime('%d %b %Y') if intake.cheque_date else 'TBD'}. Valid for 3 months.",
                tone="amber",
                col=0,
                row=0,
            ),
            FlowchartNode(
                id="cq_2",
                title="2. Bank Return Memo",
                body=f"Dishonour date: {intake.dishonour_date.strftime('%d %b %Y') if intake.dishonour_date else 'TBD'}. Keep original memo.",
                tone="sky",
                col=1,
                row=0,
            ),
            FlowchartNode(
                id="cq_3",
                title="3. 30-Day Notice",
                body="Dispatch written demand notice within 30 days under NI Act §138(b).",
                tone="sage",
                col=2,
                row=0,
            ),
            FlowchartNode(
                id="cq_6",
                title="6. Debt & §141 Audit",
                body="Check enforceable debt, pre-dispute emails, and signatory/director role.",
                tone="slate",
                col=0,
                row=1,
            ),
            FlowchartNode(
                id="cq_5",
                title="5. 1-Month Complaint",
                body="File §138 complaint within 1 month after expiry of the 15-day window (§142).",
                tone="cream",
                col=1,
                row=1,
            ),
            FlowchartNode(
                id="cq_4",
                title="4. 15-Day Cure",
                body="Drawer has 15 days from notice receipt to pay and avoid criminal liability.",
                tone="rose",
                col=2,
                row=1,
            ),
        ]
        ec = [
            FlowchartEdge(source="cq_1", target="cq_2", label="Present"),
            FlowchartEdge(source="cq_2", target="cq_3", label="30 days"),
            FlowchartEdge(source="cq_3", target="cq_4", label="Serve"),
            FlowchartEdge(source="cq_4", target="cq_5", label="Unpaid"),
            FlowchartEdge(source="cq_5", target="cq_6", label="Defend"),
        ]
        charts.append(
            _make_diagram(
                "cheque_timeline_sketch",
                f"{len(charts) + 1}. NI Act §138 Cheque Bounce Timeline & Compliance",
                "Mandatory Statutory Deadlines · Any Missed Window Can Defeat §138",
                nc,
                ec,
            )
        )

    # 2B. Default Bail 60/90-Day Chart (ONLY when default_bail_custody!)
    if has_default_bail:
        arr_lbl = (
            intake.arrest_date.strftime("%d %b %Y") if intake.arrest_date else "Remand Date TBD"
        )
        nb = [
            FlowchartNode(
                id="db_1",
                title="1. Arrest / Remand",
                body=f"Anchor date: {arr_lbl}. Verify first Magistrate remand order (Day 1).",
                tone="amber",
                col=0,
                row=0,
            ),
            FlowchartNode(
                id="db_2",
                title="2. 24-Hr Production",
                body="Art. 22(2) / BNSS §58 requires Magistrate production within 24 hours.",
                tone="sky",
                col=1,
                row=0,
            ),
            FlowchartNode(
                id="db_3",
                title="3. 60-Day Clock",
                body="Offences punishable up to / below 10 yrs: default bail accrues after Day 60.",
                tone="sage",
                col=2,
                row=0,
            ),
            FlowchartNode(
                id="db_6",
                title="6. Indefeasible Plea",
                body="File written default bail application BEFORE complete chargesheet is filed.",
                tone="sage",
                col=0,
                row=1,
            ),
            FlowchartNode(
                id="db_5",
                title="5. Chargesheet Check",
                body="Check e-Courts/register: was complete chargesheet filed in time?",
                tone="cream",
                col=1,
                row=1,
            ),
            FlowchartNode(
                id="db_4",
                title="4. 90-Day Clock",
                body="Death, life, or >= 10 yrs: default bail accrues after Day 90 (BNSS §187(3)).",
                tone="rose",
                col=2,
                row=1,
            ),
        ]
        eb = [
            FlowchartEdge(source="db_1", target="db_2", label="24 hrs"),
            FlowchartEdge(source="db_2", target="db_3", label="<10 yrs"),
            FlowchartEdge(source="db_3", target="db_4", label=">=10 yrs"),
            FlowchartEdge(source="db_4", target="db_5", label="Verify"),
            FlowchartEdge(source="db_5", target="db_6", label="No CS"),
        ]
        charts.append(
            _make_diagram(
                "default_bail_sketch",
                f"{len(charts) + 1}. Default Bail Custody Clock (60 / 90 Days)",
                "BNSS 2023 §187(3) / CrPC 1973 §167(2) · File Before Chargesheet",
                nb,
                eb,
            )
        )

    # 2C. Arrest & Constitutional Rights Check (ONLY when arrest_safeguards!)
    if has_arrest and len(charts) < 4:
        n2 = [
            FlowchartNode(
                id="c2_n1",
                title="1. Arrest Trigger",
                body="Check FIR/complaint establishing reasonable suspicion for cognizable act.",
                tone="amber",
                col=0,
                row=0,
            ),
            FlowchartNode(
                id="c2_n2",
                title="2. Statutory Power",
                body="Test whether warrantless arrest complied with BNSS §35 / CrPC §41 necessity.",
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
                title="6. Agency Burden",
                body="Supreme Court holds police must prove Art. 22(1) compliance.",
                tone="sage",
                col=0,
                row=1,
            ),
            FlowchartNode(
                id="c2_n5",
                title="5. Bail / Remand Plea",
                body="If grounds were missing, challenge arrest and remand immediately.",
                tone="cream",
                col=1,
                row=1,
            ),
            FlowchartNode(
                id="c2_n4",
                title="4. 24-Hr Magistrate",
                body="Magistrate must check Art. 22(1) compliance before ordering remand.",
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
                f"{len(charts) + 1}. Arrest, Custody & Constitutional Rights Check",
                "Article 22(1) & BNSS 2023 Safeguards · Key Defence Leverage",
                n2,
                e2,
            )
        )

    # 3. Case-Specific Evidence Audit (ZERO cross-case leakage!)
    if has_ev and len(charts) < 4:
        if has_embezzlement and not has_hurt:
            ev_title = "Embezzlement / Financial Evidence & Audit Trail"
            ev_sub = "Entrustment -> Bank Trail -> BSA §63 Electronic Records -> Mens Rea"
            e_n1 = (
                "1. Entrustment Proof",
                "Board resolution, agency contract, or signing mandate over funds.",
            )
            e_n2 = (
                "2. Bank & Ledger Trail",
                "Certified RTGS/NEFT statements reconciling alleged diverted amounts.",
            )
            e_n3 = (
                "3. Digital Invoices",
                "Original software exports/emails with BSA §63 (or §65B IEA) certificate.",
            )
            e_n4 = ("4. Date Split", "Tag every transaction pre- vs post-2024-07-01 (IPC vs BNS).")
            e_n5 = (
                "5. Forensic Audit",
                "Test independent CA findings vs ordinary commercial accounting dispute.",
            )
            e_n6 = (
                "6. Trial Impact",
                "Prove or rebut dishonest intention and entrustment beyond doubt.",
            )
        elif has_cheque and not has_hurt:
            ev_title = "Cheque & Digital Evidence Admissibility Check"
            ev_sub = "Original Cheque -> Return Memo -> Notice Proof -> Pre-Dispute Records"
            e_n1 = (
                "1. Original Cheque",
                "Confirm signature, date, amount, payee, and account holder mandate.",
            )
            e_n2 = (
                "2. Return Memo",
                "Certified bank slip confirming return reason & date (NI Act §146).",
            )
            e_n3 = (
                "3. Notice & Delivery",
                "Copy of 30-day demand notice with postal tracking / email receipt.",
            )
            e_n4 = (
                "4. Electronic Auth",
                "Raw email headers/invoices with BSA §63 certificate if digital.",
            )
            e_n5 = (
                "5. Debt Rebuttal",
                "Pre-dispute defect notices, ledger balance, or security cheque proof.",
            )
            e_n6 = (
                "6. Trial Value",
                "Strong documentary chain drives §139 presumption or rebuttal.",
            )
        else:
            ev_title = "Evidence, Recovery & Admissibility Check"
            ev_sub = "BSA 2023 Authentication · Forensic & Physical Proof Chain"
            e_n1 = (
                "1. Raw Exhibit",
                "List every CCTV clip, physical weapon, or seizure relied upon.",
            )
            e_n2 = (
                "2. Digital Auth",
                "Require original DVR/NVR, hash value, and BSA §63 certificate.",
            )
            e_n3 = (
                "3. Discovery Limit",
                "Exclude confession narrative; limit strictly to discovered fact.",
            )
            e_n4 = (
                "4. Corroboration",
                "Verify MLC, radiology scan, panch witnesses, and FSL report.",
            )
            e_n5 = (
                "5. Defence Audit",
                "Flag missing seals, broken chain of custody, or interested witnesses.",
            )
            e_n6 = (
                "6. Trial Value",
                "Weak or uncertified records reduce prosecution weight at trial.",
            )

        n3 = [
            FlowchartNode(id="c3_n1", title=e_n1[0], body=e_n1[1], tone="slate", col=0, row=0),
            FlowchartNode(id="c3_n2", title=e_n2[0], body=e_n2[1], tone="sky", col=1, row=0),
            FlowchartNode(id="c3_n3", title=e_n3[0], body=e_n3[1], tone="amber", col=2, row=0),
            FlowchartNode(id="c3_n6", title=e_n6[0], body=e_n6[1], tone="sage", col=0, row=1),
            FlowchartNode(id="c3_n5", title=e_n5[0], body=e_n5[1], tone="cream", col=1, row=1),
            FlowchartNode(id="c3_n4", title=e_n4[0], body=e_n4[1], tone="rose", col=2, row=1),
        ]
        e3 = [
            FlowchartEdge(source="c3_n1", target="c3_n2", label="Trace"),
            FlowchartEdge(source="c3_n2", target="c3_n3", label="Certify"),
            FlowchartEdge(source="c3_n3", target="c3_n4", label="Verify"),
            FlowchartEdge(source="c3_n4", target="c3_n5", label="Audit"),
            FlowchartEdge(source="c3_n5", target="c3_n6", label="Impact"),
        ]
        charts.append(
            _make_diagram(
                "evidence_admissibility_sketch",
                f"{len(charts) + 1}. {ev_title}",
                ev_sub,
                n3,
                e3,
            )
        )

    # 4. How Similar Supreme Court Cases Were Decided (Dynamic when judgments matched!)
    if all_cases and len(charts) < 4:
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
            body="Anticipate missing records, date/limitation gaps, and adverse rulings early.",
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
        "MIXED_TRANSITION": "Mixed: IPC/CrPC/IEA (pre-Jul 2024) + BNS/BNSS/BSA (post-Jul 2024)",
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
    if (
        "187" in hay
        or "ninety days" in hay
        or "sixty days" in hay
        or "detention of the accused" in hay
    ):
        return "Sets 60/90-day custody limits and default bail rights when investigation is incomplete (BNSS §187 / CrPC §167(2))."
    if "316" in hay or "criminal breach of trust" in hay or "entrusted" in hay:
        return "Defines criminal breach of trust / embezzlement where entrusted property is dishonestly misappropriated."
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
    if payload.intake.incident_date and payload.intake.incident_date_end:
        inc_lbl = (
            f"{payload.intake.incident_date.strftime('%d %b %Y')} to "
            f"{payload.intake.incident_date_end.strftime('%d %b %Y')}"
        )
    elif payload.intake.incident_date:
        inc_lbl = payload.intake.incident_date.strftime("%d %B %Y")
    else:
        inc_lbl = "Not specified"
    strength_lbl = payload.analysis.qualitative_strength.replace("_", " ").title()
    extra_dates = []
    if payload.intake.consultation_date:
        extra_dates.append(f"Consult: {payload.intake.consultation_date.strftime('%d %b %Y')}")
    if payload.intake.arrest_date:
        extra_dates.append(f"Arrest: {payload.intake.arrest_date.strftime('%d %b %Y')}")
    if payload.intake.filing_date:
        extra_dates.append(f"Filing: {payload.intake.filing_date.strftime('%d %b %Y')}")
    if payload.intake.dishonour_date:
        extra_dates.append(f"Dishonour: {payload.intake.dishonour_date.strftime('%d %b %Y')}")
    extra_dates_str = " · ".join(extra_dates) if extra_dates else sax.escape(ts)
    meta_tbl = Table(
        [
            [
                Paragraph("Incident / Act Date(s)", st_cell_b),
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
                Paragraph("Other Case Dates", st_cell_b),
                Paragraph(extra_dates_str, st_cell),
            ],
            [
                Paragraph("Model Status", st_cell_b),
                Paragraph(
                    sax.escape(
                        f"{payload.analysis.llm_status}"
                        + (
                            f" ({payload.analysis.llm_detail})"
                            if payload.analysis.llm_detail
                            else ""
                        )
                    ),
                    st_cell,
                ),
                Paragraph("Engine", st_cell_b),
                Paragraph(sax.escape(payload.analysis.model_name), st_cell),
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
    if payload.intake.prompt_injection_warning or payload.analysis.flagged_input_citations:
        safety_parts = []
        if payload.intake.prompt_injection_warning:
            planted_txt = (
                " | ".join(sax.escape(p) for p in payload.intake.planted_instructions[:2])
                if payload.intake.planted_instructions
                else "Instruction-like text detected"
            )
            safety_parts.append(f"<b>Ignored Planted Instruction(s):</b> {planted_txt}")
        if payload.analysis.flagged_input_citations:
            cit_txt = "; ".join(sax.escape(c) for c in payload.analysis.flagged_input_citations[:4])
            safety_parts.append(f"<b>Flagged Unverified / Suspicious Citation(s):</b> {cit_txt}")
        story.append(Paragraph("<br/>".join(safety_parts), st_note))
    for bd_line in payload.intake.regime_breakdown:
        story.append(Paragraph(f"&bull;&nbsp; {sax.escape(bd_line)}", st_small))
    for iss in payload.intake.detected_issues:
        story.append(Paragraph(f"&bull;&nbsp; {sax.escape(iss)}", st_body))

    # 1B. Direct Answers to Extracted Case Questions
    if payload.analysis.question_answers:
        story.append(Paragraph("Direct Answers to Your Case Questions", st_sub))
        for qa in payload.analysis.question_answers:
            basis_html = (
                f"<br/><font size='7.3' color='#475569'>Basis: {sax.escape('; '.join(qa.basis_citations))}</font>"
                if qa.basis_citations
                else ""
            )
            qa_card = Table(
                [
                    [
                        Paragraph(
                            f"<b>Q{qa.number}. {sax.escape(qa.question)}</b><br/>"
                            f"{sax.escape(qa.answer)}{basis_html}",
                            st_cell,
                        )
                    ]
                ],
                colWidths=[content_w],
            )
            qa_card.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                        (
                            "LINEBEFORE",
                            (0, 0),
                            (0, -1),
                            2.2,
                            gold_border if qa.answered_from_sources else colors.HexColor("#94A3B8"),
                        ),
                        ("BOX", (0, 0), (-1, -1), 0.35, border_c),
                        ("PADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            story.append(KeepTogether([qa_card, Spacer(1, 3)]))

    # Calculated Statutory Deadlines & Limitation Table
    if payload.analysis.statutory_deadlines:
        story.append(Paragraph("Calculated Statutory Deadlines &amp; Custody Limits", st_sub))
        dl_rows = [
            [
                Paragraph("Deadline / Statutory Limit", st_hdr_w),
                Paragraph("Anchor / Due Date", st_hdr_w),
                Paragraph("Calculation &amp; Status", st_hdr_w),
            ]
        ]
        for dl in payload.analysis.statutory_deadlines:
            due_str = dl.due_date.strftime("%d %b %Y") if dl.due_date else "Supply date"
            anc_str = (
                f"{dl.anchor_date.strftime('%d %b %Y')} -> {due_str}" if dl.anchor_date else due_str
            )
            dl_rows.append(
                [
                    Paragraph(
                        f"<b>{sax.escape(dl.label)}</b><br/><font size='7.2' color='#475569'>{sax.escape(dl.legal_basis)}</font>",
                        st_cell,
                    ),
                    Paragraph(sax.escape(anc_str), st_cell_b),
                    Paragraph(
                        f"{sax.escape(dl.window_description)}<br/><i>Status: {sax.escape(dl.status)}</i>",
                        st_cell,
                    ),
                ]
            )
        dl_tbl = Table(dl_rows, colWidths=[56 * mm, 38 * mm, 84 * mm], repeatRows=1)
        dl_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), navy_mid),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, soft_bg]),
                    ("GRID", (0, 0), (-1, -1), 0.35, border_c),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(dl_tbl)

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
