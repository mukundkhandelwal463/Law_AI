"""Orchestration service for verified, owner-isolated legal AI Q&A and streaming."""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from dataclasses import asdict
from datetime import date

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.assistant.models import AnswerVerificationStatus, ChatMessage, ChatRole, ChatSession
from app.assistant.prompts import PROMPT_VERSION, build_legal_qa_prompts
from app.assistant.verifier import VerifiedAssistantOutcome, verify_and_assemble_answer
from app.auth.audit import record_audit_log
from app.core.adapters import (
    EmbeddingProvider,
    KeywordSearch,
    LLMProvider,
    RerankProvider,
    VectorStore,
)
from app.core.errors import AppError
from app.rag.retriever import RetrievalOutcome, retrieve_hybrid


def _resolve_or_create_session(
    db: Session,
    *,
    owner_id: uuid.UUID,
    session_id: uuid.UUID | None,
    title_seed: str,
    as_of_date: date | None,
    language: str,
    model_name: str,
) -> tuple[ChatSession, list[tuple[str, str]]]:
    """Load an owned ChatSession or create one; block cross-owner access with 403."""
    if session_id is not None:
        session = (
            db.execute(
                select(ChatSession)
                .options(joinedload(ChatSession.messages))
                .where(ChatSession.id == session_id)
            )
            .unique()
            .scalar_one_or_none()
        )
        if session is None:
            raise AppError(
                code="chat_session_not_found",
                message="Chat session not found.",
                status_code=404,
            )
        if session.owner_id != owner_id:
            raise AppError(
                code="forbidden_chat_session",
                message="You do not have permission to access this chat session.",
                status_code=403,
            )
        history = [(m.role, m.content) for m in session.messages]
        return session, history

    clean_title = title_seed.strip()[:120] or "Legal Research Consultation"
    session = ChatSession(
        owner_id=owner_id,
        title=clean_title,
        as_of_date=as_of_date,
        language=language,
        prompt_version=PROMPT_VERSION,
        model_name=model_name,
    )
    db.add(session)
    db.flush()
    return session, []


def _persist_turn(
    db: Session,
    *,
    session: ChatSession,
    owner_id: uuid.UUID,
    query: str,
    verified: VerifiedAssistantOutcome,
    model_name: str,
    request_id: str,
) -> tuple[ChatMessage, ChatMessage]:
    user_msg = ChatMessage(
        session_id=session.id,
        owner_id=owner_id,
        role=ChatRole.USER.value,
        content=query.strip(),
        verification_status=AnswerVerificationStatus.USER_QUERY.value,
    )
    db.add(user_msg)

    answer_dict = asdict(verified.answer)
    citations_list = [asdict(c) for c in verified.citations]
    assistant_msg = ChatMessage(
        session_id=session.id,
        owner_id=owner_id,
        role=ChatRole.ASSISTANT.value,
        content=verified.answer.direct_answer,
        structured_answer_json=answer_dict,
        citations_json=citations_list,
        warnings_json=verified.warnings,
        verification_status=verified.verification_status,
        prompt_version=PROMPT_VERSION,
        model_name=model_name,
    )
    db.add(assistant_msg)
    db.flush()

    record_audit_log(
        db,
        actor_id=owner_id,
        action="assistant.legal_ask",
        entity="chat_session",
        entity_id=str(session.id),
        after={
            "verification_status": verified.verification_status,
            "citations_count": len(citations_list),
            "prompt_version": PROMPT_VERSION,
        },
        request_id=request_id,
    )
    db.commit()
    db.refresh(session)
    db.refresh(assistant_msg)
    return user_msg, assistant_msg


async def prepare_retrieval_and_prompts(
    db: Session,
    *,
    owner_id: uuid.UUID,
    query: str,
    session_id: uuid.UUID | None,
    embedder: EmbeddingProvider,
    vector_store: VectorStore,
    keyword_search: KeywordSearch,
    reranker: RerankProvider,
    llm_model_name: str,
    as_of_date: date | None = None,
    source_type: str | None = None,
    authority_level: str | None = None,
    court_level: str | None = None,
    state: str | None = None,
    top_k: int = 8,
) -> tuple[ChatSession, RetrievalOutcome, str, str]:
    """Run hybrid retrieval and assemble hardened prompts with full chat-context memory."""
    session, prior_turns = _resolve_or_create_session(
        db,
        owner_id=owner_id,
        session_id=session_id,
        title_seed=query,
        as_of_date=as_of_date,
        language="en",
        model_name=llm_model_name,
    )
    # Enrich short follow-up questions with recent chat context (like ChatGPT / Gemini)
    retrieval_query = query.strip()
    if prior_turns and len(retrieval_query.split()) <= 12:
        prev_user = next(
            (
                txt
                for role, txt in reversed(prior_turns)
                if role == ChatRole.USER.value and txt.strip()
            ),
            "",
        )
        if prev_user:
            retrieval_query = f"{prev_user[:420]} {retrieval_query}".strip()

    retrieval = await retrieve_hybrid(
        db,
        query=retrieval_query,
        embedder=embedder,
        vector_store=vector_store,
        keyword_search=keyword_search,
        reranker=reranker,
        as_of_date=as_of_date or session.as_of_date,
        source_type=source_type,
        authority_level=authority_level,
        court_level=court_level,
        state=state,
        top_k=top_k,
    )
    effective_as_of = retrieval.analysis.detected_event_date or session.as_of_date
    if effective_as_of and session.as_of_date is None:
        session.as_of_date = effective_as_of
    system_prompt, user_prompt = build_legal_qa_prompts(
        query=query,
        outcome=retrieval,
        as_of_date=effective_as_of,
        prior_turns=prior_turns,
    )
    return session, retrieval, system_prompt, user_prompt


