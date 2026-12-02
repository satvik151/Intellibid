"""Tests-first coverage for Phase 4 demo dataset & pipeline integration fixes."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from backend.database import Base, create_db_engine, create_session_factory, get_db
from backend.dependencies import get_app_settings, get_llm_client, get_vector_store
from backend.main import create_app
from backend.models import V2TenderAnalysis
from core.config import Settings
from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference
from core.contracts_v2_eval import BOQPricingRule, FormulaSpec, TenderSummary
from core.extraction.contractor_extractor import extract_contractor_profile
from core.llm.base import FakeLLMClient


def test_contractor_extractor_skips_bulk_boq_work_item_rows_from_llm_chunks() -> None:
    """150 contractor BOQ work items must parse deterministically without inflating LLM chunks."""
    narrative_doc = ParsedDocument(
        document_id="c_pdf",
        content_hash="h_c_pdf",
        parser_version="2.1b",
        processing_status="completed",
        text_segments=[
            ParsedSegment(
                segment_id="cp1",
                text="Quoted total INR 1,18,40,00,000.00. Proposed completion 24 months.",
                kind="paragraph",
                source=SourceReference(
                    document_id="c_pdf",
                    filename="01_technical_bid.pdf",
                    page_no=1,
                ),
            )
        ],
    )
    boq_segs = [
        ParsedSegment(
            segment_id=f"cb{i}",
            text=f"Item {i}: RCC M30 slab concrete rebar work 12mm.",
            kind="spreadsheet_row",
            metadata={"row_classification": "work_item"},
            source=SourceReference(
                document_id="c_boq",
                filename="02_priced_boq.xlsx",
                sheet_name="BOQ",
                row_start=10 + i,
                row_end=10 + i,
            ),
        )
        for i in range(150)
    ]
    boq_doc = ParsedDocument(
        document_id="c_boq",
        content_hash="h_c_boq",
        parser_version="2.1b",
        processing_status="completed",
        document_role="contractor_bid",
        text_segments=boq_segs,
    )

    fake_llm = FakeLLMClient(
        responses=[
            '{"quoted_amount": "1184000000", "currency": "INR", "proposed_duration": 24, '
            '"proposed_duration_unit": "months"}'
        ]
    )
    profile = extract_contractor_profile(
        contractor_id="ctr_a",
        contractor_name="Vertex InfraWorks",
        parsed_docs=[narrative_doc, boq_doc],
        llm_client=fake_llm,
        model="qwen3:4b",
    )
    assert fake_llm.metrics.inference_requests == 1
    assert "concrete" not in str(fake_llm.calls[0]["user"]).lower()
    assert len(profile.boq_items) == 150


def test_approve_tender_analysis_also_approves_formulas_and_pricing_rules(tmp_path: Path) -> None:
    """Approving tender analysis marks draft formulas and pricing rules approved cleanly."""
    db_path = tmp_path / "approve_formulas.db"
    settings = Settings(
        database_url=f"sqlite+pysqlite:///{db_path}",
        storage_root=str(tmp_path / "storage"),
        cache_dir=str(tmp_path / "cache"),
        ocr_available=False,
    )
    engine = create_db_engine(settings.database_url)
    Base.metadata.create_all(engine)
    session_factory = create_session_factory(engine)

    app = create_app(settings_override=settings, init_database_on_startup=False)

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_app_settings] = lambda: settings
    app.dependency_overrides[get_llm_client] = lambda: FakeLLMClient(responses=[])
    app.dependency_overrides[get_vector_store] = lambda: None
    client = TestClient(app)

    proj = client.post(
        "/api/v2/projects",
        json={"name": "Demo Hosp", "category": "Hospitals", "procurement_type": "government"},
    ).json()
    pid = proj["project_id"]

    now = datetime.now(UTC)
    ta_id = "ta_fmt_check"
    ts = TenderSummary(
        project_title="Demo Hosp",
        project_category="Hospitals",
        formulas=[
            FormulaSpec(
                formula_id="fmt_cap",
                name="Bid Capacity",
                expression="A * N * 2 - B",
                review_status="draft",
            )
        ],
        pricing_rules=[
            BOQPricingRule(
                rule_id="pr_1",
                rule_type="unit_rate_governs",
                description="Unit rate governs.",
                approved=False,
            )
        ],
        review_status="draft",
    )
    with session_factory() as db:
        db.add(
            V2TenderAnalysis(
                id=ta_id,
                project_id=pid,
                status="awaiting_review",
                summary_payload={
                    "criteria_version": 1,
                    "tender_summary": ts.model_dump(mode="json"),
                    "updated_at": now.isoformat(),
                },
                created_at=now,
            )
        )
        db.commit()

    resp = client.post(f"/api/v2/tender-analyses/{ta_id}/approve")
    assert resp.status_code == 200
    body = resp.json()["tender_summary"]
    assert body["review_status"] == "approved"
    assert body["formulas"][0]["review_status"] == "approved"
    assert body["pricing_rules"][0]["approved"] is True


def test_generated_demo_datasets_pass_independent_validator() -> None:
    """Flagship, live_mini, and scale_25 fixtures satisfy all schema and Decimal totals."""
    from scripts.demo.validate_demo_dataset import validate_all

    result = validate_all()
    assert result["status"] == "PASSED"
    assert result["flagship_boq_items"] == 150
    assert result["flagship_sbd_pages"] >= 28
    assert result["mini_boq_items"] == 12
    assert result["mini_pages"] >= 5
    assert result["scale_25_rows"] == 25


def test_production_boq_extractor_parses_flagship_and_contractor_anomalies() -> None:
    """Real spreadsheet parser + BOQ extractor handles all 150 employer & contractor B items."""
    from decimal import Decimal

    from core.extraction.boq_extractor import extract_boq_items_from_documents
    from core.financial.calculations import check_line_amount
    from core.parsing.document_parser import parse_document

    root = Path(__file__).resolve().parents[1] / "data" / "demo" / "hospital_flagship"
    emp_doc = parse_document(
        file_path=root / "tender" / "04_employer_boq.xlsx",
        document_id="emp_boq",
        filename="04_employer_boq.xlsx",
        content_hash="emp_h",
    ).parsed_document
    emp_doc.document_role = "employer_boq"
    emp_items, _ = extract_boq_items_from_documents([emp_doc])
    work_items = [it for it in emp_items if it.row_classification == "work_item"]
    assert len(work_items) == 150
    total = sum((it.estimated_amount or Decimal("0")) for it in work_items)
    assert total == Decimal("1200000000.00")

    ctr_b_doc = parse_document(
        file_path=root / "contractors" / "B_apexbuild_engineering" / "02_priced_boq.xlsx",
        document_id="ctr_b_boq",
        filename="02_priced_boq.xlsx",
        content_hash="ctr_b_h",
    ).parsed_document
    ctr_b_doc.document_role = "contractor_bid"
    b_items, _ = extract_boq_items_from_documents([ctr_b_doc])
    b_work = [it for it in b_items if it.row_classification == "work_item"]
    assert len(b_work) == 150
    arith_mismatches = [
        it
        for it in b_work
        if check_line_amount(it.quantity, it.estimated_rate, it.estimated_amount)[2]
    ]
    assert len(arith_mismatches) == 3
    assert sum(1 for it in b_work if it.is_zero_rate) == 12


def test_deterministic_tender_rules_extract_flagship_schedules_and_conflicts() -> None:
    """Real PDF parser + tender rules extract flagship equipment, personnel, formula & conflicts."""
    from core.extraction.tender_rules import enrich_tender_summary_with_rules
    from core.parsing.document_parser import parse_document

    root = Path(__file__).resolve().parents[1] / "data" / "demo" / "hospital_flagship" / "tender"
    docs = []
    for idx, fname in enumerate(
        [
            "01_notice_inviting_tender.pdf",
            "02_standard_bidding_document.pdf",
            "05_equipment_requirements.pdf",
            "06_personnel_requirements.pdf",
            "09_corrigendum_01.pdf",
        ],
        start=1,
    ):
        parsed = parse_document(
            file_path=root / fname,
            document_id=f"tdoc_{idx}",
            filename=fname,
            content_hash=f"th_{idx}",
        ).parsed_document
        parsed.document_role = "tender"
        docs.append(parsed)

    summary = enrich_tender_summary_with_rules(
        TenderSummary(project_title="Hospital Demo", project_category="Hospitals"),
        docs,
    )
    assert len(summary.tender_conflicts) >= 2
    assert any(f.expression.replace(" ", "") == "A*N*2-B" for f in summary.formulas)
    assert len(summary.equipment_requirements) == 12
    assert len(summary.personnel_requirements) == 10
    assert any(r.rule_type == "deemed_included_blank_rate" for r in summary.pricing_rules)
    assert any(s.gates_financial_access for s in summary.evaluation_stages)
