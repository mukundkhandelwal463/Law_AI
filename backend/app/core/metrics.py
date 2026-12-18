"""Prometheus metrics registry and low-cardinality HTTP/DPDP instrumentation."""

from fastapi import Request
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)

METRICS_REGISTRY = CollectorRegistry(auto_describe=True)

HTTP_REQUESTS_TOTAL = Counter(
    "bharatlaw_http_requests_total",
    "Total HTTP requests processed by BharatLaw AI API",
    ["method", "route_template", "status_class"],
    registry=METRICS_REGISTRY,
)

HTTP_REQUEST_DURATION = Histogram(
    "bharatlaw_http_request_duration_seconds",
    "HTTP request latency distribution in seconds",
    ["method", "route_template"],
    registry=METRICS_REGISTRY,
)

DPDP_EVENTS_TOTAL = Counter(
    "bharatlaw_dpdp_events_total",
    "DPDP user privacy export and account erasure actions",
    ["event_type"],
    registry=METRICS_REGISTRY,
)


def extract_route_template(request: Request) -> str:
    """Return low-cardinality FastAPI route template without exposing IDs or queries."""
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    if isinstance(path, str) and path:
        return path[:120]
    if request.url.path in ("/metrics", "/api/v1/health", "/api/v1/ready"):
        return request.url.path
    return "unmatched"


def record_http_metric(
    method: str,
    route_template: str,
    status_code: int,
    duration_seconds: float,
) -> None:
    """Record HTTP counter and duration sample without storing PII."""
    status_class = f"{status_code // 100}xx"
    HTTP_REQUESTS_TOTAL.labels(
        method=method.upper()[:12],
        route_template=route_template,
        status_class=status_class,
    ).inc()
    HTTP_REQUEST_DURATION.labels(
        method=method.upper()[:12],
        route_template=route_template,
    ).observe(max(0.0, duration_seconds))


def record_dpdp_event(event_type: str) -> None:
    """Increment DPDP audit telemetry counter (export | erasure)."""
    DPDP_EVENTS_TOTAL.labels(event_type=event_type).inc()


def render_prometheus_metrics() -> tuple[bytes, str]:
    """Serialize Prometheus exposition payload and media type."""
    return generate_latest(METRICS_REGISTRY), CONTENT_TYPE_LATEST
