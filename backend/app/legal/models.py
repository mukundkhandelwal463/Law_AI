"""SQLAlchemy models for the Constitution, Acts, provisions, versions, and amendments."""

import uuid
from datetime import date
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Boolean, Date, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ActKind(StrEnum):
    """Category of constitutional or statutory instrument."""

    CONSTITUTION = "constitution"
    CENTRAL_ACT = "central_act"
    STATE_ACT = "state_act"
    RULES = "rules"
    ORDINANCE = "ordinance"


class JurisdictionLevel(StrEnum):
    """Territorial applicability."""

    CENTRAL = "central"
    STATE = "state"


class ProvisionKind(StrEnum):
    """Structural node type inside the Constitution or an Act."""

    PART = "part"
    CHAPTER = "chapter"
    ARTICLE = "article"
    SECTION = "section"
    SUBSECTION = "subsection"
    PROVISO = "proviso"
    EXPLANATION = "explanation"
    ILLUSTRATION = "illustration"
    SCHEDULE = "schedule"


class ActStatus(StrEnum):
    """Publication and validity status of an instrument."""

    IN_REVIEW = "in_review"
    APPROVED = "approved"
    PUBLISHED = "published"
    REPEALED = "repealed"
    SUPERSEDED = "superseded"
    WITHDRAWN = "withdrawn"


VISIBLE_ACT_STATUSES: tuple[str, ...] = (
    ActStatus.APPROVED.value,
    ActStatus.PUBLISHED.value,
    ActStatus.REPEALED.value,
    ActStatus.SUPERSEDED.value,
)


class Act(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Constitution of India or an enacted Central/State Act or statutory instrument."""

    __tablename__ = "acts"

    document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    short_title: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    act_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    kind: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ActKind.CENTRAL_ACT.value, index=True
    )
    jurisdiction: Mapped[str] = mapped_column(
        String(16), nullable=False, default=JurisdictionLevel.CENTRAL.value, index=True
    )
    state: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    enactment_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    assent_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    publication_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    commencement_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    repeal_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    superseded_by_act_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("acts.id", ondelete="SET NULL"),
        nullable=True,
    )
    official_source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ActStatus.IN_REVIEW.value, index=True
    )

    provisions: Mapped[list["Provision"]] = relationship(
        back_populates="act", cascade="all, delete-orphan"
    )
    amendments: Mapped[list["Amendment"]] = relationship(
        back_populates="target_act", cascade="all, delete-orphan"
    )


class Provision(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Hierarchical node inside the Constitution or an Act (Article, Section, Proviso, etc.)."""

    __tablename__ = "provisions"

    act_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("acts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    number: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    heading: Mapped[str] = mapped_column(String(500), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("provisions.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    act: Mapped[Act] = relationship(back_populates="provisions")
    versions: Mapped[list["ProvisionVersion"]] = relationship(
        back_populates="provision", cascade="all, delete-orphan"
    )


class ProvisionVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Time-bounded version of a constitutional Article or statutory provision.

    Uses half-open validity interval [effective_from, effective_to).
    """

    __tablename__ = "provision_versions"

    provision_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("provisions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    effective_from: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    amended_by_document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    change_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="published")
    penalty_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    provision: Mapped[Provision] = relationship(back_populates="versions")


class Amendment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Recorded Constitutional or statutory amendment affecting an Act."""

    __tablename__ = "amendments"

    target_act_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("acts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    amending_document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    amending_act_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    enactment_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    commencement_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    affected_provisions: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)

    target_act: Mapped[Act] = relationship(back_populates="amendments")


class GazetteNotification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Official Gazette notification establishing commencement, rules, or modifications."""

    __tablename__ = "notifications"

    act_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("acts.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    notification_number: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(400), nullable=False)
    issued_by: Mapped[str] = mapped_column(String(200), nullable=False)
    publication_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    official_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
