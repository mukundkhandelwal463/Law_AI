"""Deterministic rule-based penalty, civil exposure & remedies calculator (NO LLM math)."""

import re
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.case_intelligence.models import SimilarCaseResult
from app.cases.models import CaseWorkspace
from app.legal.models import VISIBLE_ACT_STATUSES, Act, Provision
from app.legal.service import assess_criminal_code_regime, resolve_provision_version

_SEC_REF_RE = re.compile(r"\bSection(?:s)?\s+(\d+[A-Z]?)\b", re.IGNORECASE)


@dataclass(frozen=True)
class CivilExposureInputs:
    """Optional verified financial inputs supplied cleanly for deterministic math."""

    claimed_principal_inr: float | None = None
    annual_interest_rate_pct: float = 0.0
    duration_years: float = 0.0
    contractual_penalty_cap_inr: float = 0.0
    claimed_damages_inr: float = 0.0


@dataclass(frozen=True)
class ExposureReportDraft:
    """Rule-based statutory/civil exposure & remedies result."""

    applicable_date: date | None
    criminal_regime: str | None
    statutory_exposures: list[dict[str, object]]
    minimum_exposure_summary: str
    historical_outcomes_summary: str
    maximum_exposure_summary: str
    civil_exposure: dict[str, object]
    remedies: list[dict[str, object]]
    calculation_notes: list[str] = field(default_factory=list)


def _extract_candidate_sections(case: CaseWorkspace) -> list[str]:
    blob_parts = [case.summary or "", case.relief_sought or ""]
    for doc in case.documents:
        if doc.extracted_text:
            blob_parts.append(doc.extracted_text[:6000])
    for iss in case.issues:
        for prov in iss.applicable_provisions or []:
            blob_parts.append(str(prov))
    found = {m.upper() for m in _SEC_REF_RE.findall(" ".join(blob_parts))}
    return sorted(found)


