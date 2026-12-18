"""Professional ReportLab PDF generator for all 7 BharatLaw AI report templates."""

import hashlib
import io
import logging
import xml.sax.saxutils as sax
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pdfplumber
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, StyleSheet1, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents

from app.case_intelligence.models import (
    CaseExposureAssessment,
    CaseStrategyAssessment,
    SimilarCaseResult,
)
from app.cases.models import CaseWorkspace
from app.reports.models import ReportType

_NAVY = colors.HexColor("#102A43")
_GOLD = colors.HexColor("#C59B27")
_SLATE = colors.HexColor("#486581")
_BG_SOFT = colors.HexColor("#F4F7FA")
_BG_WARN = colors.HexColor("#FFF8E6")
_logger = logging.getLogger(__name__)

_FONT_REGISTERED = False
_BODY_FONT_NAME = "Helvetica"


def register_legal_fonts() -> str:
    """Register Unicode Devanagari/Hindi font if installed; fallback gracefully to Helvetica."""
    global _FONT_REGISTERED, _BODY_FONT_NAME
    if _FONT_REGISTERED:
        return _BODY_FONT_NAME

    candidates: list[tuple[Path, int | None]] = [
        (Path(r"C:\Windows\Fonts\Nirmala.ttc"), 0),
        (Path("/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf"), None),
        (Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"), None),
        (Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"), None),
    ]
    for font_path, sub_idx in candidates:
        if font_path.exists():
            try:
                if sub_idx is not None:
                    pdfmetrics.registerFont(
                        TTFont("BharatUnicode", str(font_path), subfontIndex=sub_idx)
                    )
                else:
                    pdfmetrics.registerFont(TTFont("BharatUnicode", str(font_path)))
                _BODY_FONT_NAME = "BharatUnicode"
                _FONT_REGISTERED = True
                return _BODY_FONT_NAME
            except Exception as exc:
                _logger.debug("Skipping font candidate %s: %s", font_path, type(exc).__name__)
                continue

    _FONT_REGISTERED = True
    return _BODY_FONT_NAME


class _ReportDocTemplate(BaseDocTemplate):  # type: ignore[misc]
    """Two-pass ReportLab template wiring TOC headings and clickable PDF anchors."""

    def __init__(self, filename: io.BytesIO, **kwargs: object) -> None:
        super().__init__(filename, **kwargs)

    def afterFlowable(self, flowable: object) -> None:  # noqa: N802
        if isinstance(flowable, Paragraph):
            style_name = getattr(flowable.style, "name", "")
            text = flowable.getPlainText()
            if style_name == "SectionHeading":
                self.notify("TOCEntry", (0, text, self.page))
            elif style_name == "SubHeading":
                self.notify("TOCEntry", (1, text, self.page))


def _on_page(canv: canvas.Canvas, doc: BaseDocTemplate) -> None:
    canv.saveState()
    canv.setFont("Helvetica", 8)
    canv.setFillColor(_SLATE)
    canv.drawString(
        18 * mm,
        12 * mm,
        "BharatLaw AI · Confidential Case Research Report · Not Legal Advice",
    )
    canv.drawRightString(A4[0] - 18 * mm, 12 * mm, f"Page {doc.page}")
    canv.restoreState()


def _esc(raw: object) -> str:
    return sax.escape(str(raw if raw is not None else ""))


def _make_styles(font_name: str) -> StyleSheet1:
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="CoverTitle",
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=26,
            textColor=_NAVY,
            spaceAfter=8,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SectionHeading",
            fontName="Helvetica-Bold",
            fontSize=13,
            leading=18,
            textColor=_NAVY,
            spaceBefore=12,
            spaceAfter=6,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SubHeading",
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=14,
            textColor=_SLATE,
            spaceBefore=8,
            spaceAfter=4,
        )
    )
    styles.add(
        ParagraphStyle(
            name="LegalBody",
            fontName=font_name,
            fontSize=9.5,
            leading=14,
            textColor=colors.HexColor("#1F2933"),
            spaceAfter=4,
        )
    )
    styles.add(
        ParagraphStyle(
            name="AILabel",
            fontName="Helvetica-Oblique",
            fontSize=8.5,
            leading=11,
            textColor=colors.HexColor("#7C5800"),
            spaceBefore=2,
            spaceAfter=4,
        )
    )
    return styles


