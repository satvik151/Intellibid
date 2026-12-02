"""Tests-first suite for native XLS parsing, generic BOQ structure, roles, and rows."""

from __future__ import annotations

import io
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

from core.extraction.boq_extractor import extract_boq_items_from_documents
from core.parsing.document_parser import parse_document


def _build_nonconsecutive_boq_xlsx(
    *,
    bidder_name: str = "",
    enter_rates: list[float | str | None] | None = None,
    with_estimated_rates: bool = False,
) -> bytes:
    """Create a synthetic multi-row header BOQ with blank spacer & hidden columns."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "BoQ1"

    ws.cell(1, 1, "Item Rate BoQ")
    ws.cell(4, 1, "Tender Inviting Authority : State PWD")
    ws.cell(6, 1, "Contract No: PWD/TEST/2026")
    ws.cell(8, 1, f"Name of the Bidder/ Bidding Firm / Company : {bidder_name}".rstrip())
    ws.merge_cells("A1:I1")

    # Multi-row header: Row 10 type markers, Row 11 real column labels, Row 12 col numbers
    ws.cell(10, 1, "NUMBER #")
    ws.cell(10, 2, "TEXT #")
    ws.cell(10, 4, "NUMBER #")
    ws.cell(10, 5, "TEXT #")
    ws.cell(10, 7, "NUMBER #")
    ws.cell(10, 9, "NUMBER #")
    ws.cell(10, 10, "TEXT #")

    ws.cell(11, 1, "Sl. No.")
    ws.cell(11, 2, "Item Description")
    ws.cell(11, 3, "Hidden Internal Code")
    ws.column_dimensions["C"].hidden = True
    ws.cell(11, 4, "Quantity")
    ws.cell(11, 5, "Units")
    ws.cell(11, 6, "Estimated Rate in Rs.")
    ws.cell(11, 7, "BASIC RATE In Figures To be entered by the Bidder Rs.")
    ws.cell(11, 8, "Spacer")
    ws.column_dimensions["H"].hidden = True
    ws.cell(11, 9, "TOTAL AMOUNT Without Taxes in Rs.")
    ws.cell(11, 10, "TOTAL AMOUNT In Words")

    for c in range(1, 11):
        ws.cell(12, c, float(c))

    # Row 13: section heading (has serial number but NO quantity/unit/rate)
    ws.cell(13, 1, 1)
    ws.cell(13, 2, "REBARING WORK")

    rates = enter_rates if enter_rates is not None else [None, None, None]

    # Row 14: item 2
    ws.cell(14, 1, 2)
    ws.cell(14, 2, "Double scaffolding work")
    ws.cell(14, 4, 504.80)
    ws.cell(14, 5, "Sqm")
    if with_estimated_rates:
        ws.cell(14, 6, 450)
    if rates[0] is not None:
        ws.cell(14, 7, rates[0])
        ws.cell(14, 9, float(Decimal(str(rates[0])) * Decimal("504.80")))
    else:
        ws.cell(14, 9, "=D14*G14")
        ws.cell(14, 10, "INR Zero Only")

    # Row 15: item 3 (10mm rebar)
    ws.cell(15, 1, 3)
    ws.cell(15, 2, "Rebar 10 mm diameter, 150 mm depth")
    ws.cell(15, 4, 365)
    ws.cell(15, 5, "Nos")
    if rates[1] is not None:
        ws.cell(15, 7, rates[1])
        ws.cell(15, 9, float(Decimal(str(rates[1])) * Decimal("365")))
    else:
        ws.cell(15, 9, 0.0)
        ws.cell(15, 10, "INR Zero Only")

    # Row 16: item 4 (12mm rebar)
    ws.cell(16, 1, 4)
    ws.cell(16, 2, "Rebar 12 mm diameter, 180 mm depth")
    ws.cell(16, 4, 125)
    ws.cell(16, 5, "Nos")
    if rates[2] is not None:
        ws.cell(16, 7, rates[2])
        ws.cell(16, 9, float(Decimal(str(rates[2])) * Decimal("125")))
    else:
        ws.cell(16, 9, 0.0)
        ws.cell(16, 10, "INR Zero Only")

    # Far-right stray scratch columns outside detected header span must NOT pollute items
    ws.cell(15, 20, 99)
    ws.cell(15, 21, "Stray scratch item")
    ws.column_dimensions["T"].hidden = True
    ws.column_dimensions["U"].hidden = True

    # Subtotal & Grand total rows
    ws.cell(17, 1, "Total in Figures")
    ws.cell(17, 9, 0.0 if rates[0] is None else 1000.0)
    ws.cell(17, 10, "INR Zero Only")

    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def test_generic_workbook_nonconsecutive_headers_template_role_and_row_classes(
    tmp_path: Path,
) -> None:
    """Verify multi-row headers, hidden cols, blank vs 0, section hierarchy, template role."""
    tpl_path = tmp_path / "template.xlsx"
    tpl_path.write_bytes(_build_nonconsecutive_boq_xlsx())

    out = parse_document(tpl_path, "doc_tpl", "template.xlsx", "h_tpl")
    pd_doc = out.parsed_document
    assert pd_doc.processing_status == "completed"
    assert pd_doc.document_role == "employer_template"
    assert pd_doc.workbook_summary is not None
    assert pd_doc.workbook_summary.hidden_column_count >= 2
    assert pd_doc.workbook_summary.bidder_name_present is False

    items, warnings = extract_boq_items_from_documents([pd_doc])
    work_items = [i for i in items if i.row_classification == "work_item"]
    headings = [i for i in items if i.row_classification == "section_heading"]
    totals = [i for i in items if i.row_classification in {"subtotal", "grand_total"}]

    assert len(headings) == 1
    assert headings[0].description == "REBARING WORK"
    assert len(work_items) == 3
    assert len(totals) == 1
    assert all(i.section_title == "REBARING WORK" for i in work_items)

    # Blank rates remain None even when formula/cached amount shows 0
    assert all(i.estimated_rate is None for i in work_items)
    assert all(i.is_blank_rate is True for i in work_items)
    assert all(i.is_zero_rate is False for i in work_items)
    assert work_items[0].formula_text == "=D14*G14"

    # Distinct rebar variants stay distinct with composite IDs and exact cell coordinates
    assert len({i.composite_item_id for i in work_items}) == 3
    assert work_items[1].source_references[0].cell_ref == "B15"
    assert work_items[1].source_references[0].row_start == 15

    # Stray out-of-table scratch text never enters BOQ items
    assert not any("Stray scratch item" in i.description for i in items)


def test_contractor_completed_bid_distinguishes_explicit_zero_from_blank(
    tmp_path: Path,
) -> None:
    """Verify explicit 0 bidder rate is preserved distinctly from blank missing rate."""
    bid_path = tmp_path / "contractor_bid.xlsx"
    bid_path.write_bytes(
        _build_nonconsecutive_boq_xlsx(
            bidder_name="Apex Builders Pvt Ltd",
            enter_rates=[100.0, 0.0, None],
        )
    )

    out = parse_document(bid_path, "doc_bid", "contractor_bid.xlsx", "h_bid")
    assert out.parsed_document.document_role == "contractor_bid"
    assert out.parsed_document.workbook_summary is not None
    assert out.parsed_document.workbook_summary.bidder_name_present is True

    items, _ = extract_boq_items_from_documents([out.parsed_document])
    work_items = [i for i in items if i.row_classification == "work_item"]
    assert len(work_items) == 3

    assert work_items[0].estimated_rate == Decimal("100")
    assert work_items[0].is_blank_rate is False
    assert work_items[0].is_zero_rate is False

    # Item 1 (row 15) has explicit 0.0 rate
    assert work_items[1].estimated_rate == Decimal("0")
    assert work_items[1].is_zero_rate is True
    assert work_items[1].is_blank_rate is False

    # Item 2 (row 16) has blank rate -> stays None, not zero
    assert work_items[2].estimated_rate is None
    assert work_items[2].is_blank_rate is True
    assert work_items[2].is_zero_rate is False


def test_ambiguous_headers_never_guessed_and_flagged_for_review(tmp_path: Path) -> None:
    """Verify ambiguous multi-numeric columns preserve raw text and flag review."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "UnknownSheet"
    ws.append(["Col A", "Details", "Val 1", "Val 2", "Val 3"])
    ws.append(["1", "Concrete M30 grade", 100, 5000, 500000])
    p = tmp_path / "ambig.xlsx"
    wb.save(p)
    wb.close()

    out = parse_document(p, "doc_amb", "ambig.xlsx", "h_amb")
    items, _ = extract_boq_items_from_documents([out.parsed_document])
    assert out.parsed_document.document_role == "unknown"
    assert any(i.needs_review for i in items)


