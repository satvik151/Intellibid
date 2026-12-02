"""Tests for page-aware and row-aware long-document chunking."""

from __future__ import annotations

from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference
from core.parsing.chunking import build_context_chunks, select_relevant_segments


def test_chunking_preserves_pages_sheets_and_tracks_unprocessed() -> None:
    """Verify chunking splits large documents without losing provenance or silently truncating."""
    pdf_segments = [
        ParsedSegment(
            segment_id=f"seg_p{idx}",
            text=f"Clause {idx}: " + ("Concrete pavement specification M30 grade. " * 25),
            kind="paragraph",
            source=SourceReference(
                document_id="doc_tender",
                filename="tender.pdf",
                page_no=idx,
                source_text=f"Clause {idx} excerpt",
            ),
        )
        for idx in range(1, 6)
    ]
    xlsx_segments = [
        ParsedSegment(
            segment_id="seg_x1",
            text="1.01 | Excavation in rock | 500 | cum | 450",
            kind="spreadsheet_row",
            source=SourceReference(
                document_id="doc_boq",
                filename="boq.xlsx",
                sheet_name="Earthwork",
                row_start=4,
                row_end=4,
                source_text="1.01 | Excavation in rock | 500 | cum | 450",
            ),
        )
    ]

    docs = [
        ParsedDocument(
            document_id="doc_tender",
            content_hash="h_pdf",
            text_segments=pdf_segments,
            parser_version="1.0",
            processing_status="completed",
        ),
        ParsedDocument(
            document_id="doc_boq",
            content_hash="h_xlsx",
            text_segments=xlsx_segments,
            parser_version="1.0",
            processing_status="completed",
        ),
    ]

    plan = build_context_chunks(
        docs,
        context_size=4096,
        system_tokens=800,
        schema_tokens=1000,
        output_tokens=1500,
    )

    assert len(plan.chunks) >= 2
    assert len(plan.processed_chunk_ids) == len(plan.chunks)
    assert plan.unprocessed_chunk_ids == []

    pdf_chunks = [c for c in plan.chunks if c.document_id == "doc_tender"]
    xlsx_chunks = [c for c in plan.chunks if c.document_id == "doc_boq"]
    assert pdf_chunks
    assert all(c.page_numbers for c in pdf_chunks)
    assert xlsx_chunks[0].sheet_names == ["Earthwork"]
    assert xlsx_chunks[0].row_range == (4, 4)

    capped_plan = build_context_chunks(
        docs,
        context_size=4096,
        system_tokens=800,
        schema_tokens=1000,
        output_tokens=1500,
        max_chunks=1,
    )
    assert len(capped_plan.processed_chunk_ids) == 1
    assert len(capped_plan.unprocessed_chunk_ids) >= 1
    assert capped_plan.warnings


def test_select_relevant_segments_retrieves_matching_evidence() -> None:
    """Verify deterministic keyword retrieval ranks relevant segments first."""
    segments = [
        ParsedSegment(
            segment_id="s1",
            text="Contractor offers 12 months warranty on civil structures.",
            kind="paragraph",
            source=SourceReference(document_id="d1", filename="bid.pdf", page_no=1),
        ),
        ParsedSegment(
            segment_id="s2",
            text="Proposed M30 concrete batching plant with 30 cum/hr capacity.",
            kind="paragraph",
            source=SourceReference(document_id="d1", filename="bid.pdf", page_no=2),
        ),
    ]
    top = select_relevant_segments(segments, "Concrete grade M30 requirement", top_k=1)
    assert len(top) == 1
    assert top[0].segment_id == "s2"
