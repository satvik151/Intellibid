"""Tests-first suite for minimal additive Phase 3 backend integration fixes."""

from __future__ import annotations

import io
from datetime import UTC, datetime
from pathlib import Path

import openpyxl
from fastapi.testclient import TestClient

from backend.database import Base, create_db_engine, create_session_factory, get_db
from backend.dependencies import get_app_settings, get_llm_client, get_vector_store
from backend.main import create_app
from backend.models import V2ContractorEvaluation, V2EvaluationRun, V2TenderAnalysis
from core.config import Settings
from core.contracts_v2_eval import (
    AnalysisProgress,
    ContractorEvaluation,
    ContractorFinancialSummary,
    ContractorProfile,
    FormulaSpec,
    TenderConflict,
    TenderSummary,
)
from core.llm.base import FakeLLMClient


def _build_test_client(tmp_path: Path) -> tuple[TestClient, object]:
    """Create isolated SQLite-backed TestClient for backend extension tests."""
    db_path = tmp_path / "phase3_ext.db"
    settings = Settings(
        database_url=f"sqlite+pysqlite:///{db_path}",
        storage_root=str(tmp_path / "storage"),
        cache_dir=str(tmp_path / "cache"),
        ocr_available=False,
    )
    engine = create_db_engine(settings.database_url)
    Base.metadata.create_all(engine)
    session_factory = create_session_factory(engine)
    fake_llm = FakeLLMClient(responses=[])

    app = create_app(settings_override=settings, init_database_on_startup=False)

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_app_settings] = lambda: settings
    app.dependency_overrides[get_llm_client] = lambda: fake_llm
    app.dependency_overrides[get_vector_store] = lambda: None
    return TestClient(app), session_factory


