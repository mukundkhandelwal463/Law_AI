"""Pydantic v2 schemas for the 3-Agent Legal Case Workflow & Pencil-Sketch Flowchart PDF."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

LegalDomain = Literal[
    "constitution_public",
    "criminal_procedure",
    "civil_corporate",
    "tax_financial",
]

CaseType = Literal[
    "cheque_bounce",
    "default_bail_custody",
    "embezzlement_fraud",
    "violence_housebreaking",
    "arrest_safeguards",
    "consumer_protection",
    "land_double_sale",
    "family_maintenance",
    "motor_accident",
    "cyber_bank_fraud",
    "labour_termination",
    "contract_civil",
    "constitutional_writ",
    "non_legal",
    "general",
]

CriminalRegime = Literal[
    "BNS_BNSS_BSA_2023",
    "IPC_CRPC_IEA_1872",
    "MIXED_TRANSITION",
    "UNSPECIFIED_DATE",
    "NON_CRIMINAL",
]

StrengthLabelType = Literal[
    "strongly_supported",
    "moderately_supported",
    "insufficient_information",
    "significant_adverse_issues",
]

WIN_PROBABILITY_POLICY_NOTICE = (
    "BharatLaw AI never fabricates numeric '% chance of winning' predictions from an LLM. "
    "Case strength is reported qualitatively based strictly on verified sources, documentary "
    "gaps, and adverse precedent balance. Numeric outcome probabilities are reserved solely "
    "for a future, separately validated statistical ML model."
)


class StatutoryDeadlineItem(BaseModel):
    """Deterministically calculated statutory deadline (never guessed by an LLM)."""

    label: str
    legal_basis: str
    anchor_label: str = ""
    anchor_date: date | None = None
    due_date: date | None = None
    window_description: str
    status: str = "needs_date"


class QuestionAnswerItem(BaseModel):
    """Direct answer mapped to a specific question extracted from the user's prompt or PDF."""

    number: int
    question: str
    answer: str
    basis_citations: list[str] = Field(default_factory=list)
    answered_from_sources: bool = False


class Agent1IntakeResult(BaseModel):
    """Structured output of Agent 1 (Prompt & PDF Intake Reviewer)."""

    title: str
    cleaned_summary: str
    consultation_date: date | None = None
    incident_date: date | None = None
    incident_date_end: date | None = None
    incident_date_source: str | None = None
    arrest_date: date | None = None
    restraint_datetime: str | None = None
    grounds_datetime: str | None = None
    remand_datetime: str | None = None
    default_bail_filed_date: date | None = None
    added_section_date: date | None = None
    chargesheet_date: date | None = None
    bail_order_date: date | None = None
    filing_date: date | None = None
    cheque_date: date | None = None
    dishonour_date: date | None = None
    notice_date: date | None = None
    notice_receipt_date: date | None = None
    agreement_date: date | None = None
    performance_due_date: date | None = None
    police_refusal_date: date | None = None
    marriage_date: date | None = None
    separation_date: date | None = None
    accident_date: date | None = None
    transaction_date: date | None = None
    bank_report_date: date | None = None
    bank_reply_date: date | None = None
    joining_date: date | None = None
    termination_date: date | None = None
    payment_events: list[str] = Field(default_factory=list)
    amount_claimed_rs: int | None = None
    court_city: str | None = None
    co_accused_note: str | None = None
    criminal_regime: CriminalRegime
    regime_explanation: str
    regime_breakdown: list[str] = Field(default_factory=list)
    legal_domains: list[LegalDomain] = Field(default_factory=list)
    case_types: list[CaseType] = Field(default_factory=list)
    detected_issues: list[str] = Field(default_factory=list)
    extracted_questions: list[str] = Field(default_factory=list)
    sub_queries: list[str] = Field(default_factory=list)
    missing_facts: list[str] = Field(default_factory=list)
    uploaded_pdf_filename: str | None = None
    uploaded_pdf_pages: int = 0
    prompt_injection_warning: bool = False
    planted_instructions: list[str] = Field(default_factory=list)
    suspicious_citations: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class WorkflowCitation(BaseModel):
    """Single source passage verified live against SQLite/PostgreSQL approved chunks."""

    chunk_id: str
    document_id: str
    title: str
    source_type: str
    authority_level: Literal["primary", "secondary"]
    heading_path: str
    citation_label: str | None = None
    quoted_text: str
    quote_verified: bool
    source_url: str | None = None


