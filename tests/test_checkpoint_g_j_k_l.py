"""Tests for Checkpoints G, J, K, and L: retrieval-eval, caching, 25-contractor orchestration."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import fitz
from fastapi.testclient import TestClient

from backend.database import create_db_engine, create_session_factory, get_db, init_db
from backend.dependencies import get_llm_client, get_vector_store
from backend.main import create_app
from backend.models import V2EvaluationRun
from backend.services.analysis_service import recover_interrupted_runs
from core.config import Settings
from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference
from core.contracts_v2_eval import (
    AnalysisProgress,
    EvaluationCriterion,
    TenderSummary,
)
from core.evaluation.engine import evaluate_contractor
from core.evaluation.evidence_confidence import summarize_evidence_quality
from core.extraction.contractor_extractor import extract_contractor_profile
from core.llm.base import FakeLLMClient
from core.matching.embeddings import FakeEmbedder
from core.matching.vector_store import ContractorVectorStore


def _pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def test_deterministic_criteria_resolve_without_llm_calls(tmp_path: Path) -> None:
    """Verify numeric, timeline, and doc-presence criteria resolve with zero LLM calls."""
    tender = TenderSummary(
        project_title="Deterministic Test",
        project_category="Roads and highways",
        completion_duration=12,
        completion_duration_unit="months",
        review_status="approved",
        criteria=[
            EvaluationCriterion(
                criterion_id="c_num",
                category="financial",
                title="Minimum Annual Turnover",
                description="Min annual turnover 5 crore",
                mandatory=True,
                criterion_type="numeric",
                expected_value="50000000",
                comparison_operator="minimum",
                review_status="approved",
            ),
            EvaluationCriterion(
                criterion_id="c_time",
                category="timeline",
                title="Completion Duration",
                description="12 months completion",
                mandatory=True,
                criterion_type="duration",
                expected_value="12",
                expected_unit="months",
                comparison_operator="maximum",
                review_status="approved",
            ),
            EvaluationCriterion(
                criterion_id="c_doc",
                category="documentation",
                title="GST Registration",
                description="Copy of GST Registration certificate",
                mandatory=True,
                criterion_type="document_presence",
                expected_value="GST Registration",
                comparison_operator="required",
                review_status="approved",
            ),
        ],
    )
    doc = ParsedDocument(
        document_id="doc_det",
        content_hash="h_det",
        parser_version="1.0",
        processing_status="completed",
        text_segments=[
            ParsedSegment(
                segment_id="s1",
                text="Annual turnover Rs. 6 crore. Proposed duration 12 months. GST Registration.",
                kind="paragraph",
                source=SourceReference(document_id="doc_det", filename="bid.pdf", page_no=1),
            )
        ],
    )

    profile = extract_contractor_profile(
        contractor_id="ctr_det",
        contractor_name="Det Infra",
        parsed_docs=[doc],
        llm_client=FakeLLMClient(
            responses=[
                {
                    "quoted_amount": None,
                    "annual_turnover": "60000000",
                    "proposed_duration": 12,
                    "proposed_duration_unit": "months",
                    "supplied_documents": ["GST Registration"],
                    "source_references": [],
                }
            ]
        ),
        model="qwen3:4b",
    )

    # Zero responses configured -> proves deterministic criteria never invoke LLM.
    eval_llm = FakeLLMClient(responses=[])
    embedder = FakeEmbedder(dim=16, cache_dir=tmp_path / "emb")
    store = ContractorVectorStore(storage_root=tmp_path / "storage", embedder=embedder)

    evaluation = evaluate_contractor(
        contractor_profile=profile,
        contractor_docs=[doc],
        tender_summary=tender,
        llm_client=eval_llm,
        model="qwen3:4b",
        project_id="proj_det",
        vector_store=store,
    )
    assert len(eval_llm.calls) == 0
    assert all(f.status == "Meets Requirement" for f in evaluation.criterion_findings)
    assert all("UNCALIBRATED_CONFIDENCE" in f.rule_flags for f in evaluation.criterion_findings)
    assert summarize_evidence_quality(evaluation.criterion_findings[0]) in {
        "strong",
        "moderate",
    }


def test_25_contractor_controlled_orchestration_incremental_cache_and_recovery(
    tmp_path: Path,
) -> None:
    """Verify 25-contractor sequential run, duplicate guard, cache reuse, and recovery."""
    db_path = tmp_path / "orch25.db"
    settings = Settings(
        database_url=f"sqlite:///{db_path}",
        storage_root=tmp_path / "storage",
        cache_dir=tmp_path / "storage" / "cache",
        llm_provider="ollama",
        llm_model="qwen3:4b",
    )
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    session_factory = create_session_factory(engine)

    def _override_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    def responder(_sys: str, _user: str, schema: type) -> dict:
        if schema.__name__ == "_TenderChunkExtraction":
            return {
                "project_title": "25-Contractor Bridge Package",
                "estimated_budget": "10000000",
                "completion_duration": 12,
                "completion_duration_unit": "months",
                "criteria": [
                    {
                        "criterion_id": "c_time",
                        "category": "timeline",
                        "title": "Completion Duration",
                        "description": "12 months",
                        "mandatory": True,
                        "criterion_type": "duration",
                        "expected_value": "12",
                        "expected_unit": "months",
                        "comparison_operator": "maximum",
                    }
                ],
                "source_references": [],
            }
        return {
            "quoted_amount": "9500000",
            "tax_inclusion": "included",
            "proposed_duration": 12,
            "proposed_duration_unit": "months",
            "source_references": [],
        }

    fake_llm = FakeLLMClient(responder=responder)
    embedder = FakeEmbedder(dim=16, cache_dir=tmp_path / "emb")
    store = ContractorVectorStore(storage_root=tmp_path / "storage", embedder=embedder)

    app = create_app(settings_override=settings, init_database_on_startup=False)
    app.state.session_factory = session_factory
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_llm_client] = lambda: fake_llm
    app.dependency_overrides[get_vector_store] = lambda: store

    try:
        with TestClient(app) as client:
            proj_id = client.post(
                "/api/v2/projects",
                json={
                    "name": "25-Contractor Bridge Package",
                    "category": "Bridges",
                    "procurement_type": "government",
                },
            ).json()["project_id"]

            client.post(
                f"/api/v2/projects/{proj_id}/documents",
                data={"document_type": "tender"},
                files={
                    "file": (
                        "tender.pdf",
                        _pdf_bytes("Estimated Budget: Rs. 1,00,00,000. Completion: 12 months."),
                        "application/pdf",
                    )
                },
            )

            for i in range(1, 26):
                cid = client.post(
                    f"/api/v2/projects/{proj_id}/contractors",
                    json={"name": f"Contractor {i:02d}"},
                ).json()["contractor_id"]
                client.post(
                    f"/api/v2/projects/{proj_id}/documents",
                    data={"document_type": "bid", "contractor_id": cid},
                    files={
                        "file": (
                            f"bid_{i:02d}.pdf",
                            _pdf_bytes(
                                f"Contractor {i:02d} Quoted Total: Rs. 95,00,000. "
                                "Completion: 12 months."
                            ),
                            "application/pdf",
                        )
                    },
                )

            ta_id = client.post(f"/api/v2/projects/{proj_id}/tender-analysis").json()[
                "tender_analysis_id"
            ]
            client.post(f"/api/v2/tender-analyses/{ta_id}/approve")

            eval_r = client.post(f"/api/v2/projects/{proj_id}/evaluate")
            assert eval_r.status_code == 202
            run_id = eval_r.json()["analysis_id"]

            prog = client.get(f"/api/v2/analyses/{run_id}/progress").json()
            assert prog["status"] == "completed"
            assert prog["total_contractors"] == 25
            assert prog["completed_contractors"] == 25
            assert prog["failed_contractors"] == 0

            calls_after_run1 = len(fake_llm.calls)

            # Second run with unchanged contractor docs reuses cached ContractorProfile extractions!
            eval_r2 = client.post(f"/api/v2/projects/{proj_id}/evaluate")
            assert eval_r2.status_code == 202
            assert len(fake_llm.calls) == calls_after_run1

            # Duplicate-run prevention when a run is in 'evaluating' state
            with session_factory() as db:
                stale_id = "run_stale_in_flight"
                now = datetime.now(UTC)
                stale_prog = AnalysisProgress(
                    analysis_id=stale_id,
                    project_id=proj_id,
                    status="evaluating",
                    total_contractors=25,
                    completed_contractors=5,
                    failed_contractors=0,
                    current_stage="evaluating",
                    updated_at=now,
                )
                db.add(
                    V2EvaluationRun(
                        id=stale_id,
                        project_id=proj_id,
                        status="evaluating",
                        progress_payload={
                            "tender_analysis_id": ta_id,
                            "tender_summary": TenderSummary(
                                project_title="25-Contractor Bridge Package",
                                project_category="Bridges",
                                review_status="approved",
                            ).model_dump(mode="json"),
                            "progress": stale_prog.model_dump(mode="json"),
                        },
                        created_at=now,
                    )
                )
                db.commit()

            dup_r = client.post(f"/api/v2/projects/{proj_id}/evaluate")
            assert dup_r.status_code == 409
            assert dup_r.json()["error"]["code"] == "EVALUATION_ALREADY_RUNNING"

            # Interrupted-job recovery marks stale run as partial_success
            recover_interrupted_runs(session_factory)
            recovered_prog = client.get(f"/api/v2/analyses/{stale_id}/progress").json()
            assert recovered_prog["status"] == "partial_success"
    finally:
        engine.dispose()
