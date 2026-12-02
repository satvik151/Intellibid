"""Tests for evidence grounding validation against parsed PDF and Excel segments."""

from __future__ import annotations

from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference
from core.extraction.evidence import validate_source_references


def _sample_parsed_docs() -> list[ParsedDocument]:
    return [
        ParsedDocument(
            document_id="doc_pdf",
            content_hash="h_pdf",
            parser_version="1.0",
            processing_status="completed",
            text_segments=[
                ParsedSegment(
                    segment_id="s1",
                    text="Concrete grade M30 shall be used for all bridge piers.",
                    kind="paragraph",
                    source=SourceReference(
                        document_id="doc_pdf",
                        filename="bid.pdf",
                        page_no=2,
                        source_text="Concrete grade M30 shall be used for all bridge piers.",
                    ),
                )
            ],
        ),
        ParsedDocument(
            document_id="doc_xlsx",
            content_hash="h_xlsx",
            parser_version="1.0",
            processing_status="completed",
            text_segments=[
                ParsedSegment(
                    segment_id="x1",
                    text="Item No: 1.01 | Description: M30 RCC | Rate: 6500",
                    kind="spreadsheet_row",
                    source=SourceReference(
                        document_id="doc_xlsx",
                        filename="boq.xlsx",
                        sheet_name="Main BOQ",
                        row_start=4,
                        row_end=4,
                        source_text="1.01 | M30 RCC | 6500",
                    ),
                )
            ],
        ),
    ]


def test_evidence_validation_accepts_valid_and_rejects_fabricated_refs() -> None:
    """Verify valid PDF/Excel references pass while invalid page, sheet, or quotes fail."""
    docs = _sample_parsed_docs()

    refs = [
        SourceReference(
            document_id="doc_pdf",
            filename="bid.pdf",
            page_no=2,
            source_text="Concrete grade M30 shall be used",
        ),
        SourceReference(
            document_id="doc_pdf",
            filename="bid.pdf",
            page_no=99,
            source_text="Concrete grade M30",
        ),
        SourceReference(
            document_id="doc_pdf",
            filename="bid.pdf",
            page_no=2,
            source_text="Fabricated quotation that does not appear anywhere",
        ),
        SourceReference(
            document_id="doc_xlsx",
            filename="boq.xlsx",
            sheet_name="Main BOQ",
            row_start=4,
            row_end=4,
            source_text="M30 RCC",
        ),
        SourceReference(
            document_id="doc_xlsx",
            filename="boq.xlsx",
            sheet_name="MissingSheet",
            row_start=4,
            row_end=4,
            source_text="M30 RCC",
        ),
    ]

    valid, warnings = validate_source_references(refs, docs)
    assert len(valid) == 2
    assert valid[0].page_no == 2
    assert valid[1].sheet_name == "Main BOQ"
    assert len(warnings) == 3