@pytest.mark.integration
def test_real_hospital_xls_boq_structure_roles_and_counts() -> None:
    """Real-world integration check against unmodified data/real_world/.../BOQ_164128.xls."""
    xls_path = Path("data/real_world/JSBCCL_65_2026_27/BOQ_164128.xls")
    out = parse_document(xls_path, "real_xls", xls_path.name, "h_real_xls")
    pd_doc = out.parsed_document

    assert pd_doc.processing_status == "completed"
    assert pd_doc.detected_format == "xls_biff80"
    assert pd_doc.document_role == "employer_template"
    assert pd_doc.workbook_summary is not None
    wb_sum = pd_doc.workbook_summary
    assert wb_sum.sheet_names == ["BoQ1", "Macros"]
    assert wb_sum.contract_reference == "JSBCCL/65/2026-27"
    assert wb_sum.bidder_name_present is False
    assert wb_sum.formula_limitation_note is not None

    items, _ = extract_boq_items_from_documents([pd_doc])
    work_items = [i for i in items if i.row_classification == "work_item"]
    headings = [i for i in items if i.row_classification == "section_heading"]

    assert len(work_items) >= 1300
    assert len(headings) >= 800
    assert all(i.is_blank_rate is True and i.estimated_rate is None for i in work_items)
    assert any("REBARING WORK" in h.description for h in headings)
    assert any("double scaffolding" in i.description.lower() for i in work_items)
    assert any(
        "10 mm dia" in i.description.lower() and i.quantity == Decimal("365") for i in work_items
    )
    assert any(
        "12 mm dia" in i.description.lower() and i.quantity == Decimal("125") for i in work_items
    )
    # Far-right scratch cols IE..II must not produce spurious sluice items from hidden columns
    assert not any(
        "sluice" in i.description.lower() and i.quantity == Decimal("213") for i in items
    )
