"""Celery application configured from environment variables."""

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "bharatlaw",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Asia/Kolkata",
    enable_utc=True,
    task_track_started=True,
    imports=("app.reports.service", "app.updates.service"),
    beat_schedule={
        "poll-approved-sources-periodic": {
            "task": "updates.poll_approved_sources",
            "schedule": float(settings.SOURCE_UPDATE_POLL_INTERVAL_SECONDS),
        }
    },
)


@celery_app.task(name="system.ping")  # type: ignore[untyped-decorator]
def ping() -> str:
    """Baseline background worker liveness task."""
    return "pong"
