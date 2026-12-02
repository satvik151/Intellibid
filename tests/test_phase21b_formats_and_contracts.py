"""Tests-first suite for Phase 2.1B Checkpoints 1-2: signatures, limits, contracts."""

from __future__ import annotations

import io
from decimal import Decimal
from pathlib import Path

import fitz
import openpyxl
import pytest

from backend.database import create_db_engine, init_db
from backend.errors import AppError
from backend.services.storage import validate_upload_bytes
from core.config import Settings
from core.contracts_v2 import ParsedDocument, SourceReference
from core.contracts_v2_eval import (
    BOQItem,
    ConditionNode,
    EquipmentRequirement,
    FormulaSpec,
    PersonnelRequirement,
    TenderConflict,
    TenderSummary,
    WorkbookSummary,
)
from core.parsing.document_parser import parse_document
from core.parsing.pdf_parser import parse_pdf


def _real_xls_bytes() -> bytes:
    """Read header+body bytes of a valid OLE CFBF XLS container (BOQ_164128 or minimal copy)."""
    real_xls = Path("data/real_world/JSBCCL_65_2026_27/BOQ_164128.xls")
    return real_xls.read_bytes()


def _valid_xlsx_bytes() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "BOQ"
    ws.append(["Sl No", "Description", "Quantity", "Unit", "Rate", "Amount"])
    ws.append(["1", "M30 concrete", 10, "cum", 5000, 50000])
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def test_settings_allows_xls_and_validates_genuine_xls_and_spoofed_extensions(
    tmp_path: Path,
) -> None:
    """Verify .xls acceptance, XLS-as-XLSX spoofing rejection, and non-workbook OLE rejection."""
    settings = Settings(database_url=f"sqlite:///{tmp_path / 't.db'}")
    assert ".xls" in settings.allowed_extensions

    # Real XLS passes upload signature validation
    xls_bytes = _real_xls_bytes()
    name, ext, media = validate_upload_bytes("template.xls", xls_bytes, settings)
    assert ext == ".xls"
    assert "ms-excel" in media

    # Binary XLS renamed to .xlsx MUST be rejected cleanly
    with pytest.raises(AppError) as exc_spoof:
        validate_upload_bytes("spoofed.xlsx", xls_bytes, settings)
    assert exc_spoof.value.code == "INVALID_DOCUMENT"

    # Non-workbook OLE container (CFBF magic bytes, no Excel Workbook stream) MUST be rejected
    fake_ole = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 4096
    with pytest.raises(AppError) as exc_ole:
        validate_upload_bytes("not_excel.xls", fake_ole, settings)
    assert exc_ole.value.code == "INVALID_DOCUMENT"

    # Valid XLSX passes
    _, ext_x, _ = validate_upload_bytes("good.xlsx", _valid_xlsx_bytes(), settings)
    assert ext_x == ".xlsx"

    # Unsupported extension rejected
    with pytest.raises(AppError) as exc_bad_ext:
        validate_upload_bytes("drawing.dwg", b"AC1027", settings)
    assert exc_bad_ext.value.code == "UNSUPPORTED_FILE_TYPE"


def test_document_parser_rejects_spoofed_xls_renamed_to_xlsx_without_openpyxl_crash(
    tmp_path: Path,
) -> None:
    """Verify parse_document detects OLE binary disguised as .xlsx cleanly."""
    spoof_path = tmp_path / "spoofed.xlsx"
    spoof_path.write_bytes(_real_xls_bytes())

    out = parse_document(spoof_path, "doc_spoof", "spoofed.xlsx", "h_spoof")
    assert out.parsed_document.processing_status == "failed"
    assert any(
        "xls" in w.lower() or "signature" in w.lower() or "mismatch" in w.lower()
        for w in out.parsed_document.warnings
    )


