"""Additive SQLAlchemy ORM models for IntelliBid 2.0."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base

JSON_VARIANT = JSON().with_variant(JSONB, "postgresql")


def _utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class Project(Base):
    """Tender analysis project record (compatible root entity)."""

    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(128), nullable=False)
    procurement_type: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    currency: Mapped[str] = mapped_column(String(16), nullable=False, default="INR")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    contractors: Mapped[list[V2Contractor]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    documents: Mapped[list[V2UploadedDocument]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class V2Contractor(Base):
    """Contractor participating in a V2 tender project (capped at 25 per project)."""

    __tablename__ = "v2_contractors"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    project: Mapped[Project] = relationship(back_populates="contractors")
    documents: Mapped[list[V2UploadedDocument]] = relationship(back_populates="contractor")


class V2UploadedDocument(Base):
    """Uploaded tender, BOQ, contractor bid, or supporting document metadata."""

    __tablename__ = "v2_uploaded_documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contractor_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("v2_contractors.id", ondelete="SET NULL"), nullable=True, index=True
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    document_type: Mapped[str] = mapped_column(String(32), nullable=False)
    media_type: Mapped[str] = mapped_column(String(128), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    processing_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    content_hash: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    project: Mapped[Project] = relationship(back_populates="documents")
    contractor: Mapped[V2Contractor | None] = relationship(back_populates="documents")
    parsed_document: Mapped[V2ParsedDocument | None] = relationship(
        back_populates="uploaded_document", uselist=False, cascade="all, delete-orphan"
    )


class V2ParsedDocument(Base):
    """Structured parsing result persisted for an uploaded document."""

    __tablename__ = "v2_parsed_documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("v2_uploaded_documents.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    content_hash: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    parser_version: Mapped[str] = mapped_column(String(32), nullable=False)
    processing_status: Mapped[str] = mapped_column(String(32), nullable=False)
    parsed_payload: Mapped[dict[str, Any]] = mapped_column(JSON_VARIANT, nullable=False)
    warnings: Mapped[list[str]] = mapped_column(JSON_VARIANT, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    uploaded_document: Mapped[V2UploadedDocument] = relationship(back_populates="parsed_document")


class V2TenderAnalysis(Base):
    """Additive table storing tender requirement extraction outputs (Phase 2+)."""

    __tablename__ = "v2_tender_analyses"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    summary_payload: Mapped[dict[str, Any]] = mapped_column(
        JSON_VARIANT, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class V2EvaluationCriterion(Base):
    """Additive table storing reviewed tender evaluation criteria (Phase 2+)."""

    __tablename__ = "v2_evaluation_criteria"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    criterion_payload: Mapped[dict[str, Any]] = mapped_column(
        JSON_VARIANT, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class V2EvaluationRun(Base):
    """Additive table tracking analysis run progress and history (Phase 2+)."""

    __tablename__ = "v2_evaluation_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    progress_payload: Mapped[dict[str, Any]] = mapped_column(
        JSON_VARIANT, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class V2ContractorEvaluation(Base):
    """Additive table storing per-contractor evaluation and financial comparison results."""

    __tablename__ = "v2_contractor_evaluations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("v2_evaluation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    contractor_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("v2_contractors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evaluation_payload: Mapped[dict[str, Any]] = mapped_column(
        JSON_VARIANT, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class V2ReviewEvent(Base):
    """Additive table recording human corrections, overrides, and clarification records."""

    __tablename__ = "v2_review_events"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    event_payload: Mapped[dict[str, Any]] = mapped_column(
        JSON_VARIANT, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class V2StageLock(Base):
    """Additive table storing per-project staged evaluation gates & financial locks."""

    __tablename__ = "v2_stage_locks"

    project_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True
    )
    current_stage: Mapped[str] = mapped_column(
        String(64), nullable=False, default="technical_review"
    )
    financial_stage_unlocked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    stage_payload: Mapped[dict[str, Any]] = mapped_column(
        JSON_VARIANT, nullable=False, default=dict
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
