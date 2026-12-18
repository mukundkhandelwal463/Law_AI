"""Structured JSON logging with automatic redaction of sensitive legal and auth fields."""

import logging
import sys
from collections.abc import Mapping
from typing import Any

from pythonjsonlogger.json import JsonFormatter

REDACTED_VALUE = "[REDACTED]"

SENSITIVE_KEYS: frozenset[str] = frozenset(
    {
        "password",
        "password_hash",
        "secret",
        "secret_key",
        "token",
        "access_token",
        "refresh_token",
        "authorization",
        "cookie",
        "mfa_secret",
        "prompt",
        "document_text",
        "raw_text",
        "case_facts",
        "s3_secret_key",
        "smtp_password",
    }
)


def redact_value(data: Any) -> Any:
    """Recursively mask sensitive keys inside dicts and lists before logging."""
    if isinstance(data, Mapping):
        sanitized: dict[str, Any] = {}
        for key, value in data.items():
            key_str = str(key)
            if key_str.lower() in SENSITIVE_KEYS:
                sanitized[key_str] = REDACTED_VALUE
            else:
                sanitized[key_str] = redact_value(value)
        return sanitized
    if isinstance(data, list):
        return [redact_value(item) for item in data]
    return data


class RedactingJsonFormatter(JsonFormatter):
    """JSON log formatter that strips sensitive legal text and secrets."""

    def process_log_record(self, log_data: dict[str, Any]) -> dict[str, Any]:
        """Redact sensitive keys from the structured log record."""
        redacted = redact_value(log_data)
        if isinstance(redacted, dict):
            return redacted
        return {"message": str(redacted)}


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger for structured JSON output without leaking document content."""
    root_logger = logging.getLogger()
    root_logger.setLevel(level.upper())

    handler = logging.StreamHandler(sys.stdout)
    formatter = RedactingJsonFormatter(
        "%(asctime)s %(levelname)s %(name)s %(message)s",
        rename_fields={"asctime": "timestamp", "levelname": "level"},
    )
    handler.setFormatter(formatter)

    root_logger.handlers.clear()
    root_logger.addHandler(handler)
