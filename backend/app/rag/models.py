"""SQLAlchemy model for structure-aware searchable legal chunks."""

import uuid
from datetime import date
from enum import StrEnum

from sqlalchemy import Date, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class IndexStatus(StrEnum):
    """Chunk indexing lifecycle state."""

    PENDING = "pending"
    INDEXED = "indexed"
    REMOVED = "removed"


class Chunk(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Structure-aware passage indexed for hybrid keyword and vector retrieval."""

    __tablename__ = "chunks"

    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provision_version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("provision_versions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    judgment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("judgments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    authority_level: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    court_level: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    effective_from: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    decision_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    heading_path: Mapped[str] = mapped_column(String(500), nullable=False)
    provision_number: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    page_from: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_to: Mapped[int | None] = mapped_column(Integer, nullable=True)
    para_from: Mapped[int | None] = mapped_column(Integer, nullable=True)
    para_to: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedding_model: Mapped[str] = mapped_column(String(128), nullable=False)
    index_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=IndexStatus.INDEXED.value, index=True
    )
