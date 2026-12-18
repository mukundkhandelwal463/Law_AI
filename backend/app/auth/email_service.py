"""Email delivery adapter with safe local dev outbox when SMTP is unconfigured."""

import json
import logging
import smtplib
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from email.message import EmailMessage as StdEmailMessage
from pathlib import Path

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class OutgoingEmail:
    """Structured outbound email payload."""

    to_email: str
    subject: str
    body_text: str
    purpose: str
    action_url: str
    token: str


class EmailAdapter(ABC):
    """Interface for transactional auth emails."""

    delivery_mode: str

    @abstractmethod
    def send(self, message: OutgoingEmail) -> None:
        """Deliver or queue a transactional email."""


class SMTPEmailAdapter(EmailAdapter):
    """SMTP STARTTLS email adapter for configured staging/production environments."""

    delivery_mode = "smtp"

    def __init__(self, settings: Settings) -> None:
        self.host = settings.SMTP_HOST
        self.port = settings.SMTP_PORT
        self.user = settings.SMTP_USER
        self.password = settings.SMTP_PASSWORD
        self.sender = settings.SMTP_FROM

    def send(self, message: OutgoingEmail) -> None:
        mime = StdEmailMessage()
        mime["Subject"] = message.subject
        mime["From"] = self.sender
        mime["To"] = message.to_email
        mime.set_content(message.body_text)

        with smtplib.SMTP(self.host, self.port, timeout=10) as smtp:
            smtp.starttls()
            if self.user and self.password:
                smtp.login(self.user, self.password)
            smtp.send_message(mime)


class DevOutboxEmailAdapter(EmailAdapter):
    """Safe local outbox adapter when SMTP_HOST is not configured.

    Persists dev verification/reset messages to a local gitignored file in development
    only (never logs raw tokens to application logs).
    """

    delivery_mode = "dev_outbox"

    def __init__(self, outbox_path: Path | None = None, write_to_disk: bool = True) -> None:
        self.messages: list[OutgoingEmail] = []
        self.outbox_path = outbox_path
        self.write_to_disk = write_to_disk

    def send(self, message: OutgoingEmail) -> None:
        self.messages.append(message)
        if self.write_to_disk and self.outbox_path is not None:
            self.outbox_path.parent.mkdir(parents=True, exist_ok=True)
            entry = asdict(message)
            entry["recorded_at"] = datetime.now(UTC).isoformat()
            with self.outbox_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry) + "\n")
        logger.info(
            "Transactional email queued in local dev outbox",
            extra={"purpose": message.purpose},
        )


def get_email_adapter() -> EmailAdapter:
    """Resolve email delivery adapter from runtime configuration."""
    settings = get_settings()
    if settings.SMTP_HOST:
        return SMTPEmailAdapter(settings)
    if settings.APP_ENV in ("staging", "production"):
        raise RuntimeError("SMTP_HOST must be configured in staging/production")
    outbox_file = Path(settings.LOCAL_STORAGE_PATH) / "dev_email_outbox.jsonl"
    return DevOutboxEmailAdapter(
        outbox_path=outbox_file,
        write_to_disk=settings.APP_ENV == "development",
    )