def _make_boq_xlsx_bytes() -> bytes:
    """Create small workbook with section, work items, blank rate, and M30/M25 specs."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "BoQ1"
    ws.cell(1, 1, "Sl. No.")
    ws.cell(1, 2, "Item Description")
    ws.cell(1, 3, "Quantity")
    ws.cell(1, 4, "Units")
    ws.cell(1, 5, "Estimated Rate")
    ws.cell(2, 1, "1.0")
    ws.cell(2, 2, "SUBSTRUCTURE EARTHWORK")
    ws.cell(3, 1, "1.1")
    ws.cell(3, 2, "RCC M30 grade foundation slab")
    ws.cell(3, 3, 25)
    ws.cell(3, 4, "Cum")
    ws.cell(3, 5, None)
    ws.cell(4, 1, "1.2")
    ws.cell(4, 2, "PCC M15 levelling course")
    ws.cell(4, 3, 10)
    ws.cell(4, 4, "Cum")
    ws.cell(4, 5, 4500)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_health_exposes_non_secret_runtime_capabilities(tmp_path: Path) -> None:
    """Health endpoint returns allowed extensions and AI runtime metadata without secrets."""
    client, _ = _build_test_client(tmp_path)
    resp = client.get("/api/v2/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["database_connected"] is True
    assert ".xls" in body["allowed_extensions"]
    assert body["llm_model"] == "qwen3:4b"
    assert body["embedding_backend"] in {
        "sentence_transformers",
        "onnxruntime",
        "available",
        "unavailable",
    }
    assert "database_url" not in body
    assert "llm_api_key" not in body


def test_documents_list_exposes_format_role_and_stage_lock_and_boq_filters(tmp_path: Path) -> None:
    """List documents exposes stage lock without leaking workbook payload, and BOQ filters work."""
    client, _ = _build_test_client(tmp_path)
    proj = client.post(
        "/api/v2/projects",
        json={"name": "Hospital Block", "category": "Hospitals", "procurement_type": "government"},
    ).json()
    pid = proj["project_id"]
    ctr = client.post(f"/api/v2/projects/{pid}/contractors", json={"name": "Alpha Builders"}).json()

    boq_bytes = _make_boq_xlsx_bytes()
    up_open = client.post(
        f"/api/v2/projects/{pid}/documents",
        files={
            "file": (
                "boq.xlsx",
                boq_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"document_type": "boq"},
    )
    assert up_open.status_code == 201
    open_id = up_open.json()["document_id"]

    up_locked = client.post(
        f"/api/v2/projects/{pid}/documents",
        files={
            "file": (
                "price_bid.xlsx",
                boq_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={
            "document_type": "bid",
            "contractor_id": ctr["contractor_id"],
            "stage_restricted": "true",
        },
    )
    assert up_locked.status_code == 201
    locked_id = up_locked.json()["document_id"]

    docs_resp = client.get(f"/api/v2/projects/{pid}/documents")
    assert docs_resp.status_code == 200
    docs_by_id = {d["document_id"]: d for d in docs_resp.json()}

    assert docs_by_id[open_id]["stage_restricted"] is False
    assert docs_by_id[open_id]["detected_format"] == "xlsx_ooxml"
    assert docs_by_id[open_id]["workbook_summary"] is not None
    assert docs_by_id[open_id]["workbook_summary"]["work_item_count"] == 2
    assert docs_by_id[open_id]["workbook_summary"]["section_heading_count"] == 1

    assert docs_by_id[locked_id]["stage_restricted"] is True
    assert docs_by_id[locked_id]["workbook_summary"] is None

    filtered_boq = client.get(
        f"/api/v2/documents/{open_id}/boq",
        params={"search": "M30", "missing_rate": "true"},
    )
    assert filtered_boq.status_code == 200
    body = filtered_boq.json()
    assert body["total_items"] == 1
    assert "M30" in body["items"][0]["description"]


def test_history_allows_active_run_and_conflict_and_formula_endpoints_persist(
    tmp_path: Path,
) -> None:
    """History works during active evaluation; conflict resolution and formula inputs persist."""
    client, session_factory = _build_test_client(tmp_path)
    proj = client.post(
        "/api/v2/projects",
        json={"name": "Hospital Tender", "category": "Hospitals", "procurement_type": "government"},
    ).json()
    pid = proj["project_id"]
    ctr = client.post(f"/api/v2/projects/{pid}/contractors", json={"name": "Beta Infra"}).json()
    cid = ctr["contractor_id"]

    now = datetime.now(UTC)
    ta_id = "ta_test_01"
    run_id = "run_test_01"
    tender_summary = TenderSummary(
        project_title="Hospital Tender",
        project_category="Hospitals",
        tender_conflicts=[
            TenderConflict(
                conflict_id="conf_budget_1",
                topic="estimated_budget",
                classification="different_cost_basis",
                description="NIT shows 851.74 Cr whereas ITB shows 1277.61 Cr.",
                values=["8517429356.00", "12776144034.00"],
            )
        ],
        formulas=[
            FormulaSpec(
                formula_id="fmt_bid_cap",
                name="Available Bid Capacity",
                expression="A * N * 2 - B",
                comparison_operator="minimum",
                variables={"A": "Max annual turnover", "N": "Years", "B": "Existing commitments"},
                unit="INR",
            )
        ],
        review_status="draft",
    )
    progress = AnalysisProgress(
        analysis_id=run_id,
        project_id=pid,
        status="evaluating",
        total_contractors=1,
        completed_contractors=0,
        failed_contractors=0,
        current_stage="evaluating",
        current_contractor_id=cid,
        current_contractor_name="Beta Infra",
        updated_at=now,
    )
    contractor_eval = ContractorEvaluation(
        contractor_id=cid,
        contractor_profile=ContractorProfile(contractor_id=cid, contractor_name="Beta Infra"),
        financial_summary=ContractorFinancialSummary(contractor_id=cid),
        evaluation_status="completed",
    )

    with session_factory() as db:
        db.add(
            V2TenderAnalysis(
                id=ta_id,
                project_id=pid,
                status="awaiting_review",
                summary_payload={
                    "criteria_version": 1,
                    "tender_summary": tender_summary.model_dump(mode="json"),
                    "updated_at": now.isoformat(),
                },
                created_at=now,
            )
        )
        db.add(
            V2EvaluationRun(
                id=run_id,
                project_id=pid,
                status="evaluating",
                progress_payload={
                    "tender_analysis_id": ta_id,
                    "criteria_version": 1,
                    "tender_summary": tender_summary.model_dump(mode="json"),
                    "progress": progress.model_dump(mode="json"),
                    "financial_comparison": [],
                    "comparison_rows": [],
                    "risk_summary": {},
                    "warnings": [],
                    "model_metadata": {"model": "qwen3:4b"},
                },
                created_at=now,
            )
        )
        db.add(
            V2ContractorEvaluation(
                id="ce_test_01",
                run_id=run_id,
                contractor_id=cid,
                evaluation_payload=contractor_eval.model_dump(mode="json"),
                created_at=now,
            )
        )
        db.commit()

    # 1. History and latest tender-analysis must return 200 (never 409) while run is evaluating
    hist = client.get(f"/api/v2/projects/{pid}/history")
    assert hist.status_code == 200
    assert hist.json()["evaluation_runs"][0]["analysis_id"] == run_id
    ta_live = client.get(f"/api/v2/projects/{pid}/tender-analysis")
    assert ta_live.status_code == 200
    assert ta_live.json()["tender_analysis_id"] == ta_id

    # 2. AnalysisResult includes stage_state
    res = client.get(f"/api/v2/analyses/{run_id}")
    assert res.status_code == 200
    assert res.json()["stage_state"]["financial_stage_unlocked"] is False

    # 3. Conflict resolution persists + logs review event
    bad_conf = client.patch(
        f"/api/v2/tender-analyses/{ta_id}/conflicts/conf_budget_1",
        json={"resolution_status": "resolved", "selected_value": "999999"},
    )
    assert bad_conf.status_code == 400

    ok_conf = client.patch(
        f"/api/v2/tender-analyses/{ta_id}/conflicts/conf_budget_1",
        json={
            "resolution_status": "resolved",
            "selected_value": "8517429356.00",
            "reviewer_notes": "Confirmed NIT baseline cost.",
        },
    )
    assert ok_conf.status_code == 200
    ta_body = ok_conf.json()
    assert ta_body["tender_summary"]["tender_conflicts"][0]["resolution_status"] == "resolved"
    assert ta_body["tender_summary"]["estimated_budget"] == "8517429356.00"

    # 4. Safe AST formula evaluation persists Decimal result + review event
    f_eval = client.post(
        f"/api/v2/analyses/{run_id}/contractors/{cid}/formulas/fmt_bid_cap/evaluate",
        json={
            "inputs": {"A": "500000000", "N": "3", "B": "250000000"},
            "threshold": "2000000000",
            "reviewer_notes": "Verified against audited balance sheet.",
        },
    )
    assert f_eval.status_code == 200
    f_body = f_eval.json()
    assert f_body["computed_value"] == "2750000000"
    assert f_body["status"] == "Supported"

    hist_after = client.get(f"/api/v2/projects/{pid}/history").json()
    event_types = {e["event_type"] for e in hist_after["review_events"]}
    assert "conflict_reviewed" in event_types
    assert "formula_evaluated" in event_types
