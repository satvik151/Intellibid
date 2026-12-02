"""Versioned V2 Pydantic data contracts for IntelliBid 2.0.

Preserves original frozen contracts in core/contracts.py unchanged.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

ProcurementType = Literal["government", "private"]
DocumentType = Literal["tender", "boq", "bid", "supporting"]
ProcessingStatus = Literal["pending", "processing", "completed", "failed", "needs_ocr"]
SegmentKind = Literal["paragraph", "heading", "table_row", "spreadsheet_row"]
SpreadsheetRole = Literal[
    "employer_template",
    "employer_estimated",
    "contractor_bid",
    "comparative_statement",
    "unknown",
]


def _strip_non_empty(value: str, field_name: str) -> str:
    """Validate that a string field is non-empty after stripping whitespace."""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} must not be empty.")
    return cleaned


class ProjectCreate(BaseModel):
    """Input payload for creating a tender analysis project."""

    name: str
    category: str
    procurement_type: ProcurementType
    description: str | None = None
    currency: str = "INR"

    @field_validator("name", "category", "currency")
    @classmethod
    def _validate_required_strings(cls, value: str, info) -> str:
        """Ensure required text fields are non-blank."""
        return _strip_non_empty(value, info.field_name)


class ProjectUpdate(BaseModel):
    """Partial update payload for an existing tender project."""

    name: str | None = None
    category: str | None = None
    procurement_type: ProcurementType | None = None
    description: str | None = None
    currency: str | None = None

    @field_validator("name", "category", "currency")
    @classmethod
    def _validate_optional_strings(cls, value: str | None, info) -> str | None:
        """Ensure provided string updates are non-blank."""
        if value is None:
            return None
        return _strip_non_empty(value, info.field_name)


class ProjectRead(BaseModel):
    """API representation of a tender analysis project."""

    project_id: str
    name: str
    category: str
    procurement_type: ProcurementType
    description: str | None = None
    currency: str
    created_at: datetime
    updated_at: datetime


class ContractorCreate(BaseModel):
    """Input payload for adding a contractor to a project."""

    name: str

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        """Ensure contractor name is non-blank."""
        return _strip_non_empty(value, "name")


class ContractorRead(BaseModel):
    """API representation of a project contractor."""

    contractor_id: str
    project_id: str
    name: str
    created_at: datetime


class WorkbookSummary(BaseModel):
    """Structured metadata describing detected workbook layout, roles, and limits."""

    detected_format: str
    document_role: SpreadsheetRole = "unknown"
    sheet_names: list[str] = Field(default_factory=list)
    visible_sheets: list[str] = Field(default_factory=list)
    hidden_sheets: list[str] = Field(default_factory=list)
    header_rows: dict[str, list[int]] = Field(default_factory=dict)
    header_mappings: dict[str, dict[str, str]] = Field(default_factory=dict)
    total_rows: int = 0
    work_item_count: int = 0
    section_heading_count: int = 0
    ambiguous_row_count: int = 0
    hidden_column_count: int = 0
    hidden_row_count: int = 0
    merged_range_count: int = 0
    formula_limitation_note: str | None = None
    bidder_name_present: bool | None = None
    contract_reference: str | None = None


class DocumentMetadata(BaseModel):
    """Metadata describing an uploaded tender, BOQ, bid, or supporting document."""

    document_id: str
    project_id: str
    contractor_id: str | None = None
    original_filename: str
    document_type: DocumentType
    media_type: str
    size_bytes: int = Field(ge=0)
    processing_status: ProcessingStatus
    content_hash: str
    page_count: int | None = Field(default=None, ge=0)
    error_message: str | None = None
    created_at: datetime
    detected_format: str | None = None
    document_role: SpreadsheetRole | None = None
    workbook_summary: WorkbookSummary | None = None
    embedding_backend: str | None = None
    stage_restricted: bool = False


class SourceReference(BaseModel):
    """Evidence pointer supporting PDF pages and spreadsheet cell coordinates."""

    document_id: str
    filename: str
    page_no: int | None = Field(default=None, ge=1)
    sheet_name: str | None = None
    row_start: int | None = Field(default=None, ge=1)
    row_end: int | None = Field(default=None, ge=1)
    column_letter: str | None = None
    column_index: int | None = Field(default=None, ge=1)
    cell_ref: str | None = None
    header_role: str | None = None
    source_text: str | None = None

    @model_validator(mode="after")
    def _validate_reference_geometry(self) -> SourceReference:
        """Ensure PDF page numbers and Excel sheet/row references are valid and distinct."""
        if self.sheet_name is not None and self.page_no is not None:
            raise ValueError("Excel/CSV SourceReference must not specify a PDF page_no.")
        if (
            self.row_start is not None
            and self.row_end is not None
            and self.row_end < self.row_start
        ):
            raise ValueError("row_end must be greater than or equal to row_start.")
        return self


class ParsedSegment(BaseModel):
    """Normalized text unit extracted from a document with exact source provenance."""

    segment_id: str
    text: str
    kind: SegmentKind
    source: SourceReference
    metadata: dict[str, Any] = Field(default_factory=dict)


class ParsedDocument(BaseModel):
    """Structured parsing result persisted for an uploaded document."""

    document_id: str
    content_hash: str
    text_segments: list[ParsedSegment] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    parser_version: str
    processing_status: ProcessingStatus
    detected_format: str | None = None
    document_role: SpreadsheetRole | None = None
    workbook_summary: WorkbookSummary | None = None
    parse_coverage: dict[str, Any] = Field(default_factory=dict)


class ErrorDetail(BaseModel):
    """Structured error body returned by V2 API endpoints."""

    code: str
    message: str


class ErrorResponse(BaseModel):
    """Standard API error envelope."""

    error: ErrorDetail


class HealthResponse(BaseModel):
    """Response schema for the V2 health check endpoint."""

    status: str
    database_connected: bool
    ocr_available: bool
    max_contractors_per_project: int
    allowed_extensions: list[str] = Field(default_factory=list)
    llm_model: str | None = None
    ollama_available: bool | None = None
    embedding_backend: str | None = None
