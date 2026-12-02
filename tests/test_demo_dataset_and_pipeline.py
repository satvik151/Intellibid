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