async def ask_legal_question(
    db: Session,
    *,
    owner_id: uuid.UUID,
    query: str,
    session_id: uuid.UUID | None,
    embedder: EmbeddingProvider,
    vector_store: VectorStore,
    keyword_search: KeywordSearch,
    reranker: RerankProvider,
    llm: LLMProvider,
    timeout_seconds: float,
    as_of_date: date | None = None,
    source_type: str | None = None,
    authority_level: str | None = None,
    court_level: str | None = None,
    state: str | None = None,
    top_k: int = 8,
    request_id: str = "ask",
) -> tuple[ChatSession, ChatMessage, RetrievalOutcome, VerifiedAssistantOutcome]:
    """Execute grounded RAG + self-hosted LLM synthesis + strict citation verification."""
    model_name = str(getattr(llm, "model_name", "configured-open-weight-llm"))
    session, retrieval, system_prompt, user_prompt = await prepare_retrieval_and_prompts(
        db,
        owner_id=owner_id,
        query=query,
        session_id=session_id,
        embedder=embedder,
        vector_store=vector_store,
        keyword_search=keyword_search,
        reranker=reranker,
        llm_model_name=model_name,
        as_of_date=as_of_date,
        source_type=source_type,
        authority_level=authority_level,
        court_level=court_level,
        state=state,
        top_k=top_k,
    )

    try:
        raw_output = await asyncio.wait_for(
            llm.generate(system_prompt, user_prompt),
            timeout=timeout_seconds,
        )
    except (TimeoutError, httpx.HTTPError) as exc:
        db.rollback()
        raise AppError(
            code="llm_unavailable",
            message=f"Self-hosted LLM inference failed or timed out ({type(exc).__name__}).",
            status_code=503,
        ) from exc

    verified = verify_and_assemble_answer(
        db,
        raw_llm_output=raw_output,
        retrieval_outcome=retrieval,
    )
    persisted_model_name = model_name
    if bool(getattr(llm, "last_fallback_used", False)):
        reason = str(getattr(llm, "last_fallback_reason", None) or "LLM unavailable")
        persisted_model_name = f"{model_name} (fallback-no-llm)"
        verified.warnings.insert(
            0,
            f"Offline LLM fallback active ({reason}): local Ollama did not respond; "
            "showing deterministic source-extract synthesis instead of model reasoning.",
        )
    _user_msg, assistant_msg = _persist_turn(
        db,
        session=session,
        owner_id=owner_id,
        query=query,
        verified=verified,
        model_name=persisted_model_name,
        request_id=request_id,
    )
    return session, assistant_msg, retrieval, verified


