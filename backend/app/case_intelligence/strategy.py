"""Lawful multi-option strategy engine and qualitative case strength assessment."""

from dataclasses import dataclass

from app.case_intelligence.models import OutcomeBucket, SimilarCaseResult, StrengthLabel
from app.cases.models import CaseWorkspace, EvidenceStatus, FactCategory


@dataclass(frozen=True)
class StrategyReportDraft:
    """Balanced multi-option strategy & non-numeric strength report."""

    qualitative_strength: str
    strength_factors: dict[str, object]
    strategies: list[dict[str, object]]
    safety_notice: str


def build_strategy_report(
    *,
    case: CaseWorkspace,
    similar_cases: list[SimilarCaseResult],
) -> StrategyReportDraft:
    """Assess qualitative strength and build 5 lawful options including opposing anticipation."""
    docs_count = len(case.documents)
    est_facts = [
        f
        for f in case.facts
        if f.fact_category
        in (FactCategory.DOCUMENT_ESTABLISHED.value, FactCategory.COURT_FOUND.value)
    ]
    disputed_facts = [f for f in case.facts if f.fact_category == FactCategory.DISPUTED.value]
    missing_ev = [
        e for e in case.evidence_items if e.evidence_status == EvidenceStatus.MISSING.value
    ]
    contradictory_ev = [
        e for e in case.evidence_items if e.evidence_status == EvidenceStatus.CONTRADICTORY.value
    ]
    missing_info = list(case.analyses[0].missing_information_json or []) if case.analyses else []

    fav_cases = [s for s in similar_cases if s.outcome_bucket == OutcomeBucket.FAVOURABLE.value]
    adv_cases = [s for s in similar_cases if s.outcome_bucket == OutcomeBucket.UNFAVOURABLE.value]
    mix_cases = [s for s in similar_cases if s.outcome_bucket == OutcomeBucket.MIXED.value]

    def _case_ref(s: SimilarCaseResult) -> str:
        cit = s.judgment.neutral_citation or s.judgment.reported_citation or s.judgment.case_number
        return f"{s.judgment.case_title} ({cit})"

    supporting_refs = [_case_ref(s) for s in fav_cases[:4]]
    adverse_refs = [_case_ref(s) for s in adv_cases[:4]]

    # Qualitative strength determination (ZERO fabricated win probabilities!)
    has_missing_incident = case.category == "criminal" and case.incident_date is None
    if docs_count == 0 or (len(case.facts) == 0 and has_missing_incident):
        strength = StrengthLabel.INSUFFICIENT_INFORMATION.value
    elif len(adv_cases) > len(fav_cases) or len(contradictory_ev) > 0 or len(disputed_facts) >= 2:
        strength = StrengthLabel.SIGNIFICANT_ADVERSE_ISSUES.value
    elif docs_count >= 2 and len(est_facts) >= 1 and len(missing_ev) == 0 and fav_cases:
        strength = StrengthLabel.STRONGLY_SUPPORTED.value
    else:
        strength = StrengthLabel.MODERATELY_SUPPORTED.value

    strength_factors: dict[str, object] = {
        "documentary_records_count": docs_count,
        "established_or_court_found_facts": len(est_facts),
        "disputed_facts_count": len(disputed_facts),
        "missing_evidence_count": len(missing_ev),
        "contradictory_evidence_count": len(contradictory_ev),
        "favourable_precedents_count": len(fav_cases),
        "unfavourable_precedents_count": len(adv_cases),
        "mixed_precedents_count": len(mix_cases),
        "jurisdiction_complete": bool(case.court_name and case.state),
        "limitation_status": "requires_date_verification" if missing_info else "tracked",
    }

    evidence_needed = [e.title for e in missing_ev] or [
        "Authenticated copies of core pleadings, notices, and orders."
    ]
    issue_titles = [iss.title for iss in case.issues]

    strategies: list[dict[str, object]] = [
        {
            "key": "strategy_a_primary",
            "title": "Strategy A: Primary Substantive Legal Grounds",
            "legal_basis": (
                f"Grounded in documented {case.category} record and {len(est_facts)} "
                "document/court-established fact(s)."
            ),
            "supporting_judgments": supporting_refs,
            "adverse_judgments": adverse_refs,
            "evidence_required": evidence_needed,
            "potential_objections": [
                (
                    "Opposing party may challenge admissibility or completeness of "
                    "unverified documents."
                ),
                *(
                    [f"Adverse precedent risk: {', '.join(adverse_refs[:2])}"]
                    if adverse_refs
                    else []
                ),
            ],
            "procedural_requirements": [
                f"Confirm court forum ({case.court_name or 'Forum TBC'}) and jurisdiction.",
                "Verify statutory notice compliance prior to hearing.",
            ],
            "risks": [
                "Reliance solely on uncorroborated assertions weakens judicial persuasion.",
                "Adverse precedents must be factually distinguished on record.",
            ],
            "missing_information": missing_info or ["Confirm latest stage/orders before filing."],
            "advocate_questions": [
                "Which document independently corroborates each core element of relief sought?",
                "How are the factual premises of adverse precedents distinguishable?",
            ],
        },
        {
            "key": "strategy_b_alternative",
            "title": "Strategy B: Alternative Statutory & Equitable Grounds",
            "legal_basis": (
                "Fallback statutory protections, proportionality, natural justice principles, "
                f"or partial relief grounded in {len(mix_cases)} mixed precedent(s)."
            ),
            "supporting_judgments": supporting_refs or [_case_ref(s) for s in mix_cases[:2]],
            "adverse_judgments": adverse_refs,
            "evidence_required": evidence_needed,
            "potential_objections": [
                "Maintainability of alternative relief if primary statutory remedy exists."
            ],
            "procedural_requirements": [
                "Plead alternative prayers distinctly without contradictory factual pleas."
            ],
            "risks": ["Diluting core claim if alternative grounds conflict with primary facts."],
            "missing_information": missing_info,
            "advocate_questions": [
                "Should alternative statutory relief be pleaded simultaneously or reserved?"
            ],
        },
        {
            "key": "strategy_c_procedural",
            "title": "Strategy C: Procedural Remedies, Jurisdiction & Limitation Challenges",
            "legal_basis": (
                "Limitation Act, 1963 timelines, territorial competence, procedural safeguards "
                f"(BNSS/BNS or CrPC/IPC per incident date), and detected issues: "
                f"{', '.join(issue_titles[:3]) or 'Standard procedural audit'}."
            ),
            "supporting_judgments": supporting_refs[:2],
            "adverse_judgments": adverse_refs[:2],
            "evidence_required": [
                "Certified copies of orders with stamp dates for limitation exclusion."
            ],
            "potential_objections": [
                "Delayed objections may be deemed waived depending on procedural stage."
            ],
            "procedural_requirements": [
                "Calculate strict limitation days from confirmed accrual/order date."
            ],
            "risks": ["Procedural dismissal without reaching merits if condonation is refused."],
            "missing_information": missing_info,
            "advocate_questions": [
                "Are certified-copy days clearly documented to establish limitation compliance?"
            ],
        },
        {
            "key": "strategy_d_adr",
            "title": "Strategy D: Settlement, Compounding & Mediation Options",
            "legal_basis": (
                "Mediation Act, 2023, Section 89 CPC civil settlement, Lok Adalat reference, or "
                "lawful statutory compounding where permitted."
            ),
            "supporting_judgments": [],
            "adverse_judgments": adverse_refs[:1],
            "evidence_required": ["Quantified claim/principal calculation and settlement mandate."],
            "potential_objections": [
                (
                    "Non-compoundable criminal charges cannot be settled privately "
                    "without court quashing."
                )
            ],
            "procedural_requirements": [
                "Confirm offence/claim compoundability and obtain written consent terms."
            ],
            "risks": ["Pre-trial disclosures during negotiation should remain without-prejudice."],
            "missing_information": ["Minimum acceptable settlement terms from client."],
            "advocate_questions": [
                "Is the dispute legally arbitrable, mediatable, or compoundable under statute?"
            ],
        },
        {
            "key": "strategy_e_opposing",
            "title": "Strategy E: Anticipated Opposing-Party Counterarguments",
            "legal_basis": (
                "Predicts opposing counsel submissions using adverse precedents, "
                f"disputed assertions, and {len(contradictory_ev)} flagged gap(s)."
            ),
            "supporting_judgments": [],
            "adverse_judgments": adverse_refs,
            "evidence_required": [
                "Rebuttal affidavits/documents directly answering each disputed assertion."
            ],
            "potential_objections": [
                (
                    "Threshold objections on maintainability, locus standi, or "
                    "alternative statutory appeal."
                ),
                *(
                    [f"Adverse judicial authority likely cited by opponent: {adverse_refs[0]}"]
                    if adverse_refs
                    else []
                ),
            ],
            "procedural_requirements": ["Prepare rebuttal authorities prior to arguments."],
            "risks": [
                "Unaddressed missing records or contradictory dates severely impact credibility."
            ],
            "missing_information": missing_info,
            "advocate_questions": [
                "How will counsel neutralize the strongest adverse precedent identified above?"
            ],
        },
    ]

    safety_notice = (
        "Lawful strategy analysis only: BharatLaw AI never suggests fabricating, altering, "
        "hiding, or destroying evidence. Qualitative strength labels indicate documentary and "
        "precedent balance—not a numerical probability or guarantee of court outcome."
    )
    return StrategyReportDraft(
        qualitative_strength=strength,
        strength_factors=strength_factors,
        strategies=strategies,
        safety_notice=safety_notice,
    )
