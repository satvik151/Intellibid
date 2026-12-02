"""End-to-end API & orchestration tests for IntelliBid 2.0 Phase 2."""

from __future__ import annotations

import io
from pathlib import Path

import fitz
import openpyxl
from fastapi.testclient import TestClient

from backend.database import create_db_engine, create_session_factory, get_db, init_db
from backend.dependencies import get_llm_client
from backend.main import create_app
from core.config import Settings
from core.llm.base import FakeLLMClient, LLMUnavailableError


def _pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def _xlsx_bytes(rows: list[list]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "BOQ"
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def _make_smart_fake_llm(*, fail_contractor_name: str | None = None) -> FakeLLMClient:
    """Create a schema-aware deterministic FakeLLMClient for multi-contractor E2E tests."""

    def responder(_system: str, user: str, schema: type) -> dict:
        name = schema.__name__
        if name == "_TenderChunkExtraction":
            return {
                "project_title": "NH-44 Flyover Package",
                "tender_reference": "NHAI/2026/FLY-04",
                "issuing_authority": "NHAI",
                "project_description": "Construction of 4-lane flyover",
                "project_location": "Pune",
                "estimated_budget": "10000000",
                "currency": "INR",
                "bid_submission_deadline": "2026-12-30",
                "completion_duration": 18,
                "completion_duration_unit": "months",
                "eligibility_summary": "Min turnover 5 crore",
                "technical_summary": "Concrete grade M30 required",
                "commercial_summary": "12 months defect liability",
                "contractual_summary": "Standard EPC terms",
                "evaluation_method": "Lowest responsive evaluated bid",
                "criteria": [
                    {
                        "criterion_id": "crit_tech_m30",
                        "category": "technical",
                        "title": "Concrete Grade",
                        "description": "Minimum M30 RCC concrete grade",
                        "mandatory": True,
                        "criterion_type": "text",
                        "expected_value": "M30",
                        "comparison_operator": "equal",
                        "source_references": [],
                    },
                    {
                        "criterion_id": "crit_doc_iso",
                        "category": "documentation",
                        "title": "ISO 9001 Certificate",
                        "description": "Valid ISO 9001 quality certificate",
                        "mandatory": True,
                        "criterion_type": "document_presence",
                        "expected_value": "ISO 9001 Certificate",
                        "comparison_operator": "required",
                        "source_references": [],
                    },
                    {
                        "criterion_id": "crit_timeline",
                        "category": "timeline",
                        "title": "Completion Duration",
                        "description": "Project completion within 18 months",
                        "mandatory": True,
                        "criterion_type": "duration",
                        "expected_value": "18",
                        "expected_unit": "months",
                        "comparison_operator": "maximum",
                        "source_references": [],
                    },
                ],
                "source_references": [],
            }

        if name == "_ContractorChunkExtraction":
            if fail_contractor_name and fail_contractor_name in user:
                raise LLMUnavailableError("Simulated transient outage for contractor")
            if "Beta Deviant" in user:
                return {
                    "quoted_amount": "11500000",
                    "currency": "INR",
                    "tax_inclusion": "unclear",
                    "proposed_duration": 24,
                    "proposed_duration_unit": "months",
                    "supplied_documents": ["Bid Form"],
                    "proposed_materials": ["Concrete grade M25"],
                    "source_references": [],
                }
            return {
                "quoted_amount": "9800000",
                "currency": "INR",
                "tax_inclusion": "included",
                "proposed_duration": 18,
                "proposed_duration_unit": "months",
                "supplied_documents": ["Bid Form", "ISO 9001 Certificate"],
                "proposed_materials": ["Concrete grade M30"],
                "source_references": [],
            }

        if name == "_TechnicalJudgeOutput":
            if "M25" in user:
                return {
                    "status": "Deviation",
                    "observed_value": "M25",
                    "reason": "Proposed M25 concrete instead of M30.",
                    "evidence": [],
                    "requires_human_review": True,
                    "clarification_question": "Confirm upgrade to M30 concrete.",
                }
            return {
                "status": "Meets Requirement",
                "observed_value": "M30",
                "reason": "Proposed concrete grade M30 matches tender specification.",
                "evidence": [],
                "requires_human_review": False,
            }

        return {
            "scope_status": "Included",
            "reason": "Covered in submission.",
            "evidence": [],
            "requires_human_review": False,
        }

    return FakeLLMClient(responder=responder)


def _setup_client(tmp_path: Path, fake_llm: FakeLLMClient):
    db_path = tmp_path / "phase2_orch.db"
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

    app = create_app(settings_override=settings, init_database_on_startup=False)
    app.state.session_factory = session_factory
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_llm_client] = lambda: fake_llm
    return app, engine