async def stream_legal_question_events(
    db: Session,
    *,
    owner_id: uuid.UUID,
    query: str,
    session_id: uuid.UUID | None,
    embedder: EmbeddingProvider,
    vector_store: VectorStore,
    keyword_search: KeywordSearch,
    reranker: RerankProvider,
    llm: LLMProvider,
    as_of_date: date | None = None,
    source_type: str | None = None,
    authority_level: str | None = None,
    court_level: str | None = None,
    state: str | None = None,
    top_k: int = 8,
    request_id: str = "ask-stream",
) -> AsyncIterator[str]:
    """Yield SSE events for retrieval analysis, token chunks, and final verified answer."""
    model_name = str(getattr(llm, "model_name", "configured-open-weight-llm"))
    session, retrieval, system_prompt, user_prompt = await prepare_retrieval_and_prompts(
        db,
        owner_id=owner_id,
        query=query,
        session_id=session_id,
        embedder=embedder,
        vector_store=vector_store,
        keyword_search=keyword_search,
        reranker=reranker,
        llm_model_name=model_name,
        as_of_date=as_of_date,
        source_type=source_type,
        authority_level=authority_level,
        court_level=court_level,
        state=state,
        top_k=top_k,
    )

    analysis_payload = {
        "session_id": str(session.id),
        "analysis": {
            "language": retrieval.analysis.language,
            "articles": retrieval.analysis.articles,
            "sections": retrieval.analysis.sections,
            "citations": retrieval.analysis.citations,
            "detected_event_date": (
                retrieval.analysis.detected_event_date.isoformat()
                if retrieval.analysis.detected_event_date
                else None
            ),
            "is_criminal_query": retrieval.analysis.is_criminal_query,
            "warnings": retrieval.analysis.warnings,
        },
        "retrieved_count": len(retrieval.hits),
    }
    yield f"event: analysis\ndata: {json.dumps(analysis_payload)}\n\n"

    chunks: list[str] = []
    yield f"event: status\ndata: {json.dumps({'stage': 'generating'})}\n\n"
    try:
        # Buffer raw LLM output until deterministic verification completes so unverified
        # quotes, reporter citations, or statutory section numbers never flash in the UI.
        async for token in llm.stream(system_prompt, user_prompt):
            chunks.append(token)
    except (TimeoutError, httpx.HTTPError) as exc:
        db.rollback()
        err_payload = {
            "code": "llm_unavailable",
            "message": f"Self-hosted LLM stream interrupted ({type(exc).__name__}).",
        }
        yield f"event: error\ndata: {json.dumps(err_payload)}\n\n"
        return

    yield f"event: status\ndata: {json.dumps({'stage': 'verifying'})}\n\n"
    verified = verify_and_assemble_answer(
        db,
        raw_llm_output="".join(chunks),
        retrieval_outcome=retrieval,
    )
    persisted_model_name = model_name
    if bool(getattr(llm, "last_fallback_used", False)):
        reason = str(getattr(llm, "last_fallback_reason", None) or "LLM unavailable")
        persisted_model_name = f"{model_name} (fallback-no-llm)"
        verified.warnings.insert(
            0,
            f"Offline LLM fallback active ({reason}): local Ollama did not respond; "
            "showing deterministic source-extract synthesis instead of model reasoning.",
        )
    # Emit only verified direct_answer text over the token channel
    yield f"event: token\ndata: {json.dumps({'token': verified.answer.direct_answer})}\n\n"
    _user_msg, assistant_msg = _persist_turn(
        db,
        session=session,
        owner_id=owner_id,
        query=query,
        verified=verified,
        model_name=persisted_model_name,
        request_id=request_id,
    )

    final_payload = {
        "session_id": str(session.id),
        "message_id": str(assistant_msg.id),
        "analysis": analysis_payload["analysis"],
        "answer": asdict(verified.answer),
        "citations": [asdict(c) for c in verified.citations],
        "verification_status": verified.verification_status,
        "warnings": verified.warnings,
        "prompt_version": PROMPT_VERSION,
        "model_name": persisted_model_name,
    }
    yield f"event: verified\ndata: {json.dumps(final_payload)}\n\n"
    yield "event: done\ndata: {}\n\n"


def list_user_chat_sessions(
    db: Session,
    *,
    owner_id: uuid.UUID,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[ChatSession], int]:
    """List private chat sessions owned strictly by owner_id."""
    total = int(
        db.execute(
            select(func.count()).select_from(ChatSession).where(ChatSession.owner_id == owner_id)
        ).scalar_one()
    )
    items = (
        db.execute(
            select(ChatSession)
            .where(ChatSession.owner_id == owner_id)
            .order_by(ChatSession.updated_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return list(items), total


def get_owned_chat_session(
    db: Session,
    *,
    session_id: uuid.UUID,
    owner_id: uuid.UUID,
) -> ChatSession:
    """Return a single ChatSession with messages, raising 403 if owned by another user."""
    session = (
        db.execute(
            select(ChatSession)
            .options(joinedload(ChatSession.messages))
            .where(ChatSession.id == session_id)
        )
        .unique()
        .scalar_one_or_none()
    )
    if session is None:
        raise AppError(
            code="chat_session_not_found",
            message="Chat session not found.",
            status_code=404,
        )
    if session.owner_id != owner_id:
        raise AppError(
            code="forbidden_chat_session",
            message="You do not have permission to access this chat session.",
            status_code=403,
        )
    return session


def rename_owned_chat_session(
    db: Session,
    *,
    session_id: uuid.UUID,
    owner_id: uuid.UUID,
    new_title: str,
    request_id: str = "chat-rename",
) -> ChatSession:
    """Rename an owned ChatSession strictly checked against owner_id."""
    cleaned = new_title.strip()[:120]
    if not cleaned:
        raise AppError(
            code="invalid_title",
            message="Chat title cannot be empty.",
            status_code=422,
        )
    session = get_owned_chat_session(db, session_id=session_id, owner_id=owner_id)
    old_title = session.title
    session.title = cleaned
    record_audit_log(
        db,
        actor_id=owner_id,
        action="assistant.chat_rename",
        entity="chat_session",
        entity_id=str(session.id),
        before={"title": old_title},
        after={"title": cleaned},
        request_id=request_id,
    )
    db.commit()
    db.refresh(session)
    return session


def delete_owned_chat_session(
    db: Session,
    *,
    session_id: uuid.UUID,
    owner_id: uuid.UUID,
    request_id: str = "chat-delete",
) -> None:
    """Delete an owned ChatSession and its messages strictly checked against owner_id."""
    session = get_owned_chat_session(db, session_id=session_id, owner_id=owner_id)
    record_audit_log(
        db,
        actor_id=owner_id,
        action="assistant.chat_delete",
        entity="chat_session",
        entity_id=str(session.id),
        after={"deleted": True},
        request_id=request_id,
    )
    db.delete(session)
    db.commit()
