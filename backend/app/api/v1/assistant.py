"""Legal AI Assistant endpoints (/legal/ask, /legal/ask/stream, and /chat/sessions)."""

import uuid
from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.assistant.llm import get_llm_provider
from app.assistant.prompts import PROMPT_VERSION
from app.assistant.service import (
    ask_legal_question,
    get_owned_chat_session,
    list_user_chat_sessions,
    stream_legal_question_events,
)
from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.core.adapters import EmbeddingProvider, LLMProvider, RerankProvider, VectorStore
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.rag.embeddings import get_embedding_provider
from app.rag.keyword_search import SqlKeywordSearch
from app.rag.reranker import get_rerank_provider
from app.rag.vector_store import get_vector_store
from app.schemas.assistant import (
    AskRequest,
    AskResponse,
    ChatMessageResponse,
    ChatSessionDetailResponse,
    ChatSessionSummaryResponse,
    PaginatedChatSessionsResponse,
    StructuredLegalAnswerResponse,
    VerifiedCitationResponse,
)
from app.schemas.retrieval import QueryAnalysisResponse

assistant_router = APIRouter(tags=["legal-assistant"])


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "unknown"))


def get_llm_provider_dep(settings: Annotated[Settings, Depends(get_settings)]) -> LLMProvider:
    """Resolve configured self-hosted LLM provider."""
    return get_llm_provider(settings)


def _embedder_dep(settings: Annotated[Settings, Depends(get_settings)]) -> EmbeddingProvider:
    return get_embedding_provider(settings)


def _vector_dep(settings: Annotated[Settings, Depends(get_settings)]) -> VectorStore:
    return get_vector_store(settings)


def _reranker_dep(settings: Annotated[Settings, Depends(get_settings)]) -> RerankProvider:
    return get_rerank_provider(settings)


@assistant_router.post(
    "/legal/ask",
    response_model=AskResponse,
    summary="Ask a verified source-grounded Indian legal question",
)
async def post_legal_ask(
    payload: AskRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
    embedder: Annotated[EmbeddingProvider, Depends(_embedder_dep)],
    vector_store: Annotated[VectorStore, Depends(_vector_dep)],
    reranker: Annotated[RerankProvider, Depends(_reranker_dep)],
    llm: Annotated[LLMProvider, Depends(get_llm_provider_dep)],
) -> AskResponse:
    """Answer using hybrid retrieval, self-hosted LLM, and strict post-generation verification."""
    session, assistant_msg, retrieval, verified = await ask_legal_question(
        db,
        owner_id=current_user.id,
        query=payload.query,
        session_id=payload.session_id,
        embedder=embedder,
        vector_store=vector_store,
        keyword_search=SqlKeywordSearch(db),
        reranker=reranker,
        llm=llm,
        timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
        as_of_date=payload.as_of_date,
        source_type=payload.source_type,
        authority_level=payload.authority_level,
        court_level=payload.court_level,
        state=payload.state,
        top_k=payload.top_k,
        request_id=_request_id(request),
    )
    return AskResponse(
        session_id=session.id,
        message_id=assistant_msg.id,
        analysis=QueryAnalysisResponse(**asdict(retrieval.analysis)),
        answer=StructuredLegalAnswerResponse(**asdict(verified.answer)),
        citations=[VerifiedCitationResponse(**asdict(c)) for c in verified.citations],
        verification_status=verified.verification_status,
        warnings=verified.warnings,
        prompt_version=PROMPT_VERSION,
        model_name=str(getattr(llm, "model_name", "configured-open-weight-llm")),
    )


@assistant_router.post(
    "/legal/ask/stream",
    summary="Stream grounded legal Q&A tokens via Server-Sent Events followed by verified payload",
)
async def post_legal_ask_stream(
    payload: AskRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    embedder: Annotated[EmbeddingProvider, Depends(_embedder_dep)],
    vector_store: Annotated[VectorStore, Depends(_vector_dep)],
    reranker: Annotated[RerankProvider, Depends(_reranker_dep)],
    llm: Annotated[LLMProvider, Depends(get_llm_provider_dep)],
) -> StreamingResponse:
    """Stream SSE events: analysis, token chunks, verified structured answer, and done."""
    event_iter = stream_legal_question_events(
        db,
        owner_id=current_user.id,
        query=payload.query,
        session_id=payload.session_id,
        embedder=embedder,
        vector_store=vector_store,
        keyword_search=SqlKeywordSearch(db),
        reranker=reranker,
        llm=llm,
        as_of_date=payload.as_of_date,
        source_type=payload.source_type,
        authority_level=payload.authority_level,
        court_level=payload.court_level,
        state=payload.state,
        top_k=payload.top_k,
        request_id=_request_id(request),
    )
    return StreamingResponse(event_iter, media_type="text/event-stream")


@assistant_router.get(
    "/chat/sessions",
    response_model=PaginatedChatSessionsResponse,
    summary="List private legal assistant chat sessions for the current user",
)
def list_chat_sessions(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> PaginatedChatSessionsResponse:
    """Return owner-isolated chat session history."""
    items, total = list_user_chat_sessions(
        db,
        owner_id=current_user.id,
        page=page,
        page_size=page_size,
    )
    return PaginatedChatSessionsResponse(
        items=[ChatSessionSummaryResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@assistant_router.get(
    "/chat/sessions/{session_id}",
    response_model=ChatSessionDetailResponse,
    summary="Retrieve full turn history of an owned legal chat session",
)
def get_chat_session_detail(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChatSessionDetailResponse:
    """Load an owned chat session and all stored user/assistant turns."""
    session = get_owned_chat_session(db, session_id=session_id, owner_id=current_user.id)
    return ChatSessionDetailResponse(
        session=ChatSessionSummaryResponse.model_validate(session),
        messages=[ChatMessageResponse.model_validate(m) for m in session.messages],
    )