def test_phase2_e2e_workflow_criteria_review_and_finding_override(tmp_path: Path) -> None:
    """Verify full E2E pipeline: tender extract, review/approve, 3-contractor eval, and review."""
    fake_llm = _make_smart_fake_llm()
    app, engine = _setup_client(tmp_path, fake_llm)

    try:
        with TestClient(app) as client:
            proj_r = client.post(
                "/api/v2/projects",
                json={
                    "name": "NH-44 Flyover Package",
                    "category": "Bridges",
                    "procurement_type": "government",
                },
            )
            assert proj_r.status_code == 201
            proj_id = proj_r.json()["project_id"]

            # Upload Tender PDF + Tender BOQ XLSX
            assert (
                client.post(
                    f"/api/v2/projects/{proj_id}/documents",
                    data={"document_type": "tender"},
                    files={
                        "file": (
                            "tender.pdf",
                            _pdf_bytes(
                                "Tender Ref NHAI/2026/FLY-04. Estimated Budget: Rs. 1,00,00,000. "
                                "Concrete M30. 18 months."
                            ),
                            "application/pdf",
                        )
                    },
                ).status_code
                == 201
            )
            assert (
                client.post(
                    f"/api/v2/projects/{proj_id}/documents",
                    data={"document_type": "boq"},
                    files={
                        "file": (
                            "tender_boq.xlsx",
                            _xlsx_bytes(
                                [
                                    [
                                        "Item No",
                                        "Description",
                                        "Quantity",
                                        "Unit",
                                        "Rate",
                                        "Amount",
                                    ],
                                    ["1.01", "Piling M30", 100, "cum", 6000, 600000],
                                ]
                            ),
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        )
                    },
                ).status_code
                == 201
            )

            # Add 3 contractors (Alpha compliant, Beta deviant, Gamma standard)
            c1 = client.post(
                f"/api/v2/projects/{proj_id}/contractors", json={"name": "Alpha Infra"}
            ).json()["contractor_id"]
            c2 = client.post(
                f"/api/v2/projects/{proj_id}/contractors", json={"name": "Beta Deviant"}
            ).json()["contractor_id"]
            c3 = client.post(
                f"/api/v2/projects/{proj_id}/contractors", json={"name": "Gamma Civil"}
            ).json()["contractor_id"]

            client.post(
                f"/api/v2/projects/{proj_id}/documents",
                data={"document_type": "bid", "contractor_id": c1},
                files={
                    "file": (
                        "alpha.pdf",
                        _pdf_bytes(
                            "Quoted Total: Rs. 98,00,000. Concrete grade M30. "
                            "ISO 9001 Certificate attached. 18 months."
                        ),
                        "application/pdf",
                    )
                },
            )
            client.post(
                f"/api/v2/projects/{proj_id}/documents",
                data={"document_type": "bid", "contractor_id": c3},
                files={
                    "file": (
                        "gamma.pdf",
                        _pdf_bytes(
                            "Quoted Total: Rs. 98,00,000. Concrete grade M30. "
                            "ISO 9001 Certificate attached. 18 months."
                        ),
                        "application/pdf",
                    )
                },
            )
            client.post(
                f"/api/v2/projects/{proj_id}/documents",
                data={"document_type": "bid", "contractor_id": c2},
                files={
                    "file": (
                        "beta.pdf",
                        _pdf_bytes(
                            "Quoted Total: Rs. 1,15,00,000. Concrete grade M25 proposed. "
                            "Completion in 24 months."
                        ),
                        "application/pdf",
                    )
                },
            )
            client.post(
                f"/api/v2/projects/{proj_id}/documents",
                data={"document_type": "boq", "contractor_id": c2},
                files={
                    "file": (
                        "beta_boq.xlsx",
                        _xlsx_bytes(
                            [
                                ["Item No", "Description", "Quantity", "Unit", "Rate", "Amount"],
                                ["1.01", "Piling M25", 100, "cum", 7000, 750000],
                            ]
                        ),
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
            )

            # Step 1: Tender extraction
            ta_r = client.post(f"/api/v2/projects/{proj_id}/tender-analysis")
            assert ta_r.status_code == 201
            ta_id = ta_r.json()["tender_analysis_id"]

            # Reject evaluate before approval
            unapproved_eval = client.post(f"/api/v2/projects/{proj_id}/evaluate")
            assert unapproved_eval.status_code in (400, 409)
            assert unapproved_eval.json()["error"]["code"] == "CRITERIA_NOT_APPROVED"

            # Edit criterion, add manual criterion, then approve
            patch_r = client.patch(
                f"/api/v2/tender-analyses/{ta_id}/criteria/crit_tech_m30",
                json={"user_notes": "Verified by structural lead"},
            )
            assert patch_r.status_code == 200
            add_r = client.post(
                f"/api/v2/tender-analyses/{ta_id}/criteria",
                json={
                    "category": "commercial",
                    "title": "Warranty Period",
                    "description": "Minimum 12 months warranty",
                    "mandatory": False,
                    "criterion_type": "text",
                    "expected_value": "12 months",
                },
            )
            assert add_r.status_code == 201
            assert client.post(f"/api/v2/tender-analyses/{ta_id}/approve").status_code == 200

            # Step 2: Evaluate contractors
            eval_r = client.post(f"/api/v2/projects/{proj_id}/evaluate")
            assert eval_r.status_code == 202
            run_id = eval_r.json()["analysis_id"]

            progress = client.get(f"/api/v2/analyses/{run_id}/progress").json()
            assert progress["status"] == "completed"
            assert progress["completed_contractors"] == 3

            analysis = client.get(f"/api/v2/analyses/{run_id}").json()
            assert analysis["status"] == "completed"
            assert len(analysis["contractor_evaluations"]) == 3

            beta_eval = client.get(f"/api/v2/analyses/{run_id}/contractors/{c2}").json()
            assert beta_eval["financial_summary"]["arithmetic_discrepancy_count"] == 1
            beta_findings = {f["criterion_id"]: f for f in beta_eval["criterion_findings"]}
            assert beta_findings["crit_tech_m30"]["status"] == "Deviation"
            assert beta_findings["crit_doc_iso"]["status"] == "Insufficient Evidence"
            assert beta_findings["crit_timeline"]["status"] == "Deviation"

            risks = client.get(f"/api/v2/analyses/{run_id}/risks").json()
            assert len(risks) >= 3

            comp = client.get(f"/api/v2/analyses/{run_id}/comparison").json()
            assert len(comp["financial_comparison"]) == 3

            # Historical analysis snapshot remains intact even if criteria are edited later,
            # and saved results remain accessible when Ollama is unavailable.
            client.patch(
                f"/api/v2/tender-analyses/{ta_id}/criteria/crit_tech_m30",
                json={"expected_value": "M40"},
            )
            app.dependency_overrides[get_llm_client] = lambda: FakeLLMClient(available=False)
            unavailable_ta = client.post(f"/api/v2/projects/{proj_id}/tender-analysis")
            assert unavailable_ta.status_code == 503
            assert unavailable_ta.json()["error"]["code"] == "AI_SERVICE_UNAVAILABLE"

            saved_analysis = client.get(f"/api/v2/analyses/{run_id}")
            assert saved_analysis.status_code == 200
            saved_crit = next(
                c
                for c in saved_analysis.json()["tender_summary"]["criteria"]
                if c["criterion_id"] == "crit_tech_m30"
            )
            assert saved_crit["expected_value"] == "M30"

            # Human finding override
            target_fid = beta_findings["crit_tech_m30"]["finding_id"]
            rev_r = client.post(
                f"/api/v2/findings/{target_fid}/review",
                json={"status": "Requires Review", "reviewer_notes": "Pending lab mix report"},
            )
            assert rev_r.status_code == 200
            assert rev_r.json()["status"] == "Requires Review"

            hist = client.get(f"/api/v2/projects/{proj_id}/history").json()
            assert len(hist["tender_analyses"]) == 1
            assert len(hist["evaluation_runs"]) == 1
            assert len(hist["review_events"]) >= 3
    finally:
        engine.dispose()


def test_contractor_failure_isolation_and_retry(tmp_path: Path) -> None:
    """Verify one contractor failure preserves others and can be retried cleanly."""
    fake_llm = _make_smart_fake_llm(fail_contractor_name="Beta Deviant")
    app, engine = _setup_client(tmp_path, fake_llm)

    try:
        with TestClient(app) as client:
            proj_id = client.post(
                "/api/v2/projects",
                json={
                    "name": "Failure Isolation Test",
                    "category": "Roads and highways",
                    "procurement_type": "government",
                },
            ).json()["project_id"]

            client.post(
                f"/api/v2/projects/{proj_id}/documents",
                data={"document_type": "tender"},
                files={
                    "file": ("t.pdf", _pdf_bytes("Concrete grade M30 required."), "application/pdf")
                },
            )
            c1 = client.post(
                f"/api/v2/projects/{proj_id}/contractors", json={"name": "Alpha Infra"}
            ).json()["contractor_id"]
            c2 = client.post(
                f"/api/v2/projects/{proj_id}/contractors", json={"name": "Beta Deviant"}
            ).json()["contractor_id"]

            client.post(
                f"/api/v2/projects/{proj_id}/documents",
                data={"document_type": "bid", "contractor_id": c1},
                files={
                    "file": ("a.pdf", _pdf_bytes("Concrete grade M30 included."), "application/pdf")
                },
            )
            client.post(
                f"/api/v2/projects/{proj_id}/documents",
                data={"document_type": "bid", "contractor_id": c2},
                files={
                    "file": ("b.pdf", _pdf_bytes("Concrete grade M25 proposed."), "application/pdf")
                },
            )

            ta_id = client.post(f"/api/v2/projects/{proj_id}/tender-analysis").json()[
                "tender_analysis_id"
            ]
            client.post(f"/api/v2/tender-analyses/{ta_id}/approve")

            run_id = client.post(f"/api/v2/projects/{proj_id}/evaluate").json()["analysis_id"]
            progress = client.get(f"/api/v2/analyses/{run_id}/progress").json()
            assert progress["status"] == "partial_success"
            assert progress["completed_contractors"] == 1
            assert progress["failed_contractors"] == 1

            # Now recover the LLM client and retry Beta Deviant
            app.dependency_overrides[get_llm_client] = lambda: _make_smart_fake_llm()
            retry_r = client.post(f"/api/v2/analyses/{run_id}/retry/{c2}")
            assert retry_r.status_code == 200
            assert retry_r.json()["evaluation_status"] == "completed"

            progress_after = client.get(f"/api/v2/analyses/{run_id}/progress").json()
            assert progress_after["status"] == "completed"
            assert progress_after["completed_contractors"] == 2
            assert progress_after["failed_contractors"] == 0
    finally:
        engine.dispose()
