"""Pydantic v2 schemas for balanced similar cases, strategy options & rule-based exposure."""

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class SimilarCasesRequest(BaseModel):
    """Parameters for discovering balanced comparable judgments."""

    limit: int = Field(default=12, ge=1, le=30)


class SimilarCaseItemResponse(BaseModel):
    """Single comparable judgment with similarities, differences & adverse/mixed bucket."""

    id: uuid.UUID
    judgment_id: uuid.UUID
    case_title: str
    neutral_citation: str | None
    decision_date: date | None
    disposal: str | None
    outcome_bucket: str
    similarity_score: float
    similarities: list[str]
    differences: list[str]
    arguments_accepted: list[str]
    arguments_rejected: list[str]
    relevant_paragraphs: list[int]
    subsequent_treatment_summary: str | None


class SimilarCasesReportResponse(BaseModel):
    """Balanced similar-case research grouped into favourable, unfavourable & mixed buckets."""

    case_id: uuid.UUID
    favourable: list[SimilarCaseItemResponse]
    unfavourable: list[SimilarCaseItemResponse]
    mixed: list[SimilarCaseItemResponse]
    disclaimer: str


class StrategyOptionResponse(BaseModel):
    """Single lawful strategy card including counterarguments and advocate questions."""

    key: str
    title: str
    legal_basis: str
    supporting_judgments: list[str]
    adverse_judgments: list[str]
    evidence_required: list[str]
    potential_objections: list[str]
    procedural_requirements: list[str]
    risks: list[str]
    missing_information: list[str]
    advocate_questions: list[str]


class CaseStrategyReportResponse(BaseModel):
    """Lawful multi-option strategy assessment with strictly qualitative strength labels."""

    id: uuid.UUID
    case_id: uuid.UUID
    qualitative_strength: str
    strength_factors: dict[str, Any]
    strategies: list[StrategyOptionResponse]
    safety_notice: str
    created_at: datetime


class RiskExposureRequest(BaseModel):
    """Optional verified financial claim parameters for deterministic civil math."""

    claimed_principal_inr: float | None = Field(default=None, ge=0.0)
    annual_interest_rate_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    duration_years: float = Field(default=0.0, ge=0.0, le=50.0)
    contractual_penalty_cap_inr: float = Field(default=0.0, ge=0.0)
    claimed_damages_inr: float = Field(default=0.0, ge=0.0)


class CaseExposureReportResponse(BaseModel):
    """Rule-based statutory & financial exposure + eligible remedies response."""

    id: uuid.UUID
    case_id: uuid.UUID
    applicable_date: date | None
    criminal_regime: str | None
    statutory_exposures: list[dict[str, Any]]
    minimum_exposure_summary: str
    historical_outcomes_summary: str
    maximum_exposure_summary: str
    civil_exposure: dict[str, Any] | None
    remedies: list[dict[str, Any]]
    calculation_notes: list[str]
    created_at: datetime