def compute_rule_based_exposure(
    db: Session,
    *,
    case: CaseWorkspace,
    similar_cases: list[SimilarCaseResult],
    civil_inputs: CivilExposureInputs,
) -> ExposureReportDraft:
    """Compute statutory penalties and civil financial sums strictly from stored DB rules."""
    applicable_date = case.incident_date
    notes: list[str] = []
    regime_info = (
        assess_criminal_code_regime(applicable_date) if case.category == "criminal" else None
    )
    criminal_regime = regime_info.regime if regime_info else None

    if case.category == "criminal" and applicable_date is None:
        notes.append(
            "Criminal incident date unspecified: verify offence date against 2024-07-01 cutoff "
            "before relying on IPC vs BNS penalty ceilings."
        )

    section_nums = _extract_candidate_sections(case)
    statutory_rows: list[dict[str, object]] = []
    min_years_list: list[float] = []
    max_years_list: list[float] = []
    min_fines: list[float] = []
    max_fines: list[float] = []

    if section_nums:
        provs = (
            db.execute(
                select(Provision)
                .join(Act, Act.id == Provision.act_id)
                .options(joinedload(Provision.versions), joinedload(Provision.act))
                .where(
                    Act.status.in_(VISIBLE_ACT_STATUSES),
                    Provision.number.in_(section_nums),
                )
            )
            .unique()
            .scalars()
            .all()
        )
        for prov in provs:
            res = resolve_provision_version(list(prov.versions), applicable_date)
            if res.version is None:
                continue
            ver = res.version
            meta = ver.penalty_metadata or {}
            imp_min = meta.get("imprisonment_min_years")
            imp_max = meta.get("imprisonment_max_years")
            f_min = meta.get("fine_min_inr")
            f_max = meta.get("fine_max_inr")

            has_rule = any(v is not None for v in (imp_min, imp_max, f_min, f_max))
            if isinstance(imp_min, (int, float)):
                min_years_list.append(float(imp_min))
            if isinstance(imp_max, (int, float)):
                max_years_list.append(float(imp_max))
            if isinstance(f_min, (int, float)):
                min_fines.append(float(f_min))
            if isinstance(f_max, (int, float)):
                max_fines.append(float(f_max))

            statutory_rows.append(
                {
                    "act_title": prov.act.short_title,
                    "section_number": prov.number,
                    "heading": prov.heading,
                    "effective_from": (
                        ver.effective_from.isoformat() if ver.effective_from else None
                    ),
                    "effective_to": ver.effective_to.isoformat() if ver.effective_to else None,
                    "imprisonment_min_years": imp_min,
                    "imprisonment_max_years": imp_max,
                    "fine_min_inr": f_min,
                    "fine_max_inr": f_max,
                    "bail_classification": meta.get("bail_classification"),
                    "cognizable": meta.get("cognizable"),
                    "conditions_note": meta.get("conditions_note"),
                    "historical_status": res.historical_status,
                    "rule_source": (
                        "deterministic_provision_metadata" if has_rule else "statutory_rule_missing"
                    ),
                }
            )

    # 3 Explicit Analytical Scenarios
    if statutory_rows and (min_years_list or min_fines):
        min_imp_str = f"{min(min_years_list):g} yr(s)" if min_years_list else "No statutory minimum"
        min_fine_str = (
            f"INR {sum(min_fines):,.2f}" if min_fines else "Court discretion / none fixed"
        )
        min_summary = (
            f"Minimum statutory exposure (determinable provisions): Imprisonment >= {min_imp_str}; "
            f"Minimum cumulative fine = {min_fine_str}."
        )
    else:
        min_summary = (
            "Minimum statutory exposure cannot be fixed quantitatively because matching "
            "provisions either prescribe judicial discretion or lack structured penalty metadata."
        )

    if statutory_rows and (max_years_list or max_fines):
        max_imp_str = (
            f"{max(max_years_list):g} yr(s) concurrent / "
            f"{sum(max_years_list):g} yr(s) consecutive ceiling"
            if max_years_list
            else "Check statute text"
        )
        max_fine_str = (
            f"INR {sum(max_fines):,.2f}" if max_fines else "Statutory discretion / unlimited"
        )
        max_summary = (
            f"Maximum statutory ceiling across {len(statutory_rows)} resolved provision(s): "
            f"Imprisonment up to {max_imp_str}; Cumulative statutory fine ceiling = {max_fine_str}."
        )
    else:
        max_summary = (
            "Maximum statutory ceiling uncomputed: upload/seed verified statutory sections with "
            "structured penalty metadata matching the incident date."
        )

    disposals = [s.judgment.disposal for s in similar_cases if s.judgment.disposal]
    if similar_cases:
        hist_summary = (
            f"Observed outcomes across {len(similar_cases)} comparable judgment(s): "
            f"{', '.join(disposals) or 'See detailed precedent records'}. "
            "Historical judicial awards/sentences often differ from statutory ceilings."
        )
    else:
        hist_summary = (
            "No comparable historical judgments matched in the local corpus yet to compare "
            "typical sentencing/award patterns against statutory ceilings."
        )

    # Deterministic civil math (exact arithmetic, zero LLM calculation)
    principal = float(civil_inputs.claimed_principal_inr or 0.0)
    rate = float(civil_inputs.annual_interest_rate_pct or 0.0)
    years = float(civil_inputs.duration_years or 0.0)
    penalty_cap = float(civil_inputs.contractual_penalty_cap_inr or 0.0)
    damages = float(civil_inputs.claimed_damages_inr or 0.0)
    est_interest = round(principal * (rate / 100.0) * years, 2)
    civil_total = round(principal + est_interest + penalty_cap + damages, 2)
    civil_exposure: dict[str, object] = {
        "claimed_principal_inr": (
            principal if civil_inputs.claimed_principal_inr is not None else None
        ),
        "annual_interest_rate_pct": rate,
        "duration_years": years,
        "estimated_simple_interest_inr": est_interest,
        "contractual_penalty_cap_inr": penalty_cap,
        "claimed_damages_inr": damages,
        "total_computed_civil_exposure_inr": civil_total,
        "note": (
            "Award of pendente lite interest, liquidated damages (Section 74 Contract Act), and "
            "court costs remains subject to judicial proof of actual loss."
        ),
    }

    # Eligible Remedies Matrix based on category & stage
    remedies: list[dict[str, object]] = []
    if case.category == "criminal":
        bail_code = (
            "BNSS Sections 480–483"
            if criminal_regime == "new_codes"
            else "CrPC Sections 437–439 / BNSS Savings Sec 531"
        )
        remedies.extend(
            [
                {
                    "remedy_type": "Regular or Anticipatory Bail",
                    "eligibility": (
                        "Depends on bailable/non-bailable status & custody apprehension."
                    ),
                    "legal_basis": bail_code,
                    "limitation_note": "No fixed statutory bar prior to trial/custody resolution.",
                    "jurisdiction": case.court_name or "Sessions Court / High Court",
                    "procedure": "File bail application with FIR copy and personal bond sureties.",
                    "risks": (
                        "Bail conditions, travel restrictions, or rejection in serious offences."
                    ),
                },
                {
                    "remedy_type": "High Court Quashing Petition",
                    "eligibility": (
                        "Where FIR discloses no prima facie offence or abuse of process."
                    ),
                    "legal_basis": "Section 528 BNSS / Section 482 CrPC & Article 226 Constitution",
                    "limitation_note": "Promptly at pre-cognizance or charge-sheet stage.",
                    "jurisdiction": f"High Court ({case.state or 'Jurisdictional State'})",
                    "procedure": (
                        "File quashing petition enclosing FIR, charge sheet & settlement."
                    ),
                    "risks": "Courts rarely quash disputed questions of fact requiring trial.",
                },
            ]
        )
    else:
        remedies.extend(
            [
                {
                    "remedy_type": "Interim Injunction / Stay",
                    "eligibility": "Prima facie case, balance of convenience & irreparable injury.",
                    "legal_basis": "Order XXXIX Rules 1–2 CPC / Specific Relief Act, 1963",
                    "limitation_note": "Immediate relief pending main suit adjudication.",
                    "jurisdiction": case.court_name or "Civil Court / Commercial Court",
                    "procedure": ("Move interlocutory application alongside plaint and affidavit."),
                    "risks": "Adverse cost orders if prima facie claim fails on suppression.",
                },
                {
                    "remedy_type": "Pre-Institution Mediation / ADR",
                    "eligibility": (
                        "Commercial and civil disputes suitable for negotiated settlement."
                    ),
                    "legal_basis": "Mediation Act, 2023 / Section 12A Commercial Courts Act",
                    "limitation_note": (
                        "Mandatory prior step in specified commercial suits absent urgency."
                    ),
                    "jurisdiction": "District Legal Services Authority / Mediation Centre",
                    "procedure": "Submit mediation request with claim summary.",
                    "risks": (
                        "Opponent non-participation terminates mediation with non-starter report."
                    ),
                },
            ]
        )

    notes.append(
        "All financial and statutory sentencing numbers derive deterministically from database "
        "rules and user inputs—never free-form LLM arithmetic."
    )
    return ExposureReportDraft(
        applicable_date=applicable_date,
        criminal_regime=criminal_regime,
        statutory_exposures=statutory_rows,
        minimum_exposure_summary=min_summary,
        historical_outcomes_summary=hist_summary,
        maximum_exposure_summary=max_summary,
        civil_exposure=civil_exposure,
        remedies=remedies,
        calculation_notes=notes,
    )
