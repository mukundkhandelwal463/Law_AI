"""3-Agent Legal Case Workflow API endpoints (/workflow/analyze and /workflow/pdf)."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from sqlalchemy.orm import Session

from app.api.v1.assistant import get_llm_provider_dep
from app.auth.audit import record_audit_log
from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.core.adapters import EmbeddingProvider, LLMProvider, RerankProvider, VectorStore
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_db
from app.rag.embeddings import get_embedding_provider
from app.rag.keyword_search import SqlKeywordSearch
from app.rag.reranker import get_rerank_provider
from app.rag.vector_store import get_vector_store
from app.workflows.agent1_intake import run_agent1_intake
from app.workflows.agent2_solver import run_agent2_solver
from app.workflows.agent3_flowchart import build_agent3_flowcharts, build_workflow_pdf
from app.workflows.models import WorkflowAnalysisResponse

workflow_router = APIRouter(prefix="/workflow", tags=["multi-agent-workflow"])

MAX_WORKFLOW_PDF_BYTES = 25 * 1024 * 1024


def _embedder_dep(settings: Annotated[Settings, Depends(get_settings)]) -> EmbeddingProvider:
    return get_embedding_provider(settings)


def _vector_dep(settings: Annotated[Settings, Depends(get_settings)]) -> VectorStore:
    return get_vector_store(settings)


def _reranker_dep(settings: Annotated[Settings, Depends(get_settings)]) -> RerankProvider:
    return get_rerank_provider(settings)


def _parse_optional_date(raw: str | None) -> date | None:
    cleaned = (raw or "").strip()
    if not cleaned:
        return None
    try:
        return date.fromisoformat(cleaned)
    except ValueError as exc:
        raise AppError(
            code="invalid_as_of_date",
            message="as_of_date must use YYYY-MM-DD format.",
            status_code=422,
        ) from exc


@workflow_router.post(
    "/analyze",
    response_model=WorkflowAnalysisResponse,
    summary="Run the 3-agent legal workflow (Intake -> Hybrid RAG & Solver -> Sketch Flowcharts)",
)
async def post_workflow_analyze(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
    embedder: Annotated[EmbeddingProvider, Depends(_embedder_dep)],
    vector_store: Annotated[VectorStore, Depends(_vector_dep)],
    reranker: Annotated[RerankProvider, Depends(_reranker_dep)],
    llm: Annotated[LLMProvider, Depends(get_llm_provider_dep)],
    prompt: Annotated[str, Form()] = "",
    as_of_date: Annotated[str | None, Form()] = None,
    use_llm: Annotated[bool, Form()] = True,
    file: Annotated[UploadFile | None, File()] = None,
) -> WorkflowAnalysisResponse:
    """Execute Agent 1 (intake/PDF/cutoff), Agent 2 (RAG + solver + verifier), Agent 3 (sketch SVGs)."""
    pdf_bytes: bytes | None = None
    pdf_filename: str | None = None
    if file is not None and file.filename:
        pdf_bytes = await file.read()
        if len(pdf_bytes) > MAX_WORKFLOW_PDF_BYTES:
            raise AppError(
                code="file_too_large",
                message="Uploaded case PDF exceeds the 25 MB limit.",
                status_code=413,
            )
        pdf_filename = file.filename[:180]

    parsed_date = _parse_optional_date(as_of_date)
    try:
        intake, combined_text = run_agent1_intake(
            prompt=prompt,
            pdf_bytes=pdf_bytes,
            pdf_filename=pdf_filename,
            explicit_as_of_date=parsed_date,
        )
    except ValueError as exc:
        raise AppError(
            code="invalid_workflow_input",
            message=str(exc),
            status_code=422,
        ) from exc

    analysis = await run_agent2_solver(
        db,
        intake=intake,
        combined_text=combined_text,
        embedder=embedder,
        vector_store=vector_store,
        keyword_search=SqlKeywordSearch(db),
        reranker=reranker,
        llm=llm,
        timeout_seconds=max(settings.LLM_TIMEOUT_SECONDS, 90.0),
        use_llm=use_llm,
    )
    flowcharts = build_agent3_flowcharts(intake, analysis)
    run_id = str(uuid.uuid4())

    record_audit_log(
        db,
        actor_id=current_user.id,
        action="workflow.analyze",
        entity="workflow_run",
        entity_id=run_id,
        after={
            "criminal_regime": intake.criminal_regime,
            "citations_count": len(analysis.citations),
            "pdf_attached": bool(pdf_bytes),
            "verification_status": analysis.verification_status,
        },
        request_id=str(getattr(request.state, "request_id", "workflow")),
    )
    db.commit()

    return WorkflowAnalysisResponse(
        run_id=run_id,
        intake=intake,
        analysis=analysis,
        flowcharts=flowcharts,
    )


@workflow_router.post(
    "/pdf",
    summary="Render downloadable A4 ReportLab PDF embedding native pencil-sketch flowcharts",
)
def post_workflow_pdf(
    payload: WorkflowAnalysisResponse,
    _current_user: Annotated[User, Depends(get_current_user)],
) -> Response:
    """Convert a verified 3-agent WorkflowAnalysisResponse into a downloadable sketch flowchart PDF."""
    pdf_bytes, _sha, _pages = build_workflow_pdf(payload)
    safe_id = "".join(ch for ch in payload.run_id[:8] if ch.isalnum()) or "report"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="bharatlaw-sketch-report-{safe_id}.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
