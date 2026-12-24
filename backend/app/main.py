"""FastAPI application entrypoint for BharatLaw AI."""

import os
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.metrics import (
    extract_route_template,
    record_http_metric,
    render_prometheus_metrics,
)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize structured logging on application startup."""
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    yield


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application instance."""
    settings = get_settings()
    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def attach_security_headers_and_metrics(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        started = time.perf_counter()
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = req_id
        response = await call_next(request)
        duration = time.perf_counter() - started

        response.headers["X-Request-ID"] = req_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        if request.url.path.startswith(
            f"{settings.API_V1_PREFIX}/auth"
        ) or request.url.path.startswith(f"{settings.API_V1_PREFIX}/cases"):
            response.headers.setdefault("Cache-Control", "no-store")
        if settings.APP_ENV in ("staging", "production"):
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )

        record_http_metric(
            method=request.method,
            route_template=extract_route_template(request),
            status_code=response.status_code,
            duration_seconds=duration,
        )
        return response

    @application.get("/metrics", include_in_schema=False)
    def prometheus_metrics() -> Response:
        payload, media_type = render_prometheus_metrics()
        return Response(content=payload, media_type=media_type)

    register_exception_handlers(application)
    application.include_router(api_router, prefix=settings.API_V1_PREFIX)

    # Optional same-origin SPA serving strictly for the standalone Tauri 2 offline desktop window
    desktop_static_raw = os.environ.get("DESKTOP_STATIC_DIR", "").strip()
    if settings.APP_MODE == "offline" and desktop_static_raw:
        static_root = Path(desktop_static_raw).resolve()
        index_html = static_root / "index.html"
        assets_dir = static_root / "assets"
        if index_html.exists():
            if assets_dir.exists():
                application.mount(
                    "/assets",
                    StaticFiles(directory=str(assets_dir)),
                    name="desktop_assets",
                )

            @application.get("/{full_path:path}", include_in_schema=False)
            def serve_desktop_spa(full_path: str) -> Response:
                if full_path.startswith("api/") or full_path == "metrics":
                    return Response(status_code=404)
                candidate = (static_root / full_path).resolve()
                if (
                    full_path
                    and candidate.is_file()
                    and static_root in candidate.parents
                ):
                    return FileResponse(str(candidate))
                return FileResponse(str(index_html))

    return application


app = create_app()
