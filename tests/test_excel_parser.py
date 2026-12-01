"""Tests for the openpyxl Excel and CSV parser in core.parsing.excel_parser."""

from __future__ import annotations

from pathlib import Path

import openpyxl

from core.parsing.excel_parser import parse_csv, parse_excel


def _create_multi_sheet_boq(path: Path) -> None:
    """Create a synthetic multi-sheet XLSX BOQ with formulas, merged cells, and Indian format."""
    wb = openpyxl.Workbook()

    ws1 = wb.active
    ws1.title = "Earthwork"
    ws1.merge_cells("A1:F1")
    ws1["A1"] = "BILL OF QUANTITIES - ROAD PROJECT"
    ws1.append(["Item No", "Description", "Quantity", "Unit", "Rate", "Amount"])
    # Row 3 blank intentionally to verify real row numbering
    ws1.append([])
    ws1.append(["1.01", "Excavation in hard rock", 1500, "cum", 425.50, "=C4*E4"])
    ws1["E4"].number_format = "₹#,##0.00"

    ws2 = wb.create_sheet("Concrete & Notes")
    ws2.append(["Item No", "Description", "Qty", "Unit", "Rate", "GST %", "Notes"])
    ws2.append(["2.01", "M25 RCC Culvert", 250, "cum", 6500, 18, "Includes curing; formwork extra"])

    wb.save(path)


def test_parse_excel_multi_sheet_preserves_rows_values_and_formula_warnings(tmp_path: Path) -> None:
    """Verify multi-sheet extraction, exact row numbers, values, and uncached formula warning."""
    xlsx_path = tmp_path / "boq_sample.xlsx"
    _create_multi_sheet_boq(xlsx_path)

    parsed = parse_excel(
        file_path=xlsx_path,
        document_id="doc_xlsx_1",
        filename="boq_sample.xlsx",
        content_hash="hash_xlsx",
    )

    assert parsed.processing_status == "completed"
    assert len(parsed.text_segments) >= 4

    sheets = {seg.source.sheet_name for seg in parsed.text_segments}
    assert sheets == {"Earthwork", "Concrete & Notes"}
    assert all(seg.source.page_no is None for seg in parsed.text_segments)
    assert all(seg.kind == "spreadsheet_row" for seg in parsed.text_segments)

    earthwork_rows = {
        seg.source.row_start: seg
        for seg in parsed.text_segments
        if seg.source.sheet_name == "Earthwork"
    }
    assert 4 in earthwork_rows
    row4_text = earthwork_rows[4].text
    assert "1.01" in row4_text
    assert "Excavation in hard rock" in row4_text
    assert "1500" in row4_text
    assert "425.5" in row4_text
    assert "=C4*E4" in row4_text

    assert any("formula" in w.lower() and "=c4*e4" in w.lower() for w in parsed.warnings)

    concrete_rows = {
        seg.source.row_start: seg
        for seg in parsed.text_segments
        if seg.source.sheet_name == "Concrete & Notes"
    }
    assert 2 in concrete_rows
    assert "M25 RCC Culvert" in concrete_rows[2].text
    assert "6500" in concrete_rows[2].text
    assert "18" in concrete_rows[2].text


def test_parse_invalid_excel_returns_failed_status(tmp_path: Path) -> None:
    """Verify corrupted XLSX files return failed status with clear warning."""
    bad_xlsx = tmp_path / "bad.xlsx"
    bad_xlsx.write_bytes(b"corrupt_xlsx_bytes")

    parsed = parse_excel(
        file_path=bad_xlsx,
        document_id="doc_bad_xlsx",
        filename="bad.xlsx",
        content_hash="hash_bad_xlsx",
    )

    assert parsed.processing_status == "failed"
    assert parsed.text_segments == []
    assert parsed.warnings


def test_parse_csv_preserves_row_numbers_and_values(tmp_path: Path) -> None:
    """Verify CSV parsing preserves 1-based row numbers and cell content."""
    csv_path = tmp_path / "boq.csv"
    csv_path.write_text(
        "Item No,Description,Quantity,Unit,Rate\n1.01,Bituminous Macadam,500,MT,5200\n",
        encoding="utf-8",
    )

    parsed = parse_csv(
        file_path=csv_path,
        document_id="doc_csv_1",
        filename="boq.csv",
        content_hash="hash_csv",
    )

    assert parsed.processing_status == "completed"
    assert len(parsed.text_segments) == 2
    assert parsed.text_segments[0].source.row_start == 1
    assert parsed.text_segments[1].source.row_start == 2
    assert parsed.text_segments[1].source.page_no is None
    assert "Bituminous Macadam" in parsed.text_segments[1].text
    assert "5200" in parsed.text_segments[1].text
