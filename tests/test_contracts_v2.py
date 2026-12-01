"""Unit tests for IntelliBid V2 Pydantic data contracts."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from core.contracts_v2 import (
    ContractorCreate,
    DocumentMetadata,
    ParsedDocument,
    ParsedSegment,
    ProjectCreate,
    SourceReference,
)


def test_project_create_defaults_and_validation() -> None:
    """Verify ProjectCreate applies default currency and rejects empty/invalid fields."""
    project = ProjectCreate(
        name="NH-44 Highway Widening",
        category="Roads and highways",
        procurement_type="government",
        description="Four-lane expansion tender",
    )
    assert project.currency == "INR"
    assert project.procurement_type == "government"

    with pytest.raises(ValidationError):
        ProjectCreate(name="   ", category="Bridges", procurement_type="private")

    with pytest.raises(ValidationError):
        ProjectCreate(name="Bridge A", category="Bridges", procurement_type="public")


def test_contractor_create_requires_non_empty_name() -> None:
    """Verify ContractorCreate strips whitespace and rejects empty names."""
    contractor = ContractorCreate(name="  Apex Infrastructure Pvt Ltd  ")
    assert contractor.name == "Apex Infrastructure Pvt Ltd"

    with pytest.raises(ValidationError):
        ContractorCreate(name="  ")


def test_document_metadata_valid_and_invalid_statuses() -> None:
    """Verify DocumentMetadata enforces valid document types and statuses."""
    now = datetime.now(UTC)
    meta = DocumentMetadata(
        document_id="doc_1",
        project_id="proj_1",
        contractor_id=None,
        original_filename="tender.pdf",
        document_type="tender",
        media_type="application/pdf",
        size_bytes=1024,
        processing_status="completed",
        content_hash="abc123",
        page_count=12,
        error_message=None,
        created_at=now,
    )
    assert meta.document_type == "tender"
    assert meta.processing_status == "completed"

    with pytest.raises(ValidationError):
        DocumentMetadata(
            document_id="doc_2",
            project_id="proj_1",
            original_filename="tender.pdf",
            document_type="invalid_type",
            media_type="application/pdf",
            size_bytes=100,
            processing_status="pending",
            content_hash="abc",
            created_at=now,
        )


def test_source_reference_supports_pdf_and_excel_without_mixing() -> None:
    """Verify SourceReference enforces 1-based PDF pages and Excel sheet/row references."""
    pdf_ref = SourceReference(
        document_id="doc_pdf",
        filename="bid.pdf",
        page_no=1,
        source_text="Concrete M30 grade included.",
    )
    assert pdf_ref.page_no == 1
    assert pdf_ref.sheet_name is None

    excel_ref = SourceReference(
        document_id="doc_xlsx",
        filename="boq.xlsx",
        sheet_name="Civil Works",
        row_start=4,
        row_end=4,
        source_text="Excavation in ordinary soil | 120 | cum | 450",
    )
    assert excel_ref.sheet_name == "Civil Works"
    assert excel_ref.row_start == 4
    assert excel_ref.page_no is None

    with pytest.raises(ValidationError):
        SourceReference(document_id="doc_pdf", filename="bid.pdf", page_no=0)

    with pytest.raises(ValidationError):
        SourceReference(
            document_id="doc_xlsx",
            filename="boq.xlsx",
            page_no=1,
            sheet_name="BOQ",
            row_start=2,
        )

    with pytest.raises(ValidationError):
        SourceReference(
            document_id="doc_xlsx",
            filename="boq.xlsx",
            sheet_name="BOQ",
            row_start=10,
            row_end=5,
        )


def test_parsed_document_and_segments_round_trip() -> None:
    """Verify ParsedDocument serializes and validates segments cleanly."""
    ref = SourceReference(
        document_id="doc_1",
        filename="boq.xlsx",
        sheet_name="Sheet1",
        row_start=2,
        row_end=2,
        source_text="Cement concrete 1:2:4",
    )
    seg = ParsedSegment(
        segment_id="seg_1",
        text="Cement concrete 1:2:4",
        kind="spreadsheet_row",
        source=ref,
    )
    parsed = ParsedDocument(
        document_id="doc_1",
        content_hash="deadbeef",
        text_segments=[seg],
        warnings=[],
        parser_version="1.0.0",
        processing_status="completed",
    )
    restored = ParsedDocument.model_validate_json(parsed.model_dump_json())
    assert restored == parsed
