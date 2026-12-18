"""Phase 9 endpoints: similar precedents, lawful strategies & rule-based exposure."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.case_intelligence.exposure import CivilExposureInputs
from app.case_intelligence.models import OutcomeBucket, SimilarCaseResult
from app.case_intelligence.service import (
    generate_case_strategy,
    generate_risk_exposure,
    generate_similar_cases,
)
from app.db.session import get_db
from app.schemas.case_intelligence import (
    CaseExposureReportResponse,
    CaseStrategyReportResponse,
    RiskExposureRequest,
    SimilarCaseItemResponse,
    SimilarCasesReportResponse,
    SimilarCasesRequest,
    StrategyOptionResponse,
)

case_intelligence_router = APIRouter(prefix="/cases", tags=["case-intelligence"])


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "unknown"))


def _to_similar_item(row: SimilarCaseResult) -> SimilarCaseItemResponse:
    j = row.judgment
    return SimilarCaseItemResponse(
        id=row.id,
        judgment_id=row.judgment_id,
        case_title=j.case_title,
        neutral_citation=j.neutral_citation or j.reported_citation or j.case_number,
        decision_date=j.decision_date,
        disposal=j.disposal,
        outcome_bucket=row.outcome_bucket,
        similarity_score=row.similarity_score,
        similarities=list(row.similarities or []),
        differences=list(row.differences or []),
        arguments_accepted=list(row.arguments_accepted or []),
        arguments_rejected=list(row.arguments_rejected or []),
        relevant_paragraphs=list(row.relevant_paragraphs or []),
        subsequent_treatment_summary=row.subsequent_treatment_summary,
    )


@case_intelligence_router.post(
    "/{case_id}/similar-cases",
    response_model=SimilarCasesReportResponse,
    summary="Discover favourable, unfavourable (adverse), and mixed precedents for owned case",
)
def post_similar_cases(
    case_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    payload: SimilarCasesRequest | None = None,
) -> SimilarCasesReportResponse:
    """Search verified judgments and bucket outcomes cleanly without win-probability claims."""
    limit = payload.limit if payload else 12
    rows = generate_similar_cases(
        db,
        case_id=case_id,
        owner_id=current_user.id,
        limit=limit,
        request_id=_request_id(request),
    )
    items = [_to_similar_item(r) for r in rows]
    return SimilarCasesReportResponse(
        case_id=case_id,
        favourable=[i for i in items if i.outcome_bucket == OutcomeBucket.FAVOURABLE.value],
        unfavourable=[i for i in items if i.outcome_bucket == OutcomeBucket.UNFAVOURABLE.value],
        mixed=[i for i in items if i.outcome_bucket == OutcomeBucket.MIXED.value],
        disclaimer=(
            "Similarity scores measure legal/factual overlap only and NEVER represent "
            "probability of success. Always review unfavourable/adverse precedents carefully."
        ),
    )


@case_intelligence_router.post(
    "/{case_id}/strategy",
    response_model=CaseStrategyReportResponse,
    summary="Generate 5 lawful strategic options and qualitative strength assessment",
)
def post_case_strategy(
    case_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> CaseStrategyReportResponse:
    """Produce balanced lawful strategy pathways and qualitative evidence strength."""
    record = generate_case_strategy(
        db,
        case_id=case_id,
        owner_id=current_user.id,
        request_id=_request_id(request),
    )
    return CaseStrategyReportResponse(
        id=record.id,
        case_id=record.case_id,
        qualitative_strength=record.qualitative_strength,
        strength_factors=dict(record.strength_factors_json or {}),
        strategies=[StrategyOptionResponse(**opt) for opt in record.strategies_json],
        safety_notice=record.safety_notice,
        created_at=record.created_at,
    )


@case_intelligence_router.post(
    "/{case_id}/risk-analysis",
    response_model=CaseExposureReportResponse,
    summary="Compute deterministic rule-based statutory penalty, civil exposure & remedies",
)
def post_risk_analysis(
    case_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    payload: RiskExposureRequest | None = None,
) -> CaseExposureReportResponse:
    """Calculate statutory ceilings, civil exposure, and remedies using DB rules only."""
    req = payload or RiskExposureRequest()
    record = generate_risk_exposure(
        db,
        case_id=case_id,
        owner_id=current_user.id,
        civil_inputs=CivilExposureInputs(
            claimed_principal_inr=req.claimed_principal_inr,
            annual_interest_rate_pct=req.annual_interest_rate_pct,
            duration_years=req.duration_years,
            contractual_penalty_cap_inr=req.contractual_penalty_cap_inr,
            claimed_damages_inr=req.claimed_damages_inr,
        ),
        request_id=_request_id(request),
    )
    return CaseExposureReportResponse(
        id=record.id,
        case_id=record.case_id,
        applicable_date=record.applicable_date,
        criminal_regime=record.criminal_regime,
        statutory_exposures=list(record.statutory_exposures_json or []),
        minimum_exposure_summary=record.minimum_exposure_summary,
        historical_outcomes_summary=record.historical_outcomes_summary,
        maximum_exposure_summary=record.maximum_exposure_summary,
        civil_exposure=record.civil_exposure_json,
        remedies=list(record.remedies_json or []),
        calculation_notes=list(record.calculation_notes_json or []),
        created_at=record.created_at,
    )
