"""Owner-isolated Case Intelligence orchestration service."""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from app.auth.audit import record_audit_log
from app.case_intelligence.exposure import CivilExposureInputs, compute_rule_based_exposure
from app.case_intelligence.models import (
    CaseExposureAssessment,
    CaseStrategyAssessment,
    SimilarCaseResult,
)
from app.case_intelligence.similar import discover_similar_precedents
from app.case_intelligence.strategy import build_strategy_report
from app.cases.service import get_owned_case


def generate_similar_cases(
    db: Session,
    *,
    case_id: uuid.UUID,
    owner_id: uuid.UUID,
    limit: int = 12,
    request_id: str = "unknown",
) -> list[SimilarCaseResult]:
    """Compute and persist balanced favourable/adverse/mixed precedents for an owned case."""
    case = get_owned_case(db, case_id=case_id, owner_id=owner_id, load_children=True)
    candidates = discover_similar_precedents(db, case=case, limit=limit)

    db.execute(
        delete(SimilarCaseResult).where(
            SimilarCaseResult.case_id == case.id,
            SimilarCaseResult.owner_id == owner_id,
        )
    )

    for cand in candidates:
        db.add(
            SimilarCaseResult(
                owner_id=owner_id,
                case_id=case.id,
                judgment_id=cand.judgment_id,
                outcome_bucket=cand.outcome_bucket,
                similarity_score=cand.similarity_score,
                similarities=cand.similarities,
                differences=cand.differences,
                arguments_accepted=cand.arguments_accepted,
                arguments_rejected=cand.arguments_rejected,
                relevant_paragraphs=cand.relevant_paragraphs,
                subsequent_treatment_summary=cand.subsequent_treatment_summary,
            )
        )

    record_audit_log(
        db,
        actor_id=owner_id,
        action="case_intelligence.similar_cases",
        entity="case",
        entity_id=str(case.id),
        after={"matches_count": len(candidates)},
        request_id=request_id,
    )
    db.commit()
    db.expire_all()
    rows = (
        db.execute(
            select(SimilarCaseResult)
            .options(joinedload(SimilarCaseResult.judgment))
            .where(
                SimilarCaseResult.case_id == case.id,
                SimilarCaseResult.owner_id == owner_id,
            )
            .order_by(SimilarCaseResult.similarity_score.desc())
        )
        .unique()
        .scalars()
        .all()
    )
    return list(rows)


def generate_case_strategy(
    db: Session,
    *,
    case_id: uuid.UUID,
    owner_id: uuid.UUID,
    request_id: str = "unknown",
) -> CaseStrategyAssessment:
    """Build and persist multi-option lawful strategies and qualitative strength assessment."""
    case = get_owned_case(db, case_id=case_id, owner_id=owner_id, load_children=True)
    existing_sim = (
        db.execute(
            select(SimilarCaseResult)
            .options(joinedload(SimilarCaseResult.judgment))
            .where(
                SimilarCaseResult.case_id == case.id,
                SimilarCaseResult.owner_id == owner_id,
            )
        )
        .unique()
        .scalars()
        .all()
    )
    sim_list = list(existing_sim)
    if not sim_list:
        sim_list = generate_similar_cases(
            db,
            case_id=case.id,
            owner_id=owner_id,
            request_id=request_id,
        )

    draft = build_strategy_report(case=case, similar_cases=sim_list)
    db.execute(
        delete(CaseStrategyAssessment).where(
            CaseStrategyAssessment.case_id == case.id,
            CaseStrategyAssessment.owner_id == owner_id,
        )
    )
    record = CaseStrategyAssessment(
        owner_id=owner_id,
        case_id=case.id,
        qualitative_strength=draft.qualitative_strength,
        strength_factors_json=draft.strength_factors,
        strategies_json=draft.strategies,
        safety_notice=draft.safety_notice,
    )
    db.add(record)
    record_audit_log(
        db,
        actor_id=owner_id,
        action="case_intelligence.strategy",
        entity="case",
        entity_id=str(case.id),
        after={"qualitative_strength": draft.qualitative_strength},
        request_id=request_id,
    )
    db.commit()
    db.expire_all()
    db.refresh(record)
    return record


def generate_risk_exposure(
    db: Session,
    *,
    case_id: uuid.UUID,
    owner_id: uuid.UUID,
    civil_inputs: CivilExposureInputs,
    request_id: str = "unknown",
) -> CaseExposureAssessment:
    """Compute and persist rule-based penalty, civil exposure, and legal remedies."""
    case = get_owned_case(db, case_id=case_id, owner_id=owner_id, load_children=True)
    sim_list = list(
        db.execute(
            select(SimilarCaseResult)
            .options(joinedload(SimilarCaseResult.judgment))
            .where(
                SimilarCaseResult.case_id == case.id,
                SimilarCaseResult.owner_id == owner_id,
            )
        )
        .unique()
        .scalars()
        .all()
    )
    draft = compute_rule_based_exposure(
        db,
        case=case,
        similar_cases=sim_list,
        civil_inputs=civil_inputs,
    )
    db.execute(
        delete(CaseExposureAssessment).where(
            CaseExposureAssessment.case_id == case.id,
            CaseExposureAssessment.owner_id == owner_id,
        )
    )
    record = CaseExposureAssessment(
        owner_id=owner_id,
        case_id=case.id,
        applicable_date=draft.applicable_date,
        criminal_regime=draft.criminal_regime,
        statutory_exposures_json=draft.statutory_exposures,
        minimum_exposure_summary=draft.minimum_exposure_summary,
        historical_outcomes_summary=draft.historical_outcomes_summary,
        maximum_exposure_summary=draft.maximum_exposure_summary,
        civil_exposure_json=draft.civil_exposure,
        remedies_json=draft.remedies,
        calculation_notes_json=draft.calculation_notes,
    )
    db.add(record)
    record_audit_log(
        db,
        actor_id=owner_id,
        action="case_intelligence.risk_exposure",
        entity="case",
        entity_id=str(case.id),
        after={"statutory_rules_resolved": len(draft.statutory_exposures)},
        request_id=request_id,
    )
    db.commit()
    db.expire_all()
    db.refresh(record)
    return record
