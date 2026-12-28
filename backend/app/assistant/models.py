"""SQLAlchemy models for owner-isolated legal AI chat sessions and verified messages."""

import uuid
from datetime import date
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Boolean, Date, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ChatRole(StrEnum):
    """Message author role."""

    USER = "user"
    ASSISTANT = "assistant"


class AnswerVerificationStatus(StrEnum):
    """Post-generation grounding & quote-verification outcome."""

    USER_QUERY = "user_query"
    VERIFIED = "verified"
    PARTIAL_UNVERIFIED_STRIPPED = "partial_unverified_stripped"
    ABSTAINED = "abstained"


class ChatSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Private multi-turn legal research chat session isolated strictly by owner_id."""

    __tablename__ = "chat_sessions"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    as_of_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)

    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at.asc()",
    )


class ChatMessage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Single user prompt or verification-checked assistant response inside a ChatSession."""

    __tablename__ = "chat_messages"

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    structured_answer_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    citations_json: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    warnings_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=AnswerVerificationStatus.USER_QUERY.value,
        index=True,
    )
    prompt_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(128), nullable=True)

    session: Mapped[ChatSession] = relationship(back_populates="messages")


class TrainingFeedback(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Explicitly opted-in, PII-redacted feedback rows for future model improvement (DPO/SFT).

    Never stores client PDFs, raw chats without consent, or unredacted personal identifiers.
    """

    __tablename__ = "training_feedback"

    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chat_messages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    rating: Mapped[str] = mapped_column(String(8), nullable=False, index=True)
    training_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False)
    question_redacted: Mapped[str] = mapped_column(Text, nullable=False)
    answer_redacted: Mapped[str] = mapped_column(Text, nullable=False)
    correction_note_redacted: Mapped[str | None] = mapped_column(Text, nullable=True)
    domain_tag: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