REPORT_TITLES: dict[str, str] = {
    ReportType.COMPLETE_CASE_ANALYSIS.value: "Complete Case Analysis Report",
    ReportType.SIMILAR_JUDGMENT_RESEARCH.value: "Similar Judgment Research Report",
    ReportType.RISK_AND_PENALTY.value: "Risk & Statutory Exposure Report",
    ReportType.LEGAL_STRATEGY.value: "Lawful Legal Strategy & Counterargument Report",
    ReportType.EVIDENCE_GAP.value: "Evidence Inventory & Gap Verification Report",
    ReportType.ADVOCATE_PREPARATION.value: "Advocate Case Preparation Brief",
    ReportType.COMPLETE_LITIGATION_INTELLIGENCE.value: "Complete Litigation Intelligence Dossier",
}


@dataclass(frozen=True)
class GeneratedPdfResult:
    """Rendered PDF output bytes with SHA-256 digest and verified page count."""

    pdf_bytes: bytes
    sha256: str
    page_count: int


def build_case_pdf_report(
    *,
    report_type: ReportType,
    case: CaseWorkspace,
    similar_cases: list[SimilarCaseResult],
    strategy: CaseStrategyAssessment | None,
    exposure: CaseExposureAssessment | None,
    language: str = "en",
) -> GeneratedPdfResult:
    """Render one of the 7 BharatLaw PDF templates via two-pass ReportLab layout."""
    font_name = register_legal_fonts()
    styles = _make_styles(font_name)
    buffer = io.BytesIO()

    doc = _ReportDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title=f"{REPORT_TITLES[report_type.value]} - {case.title}",
        author="BharatLaw AI",
    )
    frame = Frame(
        doc.leftMargin,
        doc.bottomMargin,
        A4[0] - doc.leftMargin - doc.rightMargin,
        A4[1] - doc.topMargin - doc.bottomMargin,
        id="normal",
    )
    doc.addPageTemplates([PageTemplate(id="main", frames=[frame], onPage=_on_page)])

    story: list[object] = []
    title_label = REPORT_TITLES[report_type.value]
    generated_ts = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")

    # 1. Cover Page & Case Identification
    story.append(Paragraph("BHARATLAW AI — CONFIDENTIAL LEGAL INTELLIGENCE", styles["AILabel"]))
    story.append(Spacer(1, 6))
    story.append(Paragraph(_esc(title_label), styles["CoverTitle"]))
    story.append(Paragraph(f"Matter: <b>{_esc(case.title)}</b>", styles["LegalBody"]))
    story.append(Spacer(1, 8))

    id_rows = [
        ["Case Category", _esc(case.category.upper()), "User Side / Role", _esc(case.user_role)],
        [
            "Court / Forum",
            _esc(case.court_name or "Unspecified"),
            "State",
            _esc(case.state or "Unspecified"),
        ],
        [
            "Case Number",
            _esc(case.case_number or "Pending"),
            "Incident Date",
            _esc(case.incident_date.isoformat() if case.incident_date else "Unspecified"),
        ],
        ["Generated At", generated_ts, "Language Scope", _esc(language)],
    ]
    id_table = Table(id_rows, colWidths=[35 * mm, 52 * mm, 35 * mm, 52 * mm])
    id_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), _BG_SOFT),
                ("BACKGROUND", (2, 0), (2, -1), _BG_SOFT),
                ("TEXTCOLOR", (0, 0), (-1, -1), _NAVY),
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD2D9")),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(id_table)
    story.append(Spacer(1, 10))
    story.append(
        Paragraph(
            "IMPORTANT DISCLOSURE: This report distinguishes stored primary law and uploaded "
            "records from automated analysis. BharatLaw AI does not predict court outcomes "
            "quantitatively or replace independent counsel review.",
            styles["AILabel"],
        )
    )

    # 2. Table of Contents
    story.append(Paragraph("Table of Contents", styles["SubHeading"]))
    toc = TableOfContents()
    toc.levelStyles = [
        ParagraphStyle(
            fontName="Helvetica-Bold",
            fontSize=9.5,
            name="TOCHeading0",
            leftIndent=4,
            spaceAfter=3,
        ),
        ParagraphStyle(
            fontName="Helvetica",
            fontSize=8.5,
            name="TOCHeading1",
            leftIndent=16,
            spaceAfter=2,
        ),
    ]
    story.append(toc)
    story.append(NextPageTemplate("main"))
    story.append(PageBreak())

    def add_section(anchor: str, heading: str) -> None:
        story.append(
            Paragraph(f'<a name="{_esc(anchor)}"/>{_esc(heading)}', styles["SectionHeading"])
        )

    latest_analysis = case.analyses[0] if case.analyses else None
    include_all = report_type == ReportType.COMPLETE_LITIGATION_INTELLIGENCE

    # 3. Executive Summary
    add_section("sec_exec", "1. Executive Summary")
    story.append(
        Paragraph(
            "[AI/Automated Summary — Derived exclusively from uploaded case workspace records]",
            styles["AILabel"],
        )
    )
    exec_text = (
        latest_analysis.summary_text
        if latest_analysis
        else f"Case workspace '{case.title}' with {len(case.documents)} uploaded record(s)."
    )
    story.append(Paragraph(_esc(exec_text), styles["LegalBody"]))

    # 4. Chronology (Complete Case, Advocate Prep, Complete Dossier)
    if include_all or report_type in (
        ReportType.COMPLETE_CASE_ANALYSIS,
        ReportType.ADVOCATE_PREPARATION,
    ):
        add_section("sec_chrono", "2. Case Chronology & Verification Status")
        if not case.events:
            story.append(Paragraph("No verified timeline dates recorded yet.", styles["LegalBody"]))
        else:
            ev_rows = [["Date", "Type", "Verification", "Event Description"]]
            for ev in case.events:
                ev_rows.append(
                    [
                        _esc(ev.date_label),
                        _esc(ev.event_type),
                        _esc(ev.verification_status),
                        Paragraph(_esc(f"{ev.title}: {ev.description}"), styles["LegalBody"]),
                    ]
                )
            ev_tbl = Table(ev_rows, colWidths=[26 * mm, 24 * mm, 36 * mm, 88 * mm])
            ev_tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), _NAVY),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD2D9")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("PADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            story.append(ev_tbl)

    # 5. Extracted Facts & Issues (Complete Case, Advocate Prep, Complete Dossier)
    if include_all or report_type in (
        ReportType.COMPLETE_CASE_ANALYSIS,
        ReportType.ADVOCATE_PREPARATION,
    ):
        add_section("sec_facts", "3. Allegations vs Established Facts & Legal Issues")
        story.append(
            Paragraph(
                "[Distinguishes user allegations from document-established & court-found facts]",
                styles["AILabel"],
            )
        )
        for fact in case.facts[:25]:
            page_tag = f" (p. {fact.page_number})" if fact.page_number else ""
            story.append(
                Paragraph(
                    f"<b>[{_esc(fact.fact_category.upper())}]</b> "
                    f"{_esc(fact.fact_text)}{_esc(page_tag)}",
                    styles["LegalBody"],
                )
            )
        for iss in case.issues:
            story.append(
                Paragraph(
                    f"<b>Issue ({_esc(iss.issue_type)}):</b> {_esc(iss.title)} — "
                    f"{_esc(iss.description)}",
                    styles["LegalBody"],
                )
            )

    # 6. Similar Precedents (Similar Judgment Research, Strategy, Complete Dossier)
    if include_all or report_type in (
        ReportType.SIMILAR_JUDGMENT_RESEARCH,
        ReportType.LEGAL_STRATEGY,
    ):
        add_section("sec_precedents", "4. Similar Judgments (Favourable, Adverse & Mixed)")
        story.append(
            Paragraph(
                "Note: Similarity never indicates win probability. Adverse and overruled "
                "authorities are shown alongside favourable judgments.",
                styles["AILabel"],
            )
        )
        if not similar_cases:
            story.append(
                Paragraph("No comparable published precedents generated yet.", styles["LegalBody"])
            )
        else:
            for sc in similar_cases:
                cit = (
                    sc.judgment.neutral_citation
                    or sc.judgment.reported_citation
                    or sc.judgment.case_number
                )
                story.append(
                    Paragraph(
                        f"<b>[{_esc(sc.outcome_bucket.upper())}]</b> "
                        f"{_esc(sc.judgment.case_title)} ({_esc(cit)}) · "
                        f"Disposal: {_esc(sc.judgment.disposal or 'N/A')} · "
                        f"Treatment: {_esc(sc.subsequent_treatment_summary or 'None')}",
                        styles["LegalBody"],
                    )
                )

    # 7. Evidence Assessment & Gaps (Evidence Gap, Complete Case, Advocate Prep, Complete Dossier)
    if include_all or report_type in (
        ReportType.EVIDENCE_GAP,
        ReportType.COMPLETE_CASE_ANALYSIS,
        ReportType.ADVOCATE_PREPARATION,
    ):
        add_section("sec_evidence", "5. Evidence Inventory, Contradictions & Missing Records")
        for evi in case.evidence_items:
            story.append(
                Paragraph(
                    f"<b>[{_esc(evi.evidence_status.upper())}]</b> {_esc(evi.title)} "
                    f"({_esc(evi.evidence_type)}) — {_esc(evi.notes or '')}",
                    styles["LegalBody"],
                )
            )

    # 8. Strategy & Counterarguments (Legal Strategy, Advocate Prep, Complete Dossier)
    if include_all or report_type in (
        ReportType.LEGAL_STRATEGY,
        ReportType.ADVOCATE_PREPARATION,
    ):
        add_section("sec_strategy", "6. Lawful Litigation Strategies & Opposing Anticipation")
        if strategy is None:
            story.append(
                Paragraph("Strategy assessment has not been executed yet.", styles["LegalBody"])
            )
        else:
            story.append(
                Paragraph(
                    f"<b>Qualitative Support Level:</b> "
                    f"{_esc(strategy.qualitative_strength.replace('_', ' '))}",
                    styles["LegalBody"],
                )
            )
            story.append(Paragraph(_esc(strategy.safety_notice), styles["AILabel"]))
            for opt in strategy.strategies_json:
                story.append(Paragraph(_esc(opt.get("title", "Strategy")), styles["SubHeading"]))
                story.append(Paragraph(_esc(opt.get("legal_basis", "")), styles["LegalBody"]))
                qs = opt.get("advocate_questions") or []
                if isinstance(qs, list) and qs:
                    story.append(
                        Paragraph(
                            f"<b>Advocate Questions:</b> {_esc('; '.join(str(x) for x in qs))}",
                            styles["LegalBody"],
                        )
                    )

    # 9. Risk, Penalty & Remedies (Risk & Penalty, Complete Dossier)
    if include_all or report_type == ReportType.RISK_AND_PENALTY:
        add_section("sec_risk", "7. Statutory Exposure, Financial Math & Legal Remedies")
        if exposure is None:
            story.append(
                Paragraph("Rule-based exposure assessment not run yet.", styles["LegalBody"])
            )
        else:
            story.append(
                Paragraph(
                    f"<b>Minimum Statutory Exposure:</b> {_esc(exposure.minimum_exposure_summary)}",
                    styles["LegalBody"],
                )
            )
            story.append(
                Paragraph(
                    f"<b>Historical Outcomes:</b> {_esc(exposure.historical_outcomes_summary)}",
                    styles["LegalBody"],
                )
            )
            story.append(
                Paragraph(
                    f"<b>Maximum Statutory Ceiling:</b> {_esc(exposure.maximum_exposure_summary)}",
                    styles["LegalBody"],
                )
            )
            if exposure.civil_exposure_json:
                tot = exposure.civil_exposure_json.get("total_computed_civil_exposure_inr")
                story.append(
                    Paragraph(
                        f"<b>Deterministic Civil Exposure:</b> INR {_esc(tot)}",
                        styles["LegalBody"],
                    )
                )
            for rem in exposure.remedies_json:
                story.append(
                    Paragraph(
                        f"<b>Remedy — {_esc(rem.get('remedy_type'))}:</b> "
                        f"{_esc(rem.get('legal_basis'))} ({_esc(rem.get('jurisdiction'))})",
                        styles["LegalBody"],
                    )
                )

    # 10. Sources, Clickable References & Mandatory Disclaimers
    add_section("sec_sources", "8. Verified Sources, References & Mandatory Disclaimers")
    story.append(
        Paragraph(
            'Jump back to <a href="#sec_exec" color="blue"><u>Executive Summary</u></a>.',
            styles["LegalBody"],
        )
    )
    for sc in similar_cases:
        cit = (
            sc.judgment.neutral_citation or sc.judgment.reported_citation or sc.judgment.case_number
        )
        story.append(
            Paragraph(
                f"Precedent Reference: {_esc(sc.judgment.case_title)} ({_esc(cit)})",
                styles["LegalBody"],
            )
        )
    story.append(
        Paragraph(
            "Disclaimer: Generated by BharatLaw AI on operator-controlled infrastructure using "
            "self-hosted rules and open-weight AI without external LLM APIs. Not legal advice.",
            styles["AILabel"],
        )
    )

    doc.multiBuild(story)
    pdf_bytes = buffer.getvalue()
    sha256 = hashlib.sha256(pdf_bytes).hexdigest()
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as parsed:
        page_count = len(parsed.pages)

    return GeneratedPdfResult(pdf_bytes=pdf_bytes, sha256=sha256, page_count=page_count)
