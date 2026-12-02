"""Phase 2.1B integration & synthetic contractor scenario tests (Sections 24, 25, 27)."""

from __future__ import annotations

import io
import time
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

from core.config import get_settings
from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference
from core.contracts_v2_eval import (
    BOQPricingRule,
    ConditionNode,
    ContractorProfile,
    EvaluationCriterion,
    TenderSummary,
)
from core.evaluation.engine import evaluate_contractor
from core.extraction.boq_extractor import extract_boq_items_from_documents
from core.extraction.boq_specs import summarize_boq_technical_specs
from core.extraction.tender_extractor import extract_tender_summary
from core.extraction.tender_rules import enrich_tender_summary_with_rules
from core.llm.base import FakeLLMClient
from core.matching.embeddings import SentenceTransformerEmbedder
from core.matching.vector_store import ContractorVectorStore
from core.parsing.document_parser import parse_document


def _synthetic_contractor_boq_xlsx() -> bytes:
    """Create a clearly labelled SYNTHETIC contractor BOQ fixture for controlled tests."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "BoQ1"
    ws.cell(1, 1, "SYNTHETIC DEVELOPMENT FIXTURE - NOT A GENUINE BID")
    ws.cell(6, 1, "Contract No: SYNTH/2026")
    ws.cell(8, 1, "Name of the Bidder/ Bidding Firm / Company : Synthetic Civil Contractors")
    ws.cell(11, 1, "Sl. No.")
    ws.cell(11, 2, "Item Description")
    ws.cell(11, 4, "Quantity")
    ws.cell(11, 5, "Units")
    ws.cell(11, 7, "BASIC RATE In Figures To be entered by the Bidder Rs.")
    ws.cell(11, 9, "TOTAL AMOUNT Without Taxes in Rs.")

    # Row 13: Rebar 10 mm dia (exact dimension changed vs tender 12 mm item) + zero rate
    ws.cell(13, 1, 1)
    ws.cell(13, 2, "Rebar 10 mm Dia x 14 mm holes dia x 150 mm depth")
    ws.cell(13, 4, 365)
    ws.cell(13, 5, "Nos")
    ws.cell(13, 7, 0.0)
    ws.cell(13, 9, 0.0)

    # Row 14: Double scaffolding - qty changed + arithmetic discrepancy
    ws.cell(14, 1, 2)
    ws.cell(14, 2, "Double scaffolding system")
    ws.cell(14, 4, 600)
    ws.cell(14, 5, "Sqm")
    ws.cell(14, 7, 100)
    ws.cell(14, 9, 75000)

    # Row 15: Concrete M25 - blank rate
    ws.cell(15, 1, 3)
    ws.cell(15, 2, "Structural Concrete M30")
    ws.cell(15, 4, 50)
    ws.cell(15, 5, "Cum")
    ws.cell(15, 9, 0.0)

    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def test_synthetic_contractor_multi_defect_scenario(tmp_path: Path) -> None:
    """Controlled test covering zero rate, missing rate, qty/dim/arith drift, and missing docs."""
    tender_xlsx = openpyxl.Workbook()
    ws_t = tender_xlsx.active
    ws_t.title = "BoQ1"
    ws_t.append(["Sl. No.", "Item Description", "Quantity", "Units", "BASIC RATE"])
    ws_t.append(["1", "Rebar 12 mm Dia x 16 mm holes dia x 180 mm depth", 125, "Nos", None])
    ws_t.append(["2", "Double scaffolding system", 500, "Sqm", None])
    ws_t.append(["3", "Structural Concrete M30", 50, "Cum", None])
    t_path = tmp_path / "t.xlsx"
    tender_xlsx.save(t_path)
    tender_xlsx.close()

    b_path = tmp_path / "synthetic_bid.xlsx"
    b_path.write_bytes(_synthetic_contractor_boq_xlsx())

    t_doc = parse_document(t_path, "dt", "t.xlsx", "ht").parsed_document
    b_doc = parse_document(b_path, "db", "synthetic_bid.xlsx", "hb").parsed_document
    t_items, _ = extract_boq_items_from_documents([t_doc])
    b_items, _ = extract_boq_items_from_documents([b_doc])

    bid_pdf = ParsedDocument(
        document_id="db_txt",
        content_hash="hb_txt",
        parser_version="1.0",
        processing_status="completed",
        text_segments=[
            ParsedSegment(
                segment_id="s1",
                text=(
                    "SYNTHETIC DEVELOPMENT FIXTURE: Completion 36 months. "
                    "Road signage works excluded by others."
                ),
                kind="paragraph",
                source=SourceReference(document_id="db_txt", filename="bid.pdf", page_no=1),
            )
        ],
    )

    tender_summary = TenderSummary(
        project_title="Synthetic Procurement Case",
        project_category="Hospitals",
        completion_duration=30,
        completion_duration_unit="months",
        boq_items=t_items,
        pricing_rules=[
            BOQPricingRule(
                rule_id="pr_deemed",
                rule_type="deemed_included_blank_rate",
                description="Blank rates deemed covered",
                approved=True,
            )
        ],
        criteria=[
            EvaluationCriterion(
                criterion_id="c_time",
                category="timeline",
                title="Completion Time",
                description="30 months",
                mandatory=True,
                criterion_type="duration",
                expected_value="30",
                expected_unit="months",
                comparison_operator="maximum",
                review_status="approved",
            ),
            EvaluationCriterion(
                criterion_id="c_iso",
                category="documentation",
                title="ISO 9001 Certificate",
                description="Valid ISO 9001 certificate",
                mandatory=True,
                criterion_type="document_presence",
                expected_value="ISO 9001",
                review_status="approved",
            ),
            EvaluationCriterion(
                criterion_id="c_cond",
                category="financial",
                title="Conditional Turnover",
                description="Turnover >= 5 Cr AND 1 Hospital project >= 10 Cr",
                criterion_type="complex",
                condition_tree=ConditionNode(
                    op="AND",
                    children=[
                        ConditionNode(
                            op="minimum", field="annual_turnover", expected_value="50000000"
                        ),
                        ConditionNode(
                            op="minimum_project_count",
                            field="Hospital",
                            expected_value="1",
                            expected_min="100000000",
                        ),
                    ],
                ),
                review_status="approved",
            ),
        ],
        review_status="approved",
    )

    profile = ContractorProfile(
        contractor_id="ctr_synth",
        contractor_name="Synthetic Civil Contractors",
        annual_turnover=Decimal("80000000"),
        similar_projects=[{"category": "Hospital", "value": "120000000", "certificate": True}],
        proposed_duration=36,
        proposed_duration_unit="months",
        supplied_documents=["Bid Security"],
        boq_items=b_items,
    )
    ev = evaluate_contractor(
        contractor_profile=profile,
        contractor_docs=[b_doc, bid_pdf],
        tender_summary=tender_summary,
        llm_client=FakeLLMClient(responses=[]),
        model="qwen3:4b",
    )
    by_cid = {f.criterion_id: f for f in ev.criterion_findings}
    assert by_cid["c_time"].status == "Deviation"
    assert by_cid["c_iso"].status == "Insufficient Evidence"
    assert by_cid["c_cond"].status == "Meets Requirement"

    by_tno = {r.item_number: r for r in ev.boq_comparison}
    # Item 1 shares item_number='1' with changed dimension (12mm vs 10mm) -> flagged!
    assert "SPECIFICATION_MISMATCH" in by_tno["1"].flags
    assert by_tno["1"].needs_review is True
    assert "QUANTITY_MISMATCH" in by_tno["2"].flags
    assert "ARITHMETIC_DISCREPANCY" in by_tno["2"].flags
    assert "DEEMED_INCLUDED" in by_tno["3"].flags


@pytest.mark.integration
def test_real_hospital_pdf_xls_ingestion_rules_and_faiss_indexing(tmp_path: Path) -> None:
    """End-to-end deterministic real-world integration check on 65SBD.pdf + BOQ_164128.xls."""
    settings = get_settings()
    pdf_path = Path("data/real_world/JSBCCL_65_2026_27/65SBD.pdf")
    xls_path = Path("data/real_world/JSBCCL_65_2026_27/BOQ_164128.xls")

    t0 = time.perf_counter()
    pdf_out = parse_document(
        pdf_path,
        "rw_pdf",
        pdf_path.name,
        "h_rw_pdf",
        ocr_available=settings.ocr_available,
        tesseract_cmd=settings.tesseract_cmd,
    )
    pdf_dt = time.perf_counter() - t0
    pd_pdf = pdf_out.parsed_document
    assert pdf_out.page_count == 108
    assert pd_pdf.parse_coverage["extracted_pages"] == 108
    # Zero-image divider pages 71 and 87 are NOT stuck in ocr_required_pages
    assert 71 not in pd_pdf.parse_coverage["ocr_required_pages"]
    assert 87 not in pd_pdf.parse_coverage["ocr_required_pages"]

    t1 = time.perf_counter()
    xls_out = parse_document(xls_path, "rw_xls", xls_path.name, "h_rw_xls")
    xls_dt = time.perf_counter() - t1
    pd_xls = xls_out.parsed_document
    assert pd_xls.document_role == "employer_template"

    boq_specs = summarize_boq_technical_specs([pd_xls])
    assert boq_specs["work_item_count"] >= 1300

    base_summary = TenderSummary(
        project_title="SNMMCH Redevelopment Dhanbad",
        project_category="Hospitals",
    )
    enriched = enrich_tender_summary_with_rules(base_summary, [pd_pdf, pd_xls])
    assert len(enriched.tender_conflicts) >= 2
    assert any(f.expression.replace(" ", "") == "A*N*2-B" for f in enriched.formulas)
    assert any(r.rule_type == "deemed_included_blank_rate" for r in enriched.pricing_rules)
    assert any(s.gates_financial_access for s in enriched.evaluation_stages)
    assert len(enriched.equipment_requirements) >= 10
    assert len(enriched.personnel_requirements) >= 10

    # Verify ONNX all-MiniLM-L6-v2 + FAISS indexing works cleanly on the real tender PDF + BOQ
    embedder = SentenceTransformerEmbedder(device="cpu", cache_dir=tmp_path / "emb")
    store = ContractorVectorStore(storage_root=tmp_path / "vec", embedder=embedder)
    loaded = store.build_or_load(project_id="rw_proj", contractor_id="rw_tender", docs=[pd_pdf])
    assert loaded.metadata.embedding_dim == 384
    assert loaded.index.ntotal >= 100
    hits = store.search(loaded, "Available Bid Capacity A N 2 B", top_k=3)
    assert hits and any("bid capacity" in h.segment.text.lower() for h in hits)
    assert pdf_dt > 0 and xls_dt > 0


def test_tender_extractor_skips_boq_work_item_rows_from_llm_calls() -> None:
    """BOQ work_item spreadsheet rows must never trigger per-row LLM requests."""
    pdf_doc = ParsedDocument(
        document_id="t_pdf",
        content_hash="h_t_pdf",
        parser_version="2.1b",
        processing_status="completed",
        text_segments=[
            ParsedSegment(
                segment_id="p1",
                text="Minimum average annual turnover required is Rs 100 Crore.",
                kind="paragraph",
                source=SourceReference(document_id="t_pdf", filename="sbd.pdf", page_no=1),
            )
        ],
    )
    boq_segments = [
        ParsedSegment(
            segment_id=f"r{i}",
            text=f"Item {i}: Supply and fixing M25 concrete lintel 150 mm thick.",
            kind="spreadsheet_row",
            metadata={"row_classification": "work_item"},
            source=SourceReference(
                document_id="t_boq",
                filename="boq.xls",
                sheet_name="BoQ1",
                row_start=14 + i,
                row_end=14 + i,
            ),
        )
        for i in range(50)
    ]
    boq_doc = ParsedDocument(
        document_id="t_boq",
        content_hash="h_t_boq",
        parser_version="2.1b",
        processing_status="completed",
        document_role="employer_template",
        text_segments=boq_segments,
    )
    fake_llm = FakeLLMClient(responses=['{"project_title": "Test Project", "criteria": []}'])
    summary, _stats = extract_tender_summary(
        parsed_docs=[pdf_doc, boq_doc],
        project_title="Test Project",
        project_category="Hospitals",
        currency="INR",
        llm_client=fake_llm,
        model="qwen3:4b",
    )
    assert fake_llm.metrics.inference_requests == 1
    assert "concrete" not in str(fake_llm.calls[0]["user"]).lower()
    assert summary.project_title == "Test Project"