def test_corrupted_xls_returns_failed_status_cleanly(tmp_path: Path) -> None:
    """Verify corrupted binary .xls produces clean failed status without crashing."""
    bad_xls = tmp_path / "corrupt.xls"
    bad_xls.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\xff" * 1024)

    out = parse_document(bad_xls, "doc_bad_xls", "corrupt.xls", "h_bad_xls")
    assert out.parsed_document.processing_status == "failed"
    assert out.parsed_document.warnings


def test_digital_section_divider_page_without_images_not_marked_needs_ocr(
    tmp_path: Path,
) -> None:
    """Verify 0-image short divider pages like SECTION 6 FORM OF BID stay 'completed'."""
    pdf_path = tmp_path / "divider.pdf"
    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_text((72, 72), "SECTION 6\nFORM OF BID")
    p2 = doc.new_page()
    p2.insert_text(
        (72, 72),
        "Detailed specification for reinforced cement concrete M30 bridge works.",
    )
    doc.save(pdf_path)
    doc.close()

    res = parse_pdf(
        pdf_path,
        "doc_div",
        "divider.pdf",
        "h_div",
        ocr_available=False,
    )
    assert res.parsed_document.processing_status == "completed"
    assert res.page_count == 2


def test_additive_v2_contracts_and_stage_lock_table(tmp_path: Path) -> None:
    """Verify backward-compatible additive V2 fields and non-destructive V2StageLock init."""
    src = SourceReference(
        document_id="doc1",
        filename="boq.xls",
        sheet_name="BoQ1",
        row_start=16,
        row_end=16,
        column_letter="B",
        column_index=2,
        cell_ref="B16",
        header_role="description",
        source_text="Rebar 10 mm",
    )
    assert src.cell_ref == "B16"
    assert src.column_letter == "B"

    pd_doc = ParsedDocument(
        document_id="doc1",
        content_hash="h1",
        parser_version="2.0",
        processing_status="completed",
        detected_format="xls_biff8",
        document_role="employer_template",
        workbook_summary=WorkbookSummary(
            detected_format="xls_biff8",
            document_role="employer_template",
            sheet_names=["BoQ1"],
            visible_sheets=["BoQ1"],
            total_rows=2168,
            work_item_count=1309,
        ),
    )
    assert pd_doc.document_role == "employer_template"

    item = BOQItem(
        boq_item_id="b1",
        description="Rebar 10 mm dia",
        quantity=Decimal("365"),
        unit="Nos",
        row_classification="work_item",
        is_blank_rate=True,
        deemed_included=False,
        extracted_specs={"diameter_mm": "10"},
        source_references=[src],
    )
    assert item.is_blank_rate is True

    cond = ConditionNode(
        op="AND",
        children=[
            ConditionNode(op="minimum", field="annual_turnover", expected_value="10000000"),
            ConditionNode(op="minimum", field="similar_work_count", expected_value="2"),
        ],
    )
    assert cond.op == "AND"

    formula = FormulaSpec(
        formula_id="bid_cap",
        name="Available Bid Capacity",
        expression="A * N * 2 - B",
        comparison_operator="minimum",
        variables={"A": "Max annual value", "N": "Years", "B": "Existing commitments"},
    )
    assert formula.expression == "A * N * 2 - B"

    conflict = TenderConflict(
        conflict_id="cf1",
        topic="estimated_budget",
        classification="contradiction",
        description="Notice vs IFB project estimate differs.",
    )
    summary = TenderSummary(
        project_title="Hospital",
        project_category="Hospitals",
        tender_conflicts=[conflict],
        equipment_requirements=[EquipmentRequirement(name="Tower Crane", min_quantity=2)],
        personnel_requirements=[PersonnelRequirement(role="Site Engineer", required_count=4)],
    )
    assert len(summary.tender_conflicts) == 1

    # Non-destructive init_db creates additive tables cleanly
    db_path = tmp_path / "stage_lock.db"
    engine = create_db_engine(f"sqlite:///{db_path}")
    init_db(engine)
    from sqlalchemy import inspect

    tables = set(inspect(engine).get_table_names())
    assert "v2_stage_locks" in tables
    engine.dispose()
