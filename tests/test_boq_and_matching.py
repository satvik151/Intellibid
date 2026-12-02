"""Tests for BOQ extraction, unit normalization, and BOQ matching."""

from __future__ import annotations

from decimal import Decimal

from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference
from core.contracts_v2_eval import BOQItem
from core.extraction.boq_extractor import extract_boq_items_from_documents
from core.matching.boq_matcher import match_boq_items


def test_boq_extraction_separates_summary_rows_and_preserves_provenance() -> None:
    """Verify BOQ extraction skips subtotal/grand-total double counting and keeps rows."""
    doc = ParsedDocument(
        document_id="doc_boq",
        content_hash="h1",
        parser_version="1.0",
        processing_status="completed",
        text_segments=[
            ParsedSegment(
                segment_id="s1",
                text="Item No | Description | Quantity | Unit | Rate | Amount",
                kind="spreadsheet_row",
                source=SourceReference(
                    document_id="doc_boq",
                    filename="boq.xlsx",
                    sheet_name="Civil",
                    row_start=1,
                    row_end=1,
                    source_text="Item No | Description | Quantity | Unit | Rate | Amount",
                ),
            ),
            ParsedSegment(
                segment_id="s2",
                text=(
                    "Item No: 1.01 | Description: M30 RCC | Quantity: 100 | "
                    "Unit: m3 | Rate: 6500 | Amount: 650000"
                ),
                kind="spreadsheet_row",
                source=SourceReference(
                    document_id="doc_boq",
                    filename="boq.xlsx",
                    sheet_name="Civil",
                    row_start=2,
                    row_end=2,
                    source_text="1.01 | M30 RCC | 100 | m3 | 6500 | 650000",
                ),
            ),
            ParsedSegment(
                segment_id="s3",
                text="Description: Grand Total | Amount: 650000",
                kind="spreadsheet_row",
                source=SourceReference(
                    document_id="doc_boq",
                    filename="boq.xlsx",
                    sheet_name="Civil",
                    row_start=3,
                    row_end=3,
                    source_text="Grand Total | 650000",
                ),
            ),
        ],
    )

    items, warnings = extract_boq_items_from_documents([doc])
    work_items = [item for item in items if not item.is_summary_row]
    summary_items = [item for item in items if item.is_summary_row]

    assert len(work_items) == 1
    assert work_items[0].item_number == "1.01"
    assert work_items[0].quantity == Decimal("100")
    assert work_items[0].estimated_rate == Decimal("6500")
    assert work_items[0].source_references[0].row_start == 2
    assert len(summary_items) == 1
    assert isinstance(warnings, list)


def test_boq_matching_item_number_description_incompatible_units_and_ambiguous() -> None:
    """Verify item-number match, description match, unit mismatch, unmatched, and ambiguity."""
    tender_items = [
        BOQItem(
            boq_item_id="t1",
            item_number="1.01",
            description="Excavation in hard rock",
            quantity=Decimal("200"),
            unit="cum",
            estimated_rate=Decimal("500"),
        ),
        BOQItem(
            boq_item_id="t2",
            item_number=None,
            description="Bituminous Macadam wearing course",
            quantity=Decimal("100"),
            unit="sqm",
            estimated_rate=Decimal("400"),
        ),
        BOQItem(
            boq_item_id="t3",
            item_number="3.01",
            description="Guard rail steel barrier",
            quantity=Decimal("50"),
            unit="m",
            estimated_rate=Decimal("1200"),
        ),
        BOQItem(
            boq_item_id="t4",
            item_number="4.01",
            description="Road marking thermoplastic paint",
            quantity=Decimal("100"),
            unit="sqm",
            estimated_rate=Decimal("300"),
        ),
    ]
    contractor_items = [
        BOQItem(
            boq_item_id="c1",
            item_number="1.01",
            description="Rock excavation",
            quantity=Decimal("200"),
            unit="m3",
            estimated_rate=Decimal("550"),
            estimated_amount=Decimal("110000"),
        ),
        BOQItem(
            boq_item_id="c2",
            item_number=None,
            description="Bituminous Macadam wearing course work",
            quantity=Decimal("100"),
            unit="m2",
            estimated_rate=Decimal("420"),
            estimated_amount=Decimal("42000"),
        ),
        BOQItem(
            boq_item_id="c3",
            item_number="3.01",
            description="Guard rail steel barrier",
            quantity=Decimal("50"),
            unit="kg",
            estimated_rate=Decimal("90"),
            estimated_amount=Decimal("4500"),
        ),
    ]

    rows = match_boq_items(tender_items, contractor_items)
    by_tid = {r.tender_boq_item_id: r for r in rows}

    assert by_tid["t1"].matching_method == "item_number"
    assert by_tid["t1"].contractor_boq_item_id == "c1"
    assert by_tid["t1"].rate_difference == Decimal("50")

    assert by_tid["t2"].matching_method == "normalized_description"
    assert by_tid["t2"].contractor_boq_item_id == "c2"

    assert "INCOMPATIBLE_UNITS" in by_tid["t3"].flags
    assert by_tid["t3"].needs_review is True
    assert by_tid["t3"].quantity_difference is None

    assert by_tid["t4"].matching_method == "unmatched"
    assert by_tid["t4"].contractor_rate is None
