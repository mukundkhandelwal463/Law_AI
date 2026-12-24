"""Top-level API v1 router."""

from fastapi import APIRouter

from app.api.v1.admin import router as admin_router
from app.api.v1.assistant import assistant_router
from app.api.v1.auth import router as auth_router
from app.api.v1.books import books_admin_router, books_public_router
from app.api.v1.case_intelligence import case_intelligence_router
from app.api.v1.cases import cases_router
from app.api.v1.health import router as health_router
from app.api.v1.ingestion import admin_ingestion_router, legal_corpus_router
from app.api.v1.judgments import judgments_admin_router, judgments_public_router
from app.api.v1.legal import legal_admin_router, legal_public_router
from app.api.v1.offline import offline_router
from app.api.v1.reports import reports_router
from app.api.v1.retrieval import retrieval_admin_router, retrieval_public_router
from app.api.v1.updates import updates_admin_router, updates_public_router
from app.api.v1.workflow import workflow_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(admin_router)
api_router.include_router(admin_ingestion_router)
api_router.include_router(legal_corpus_router)
api_router.include_router(legal_public_router)
api_router.include_router(legal_admin_router)
api_router.include_router(judgments_public_router)
api_router.include_router(judgments_admin_router)
api_router.include_router(retrieval_public_router)
api_router.include_router(retrieval_admin_router)
api_router.include_router(assistant_router)
api_router.include_router(books_public_router)
api_router.include_router(books_admin_router)
api_router.include_router(cases_router)
api_router.include_router(case_intelligence_router)
api_router.include_router(reports_router)
api_router.include_router(updates_public_router)
api_router.include_router(updates_admin_router)
api_router.include_router(offline_router)
api_router.include_router(workflow_router)
