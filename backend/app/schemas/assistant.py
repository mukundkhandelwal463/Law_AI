"""Pydantic v2 schemas for Legal AI Assistant Q&A and private chat history."""

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.retrieval import QueryAnalysisResponse


class AskRequest(BaseModel):
    """Grounded legal Q&A request."""

    query: str = Field(min_length=2, max_length=2000)
    session_id: uuid.UUID | None = None
    as_of_date: date | None = None
    source_type: str | None = None
    authority_level: str | None = None
    court_level: str | None = None
    state: str | None = None
    top_k: int = Field(default=8, ge=1, le=20)


class VerifiedCitationResponse(BaseModel):
    """Citation checked against approved chunks and stored verbatim quotes."""

    chunk_id: str
    document_id: str
    title: str
    source_type: str
    authority_level: str
    heading_path: str
    citation_label: str | None
    quoted_text: str
    quote_verified: bool
    para_from: int | None
    para_to: int | None
    page_from: int | None
    page_to: int | None
    source_url: str | None


class StructuredLegalAnswerResponse(BaseModel):
    """Structured sections clearly separating primary law, judgments, and commentary."""

    abstained: bool
    direct_answer: str
    applicable_provisions: str
    relevant_judgments: str
    current_legal_position: str
    secondary_commentary: str
    limitations: str
    rejected_citations_count: int = 0
    unverified_quotes_stripped: int = 0


class AskResponse(BaseModel):
    """Complete verified AI answer returned to the user."""

    session_id: uuid.UUID
    message_id: uuid.UUID
    analysis: QueryAnalysisResponse
    answer: StructuredLegalAnswerResponse
    citations: list[VerifiedCitationResponse]
    verification_status: str
    warnings: list[str]
    prompt_version: str
    model_name: str


class ChatSessionSummaryResponse(BaseModel):
    """Summary metadata for a user's private chat session."""

    id: uuid.UUID
    owner_id: uuid.UUID
    case_id: uuid.UUID | None
    title: str
    as_of_date: date | None
    language: str
    prompt_version: str
    model_name: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class PaginatedChatSessionsResponse(BaseModel):
    """Paginated chat session history."""

    items: list[ChatSessionSummaryResponse]
    total: int
    page: int
    page_size: int


class ChatMessageResponse(BaseModel):
    """Stored message turn inside a private chat session."""

    id: uuid.UUID
    session_id: uuid.UUID
    role: str
    content: str
    structured_answer_json: dict[str, Any] | None
    citations_json: list[dict[str, Any]] | None
    warnings_json: list[str] | None
    verification_status: str
    prompt_version: str | None
    model_name: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatSessionDetailResponse(BaseModel):
    """Full conversation history for an owned chat session."""

    session: ChatSessionSummaryResponse
    messages: list[ChatMessageResponse]