class SimilarCaseBrief(BaseModel):
    """Retrieved judicial decision with full structured reasoning, outcome & lesson."""

    chunk_id: str
    title: str
    heading_path: str
    bucket: Literal["favourable", "unfavourable", "mixed"]
    excerpt: str
    authority_level: Literal["primary", "secondary"] = "primary"
    source_url: str | None = None
    case_title: str | None = None
    neutral_citation: str | None = None
    decision_date: str | None = None
    bench: str | None = None
    outcome_label: str | None = None
    issue_summary: str | None = None
    how_decided: str | None = None
    lesson_for_this_case: str | None = None


class LicensedBookChapterRef(BaseModel):
    """Secondary authority chapter strictly gated to approved/open licences."""

    book_title: str
    edition_label: str
    chapter_number: int
    chapter_title: str
    page_range: str | None = None
    licence_type: str
    authority_level: Literal["secondary"] = "secondary"
    excerpt: str


class StrategyRoadmapItem(BaseModel):
    """Lawful, balanced litigation or defense roadmap step."""

    phase: str
    title: str
    legal_basis: str
    action_steps: list[str] = Field(default_factory=list)
    caution: str = ""


class Agent2AnalysisResult(BaseModel):
    """Verified legal synthesis output returned to the client brief and UI."""

    model_name: str
    verification_status: str
    abstained: bool = False
    executive_summary: str
    substantive_laws: str
    procedural_analysis: str
    evidence_analysis: str
    defenses_and_remedies: str
    limitations: str
    qualitative_strength: StrengthLabelType
    strength_explanation: str
    numeric_win_probability: None = None
    win_probability_policy: str = WIN_PROBABILITY_POLICY_NOTICE
    question_answers: list[QuestionAnswerItem] = Field(default_factory=list)
    statutory_deadlines: list[StatutoryDeadlineItem] = Field(default_factory=list)
    flagged_input_citations: list[str] = Field(default_factory=list)
    required_documents: list[str] = Field(default_factory=list)
    strategy_roadmap: list[StrategyRoadmapItem] = Field(default_factory=list)
    similar_cases_favourable: list[SimilarCaseBrief] = Field(default_factory=list)
    similar_cases_unfavourable: list[SimilarCaseBrief] = Field(default_factory=list)
    similar_cases_mixed: list[SimilarCaseBrief] = Field(default_factory=list)
    reference_reports: list[WorkflowCitation] = Field(default_factory=list)
    licensed_book_chapters: list[LicensedBookChapterRef] = Field(default_factory=list)
    book_library_note: str
    citations: list[WorkflowCitation] = Field(default_factory=list)
    rejected_citations_count: int = 0
    unverified_quotes_stripped: int = 0
    llm_status: str = "not_requested"
    llm_detail: str = ""
    warnings: list[str] = Field(default_factory=list)


class FlowchartNode(BaseModel):
    """Single box node used identically by both SVG and native ReportLab sketch renderers."""

    id: str
    title: str
    body: str
    tone: Literal["cream", "amber", "sage", "sky", "rose", "slate"] = "cream"
    col: int = 0
    row: int = 0


class FlowchartEdge(BaseModel):
    """Directed connector between two flowchart nodes."""

    source: str
    target: str
    label: str = ""


class FlowchartDiagram(BaseModel):
    """Portable sketch-style flowchart descriptor plus rendered SVG markup."""

    id: str
    title: str
    subtitle: str
    nodes: list[FlowchartNode] = Field(default_factory=list)
    edges: list[FlowchartEdge] = Field(default_factory=list)
    svg: str


class WorkflowAnalysisResponse(BaseModel):
    """End-to-end 3-agent response returned to the UI and accepted by /workflow/pdf."""

    run_id: str
    session_id: str | None = None
    intake: Agent1IntakeResult
    analysis: Agent2AnalysisResult
    flowcharts: list[FlowchartDiagram] = Field(default_factory=list)
    disclaimer: str = (
        "Research aid only — not legal advice. Verify every statute, notification, "
        "amendment, and court order against official Government of India / Supreme Court PDFs."
    )
