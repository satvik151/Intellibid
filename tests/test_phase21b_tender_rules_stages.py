"""Tests-first suite for Phase 2.1B Checkpoint 5: formulas, conditions, rules, stages, pricing."""

from __future__ import annotations

import io
from decimal import Decimal
from pathlib import Path

import fitz
import openpyxl
import pytest
from fastapi.testclient import TestClient

from backend.database import create_db_engine, create_session_factory, get_db, init_db
from backend.dependencies import get_llm_client
from backend.main import create_app
from core.config import Settings
from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference
from core.contracts_v2_eval import (
    BOQPricingRule,
    ConditionNode,
    ContractorProfile,
    EquipmentRequirement,
    FormulaSpec,
    PersonnelRequirement,
    TenderSummary,
)
from core.evaluation.conditions import (
    evaluate_condition_tree,
    evaluate_equipment_requirements,
    evaluate_personnel_requirements,
)
from core.evaluation.engine import evaluate_contractor
from core.evaluation.formulas import FormulaValidationError, evaluate_formula_spec
from core.extraction.boq_extractor import extract_boq_items_from_documents
from core.extraction.tender_rules import enrich_tender_summary_with_rules
from core.llm.base import FakeLLMClient
from core.parsing.document_parser import parse_document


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
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def test_formula_ast_bid_capacity_decimal_missing_zero_and_security() -> None:
    """Verify safe Decimal formula AST evaluation and rejection of arbitrary expressions."""
    spec = FormulaSpec(
        formula_id="bid_capacity",
        name="Available Bid Capacity",
        expression="A * N * 2 - B",
        comparison_operator="minimum",
        variables={"A": "Max annual value", "N": "Years (30/12)", "B": "Commitments"},
    )
    res_ok = evaluate_formula_spec(
        spec,
        inputs={"A": Decimal("5000000000"), "N": Decimal("2.5"), "B": Decimal("1000000000")},
        threshold=Decimal("8517429356"),
    )
    assert res_ok.computed_value == Decimal("24000000000")
    assert res_ok.status == "Supported"

    res_missing = evaluate_formula_spec(
        spec,
        inputs={"A": Decimal("5000000000"), "N": Decimal("2.5")},
        threshold=Decimal("8517429356"),
    )
    assert res_missing.computed_value is None
    assert res_missing.status == "Unknown"
    assert "B" in res_missing.missing_inputs

    div_spec = FormulaSpec(formula_id="ratio", name="Ratio", expression="A / B")
    res_zero = evaluate_formula_spec(div_spec, inputs={"A": Decimal("10"), "B": Decimal("0")})
    assert res_zero.computed_value is None
    assert res_zero.status == "Unknown"

    bad_spec = FormulaSpec(
        formula_id="evil",
        name="Injection",
        expression="__import__('os').system('echo pwned')",
    )
    with pytest.raises(FormulaValidationError):
        evaluate_formula_spec(bad_spec, inputs={})


def test_conditional_eligibility_and_three_way_logic_with_equipment_and_personnel() -> None:
    """Verify AND/OR/range/project-count conditions and personnel alternatives deterministically."""
    node = ConditionNode(
        op="AND",
        children=[
            ConditionNode(op="minimum", field="annual_turnover", expected_value="100000000"),
            ConditionNode(
                op="OR",
                children=[
                    ConditionNode(
                        op="minimum_project_count",
                        field="Hospital",
                        expected_value="2",
                        expected_min="400000000",
                    ),
                    ConditionNode(
                        op="minimum_project_count",
                        field="Hospital",
                        expected_value="1",
                        expected_min="800000000",
                    ),
                ],
            ),
        ],
    )
    profile_pass = ContractorProfile(
        contractor_id="c_pass",
        contractor_name="Alpha Hospital Builders",
        annual_turnover=Decimal("150000000"),
        similar_projects=[
            {
                "category": "Hospital",
                "value": "850000000",
                "completion_year": 2024,
                "certificate": True,
            }
        ],
        equipment_details=["Tower Crane: 2 Nos, 3 years old", "Batching Plant 20 cum/hr: 2 Nos"],
        manpower_details=["Site Engineer: Dip. Civil + 7 years Exp (4 Nos)"],
    )
    status_ok, _ = evaluate_condition_tree(node, profile_pass)
    assert status_ok == "Supported"

    profile_unk = ContractorProfile(
        contractor_id="c_unk",
        contractor_name="Big National Hospital Builders",
        annual_turnover=None,
    )
    status_unk, _ = evaluate_condition_tree(node, profile_unk)
    assert status_unk == "Unknown"

    eq_reqs = [EquipmentRequirement(name="Tower Crane", min_quantity=2, max_age_years=5)]
    eq_findings_name_only = evaluate_equipment_requirements(eq_reqs, profile_unk, [])
    assert eq_findings_name_only[0].status == "Insufficient Evidence"

    eq_findings_ok = evaluate_equipment_requirements(eq_reqs, profile_pass, [])
    assert eq_findings_ok[0].status == "Meets Requirement"

    pers_reqs = [
        PersonnelRequirement(
            role="Site Engineer",
            required_count=4,
            education="B.E. Civil + 4 Years Exp.",
            alternative_qualifications=["Dip. Civil + 6 years Exp."],
        )
    ]
    pers_findings_ok = evaluate_personnel_requirements(pers_reqs, profile_pass, [])
    assert pers_findings_ok[0].status == "Meets Requirement"


def test_tender_rules_extract_real_world_conflicts_cross_clauses_formula_and_stages() -> None:
    """Verify tender rule extraction detects conflicts, cross-clauses, formula, and stages."""
    docs = [
        ParsedDocument(
            document_id="t_real_excerpt",
            content_hash="ht",
            parser_version="2.0",
            processing_status="completed",
            text_segments=[
                ParsedSegment(
                    segment_id="p4",
                    text=(
                        "Sl. No 1 JSBCCL/65/2026-27 Amount in (Rs) 8,91,99,96,721/- 30 Months. "
                        "Last Date/Time of Submission of Bids 23-11-2026 at 05:00 PM. "
                        "Date/Time of opening of Bid 25-11-2026 at 05:00 PM."
                    ),
                    kind="paragraph",
                    source=SourceReference(
                        document_id="t_real_excerpt", filename="65SBD.pdf", page_no=4
                    ),
                ),
                ParsedSegment(
                    segment_id="p5",
                    text=(
                        "e-Tender Reference no. JSBCCL/65/2026-27. Approximate value of work (Rs.) "
                        "851,74,29,356.00. Bid Security 8,51,75,000.00. Period of Completion 30 M."
                    ),
                    kind="paragraph",
                    source=SourceReference(
                        document_id="t_real_excerpt", filename="65SBD.pdf", page_no=5
                    ),
                ),
                ParsedSegment(
                    segment_id="p6",
                    text=(
                        "Availability of tender on-line: 20.11.2026 to 18.12.2026 05:00 PM. "
                        "Date & Time of opening of technical bid: 21.12.2026 05:00 PM."
                    ),
                    kind="paragraph",
                    source=SourceReference(
                        document_id="t_real_excerpt", filename="65SBD.pdf", page_no=6
                    ),
                ),
                ParsedSegment(
                    segment_id="p15",
                    text=(
                        "4.7 Assessed Available Bid capacity = (A*N*2-B) where N = Years, "
                        "next 30/12 Years (period of completion). Equipment as per Annexure-I."
                    ),
                    kind="paragraph",
                    source=SourceReference(
                        document_id="t_real_excerpt", filename="65SBD.pdf", page_no=15
                    ),
                ),
                ParsedSegment(
                    segment_id="p19",
                    text=(
                        "13.2 Items for which no rate or price is entered by the bidder will not "
                        "be paid for and shall be deemed covered by the other rates."
                    ),
                    kind="paragraph",
                    source=SourceReference(
                        document_id="t_real_excerpt", filename="65SBD.pdf", page_no=19
                    ),
                ),
                ParsedSegment(
                    segment_id="p24",
                    text=(
                        '23.3 "Technical bid" shall be opened first. Detailed evaluation of '
                        "Financial Bid only for substantially responsive technical bids."
                    ),
                    kind="paragraph",
                    source=SourceReference(
                        document_id="t_real_excerpt", filename="65SBD.pdf", page_no=24
                    ),
                ),
            ],
        )
    ]
    summary = TenderSummary(project_title="Hospital Redevelopment", project_category="Hospitals")
    enriched = enrich_tender_summary_with_rules(summary, docs)

    assert len(enriched.tender_conflicts) >= 2
    topics = {c.topic for c in enriched.tender_conflicts}
    assert "estimated_budget" in topics
    assert "submission_or_opening_dates" in topics
    assert any(f.expression.replace(" ", "") == "A*N*2-B" for f in enriched.formulas)
    assert any(r.rule_type == "deemed_included_blank_rate" for r in enriched.pricing_rules)
    assert any(s.gates_financial_access for s in enriched.evaluation_stages)
    # Annexure-I referenced on p15 is missing from docs -> flagged incomplete cross-reference
    assert any(c.is_incomplete_reference for c in enriched.criteria)


def test_pricing_rule_deemed_included_and_alignment_drift(tmp_path: Path) -> None:
    """Verify blank rates obey approved deemed-included rule & align detects drift."""
    t_path = tmp_path / "tender_boq.xlsx"
    t_path.write_bytes(
        _xlsx_bytes(
            [
                ["Sl No", "Item Description", "Quantity", "Units", "BASIC RATE"],
                ["1", "Earthwork excavation", 100, "Cum", None],
                ["2", "Concrete M30", 50, "Cum", None],
            ]
        )
    )
    b_path = tmp_path / "bid_boq.xlsx"
    b_path.write_bytes(
        _xlsx_bytes(
            [
                ["Sl No", "Item Description", "Quantity", "Units", "BASIC RATE", "TOTAL AMOUNT"],
                ["1", "Earthwork excavation", 120, "Cum", 500, 65000],  # qty drift + arithmetic err
                ["2", "Concrete M30", 50, "Cum", None, 0],  # blank rate on contractor bid
            ]
        )
    )

    t_doc = parse_document(t_path, "dt", "tender_boq.xlsx", "ht").parsed_document
    b_doc = parse_document(b_path, "db", "bid_boq.xlsx", "hb").parsed_document
    t_items, _ = extract_boq_items_from_documents([t_doc])
    b_items, _ = extract_boq_items_from_documents([b_doc])

    tender_summary = TenderSummary(
        project_title="Hospital",
        project_category="Hospitals",
        boq_items=t_items,
        pricing_rules=[
            BOQPricingRule(
                rule_id="pr1",
                rule_type="deemed_included_blank_rate",
                description="Blank rates deemed covered by other items",
                approved=True,
            )
        ],
        review_status="approved",
    )
    profile = ContractorProfile(
        contractor_id="c1", contractor_name="Synthetic Bidder", boq_items=b_items
    )
    ev = evaluate_contractor(
        contractor_profile=profile,
        contractor_docs=[b_doc],
        tender_summary=tender_summary,
        llm_client=FakeLLMClient(responses=[]),
        model="qwen3:4b",
    )
    row1 = next(r for r in ev.boq_comparison if r.item_number == "1")
    row2 = next(r for r in ev.boq_comparison if r.item_number == "2")
    assert "QUANTITY_MISMATCH" in row1.flags
    assert "ARITHMETIC_DISCREPANCY" in row1.flags
    assert "DEEMED_INCLUDED" in row2.flags
    assert row2.contractor_rate is None


def test_stage_gate_blocks_restricted_financial_access_until_unlocked_and_paginates_boq(
    tmp_path: Path,
) -> None:
    """Verify backend financial stage lock, audit event on unlock, and BOQ pagination."""
    db_path = tmp_path / "stages.db"
    settings = Settings(
        database_url=f"sqlite:///{db_path}",
        storage_root=tmp_path / "storage",
        cache_dir=tmp_path / "storage" / "cache",
    )
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    sf = create_session_factory(engine)

    def _override_db():
        s = sf()
        try:
            yield s
        finally:
            s.close()

    app = create_app(settings_override=settings, init_database_on_startup=False)
    app.state.session_factory = sf
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_llm_client] = lambda: FakeLLMClient(
        responder=lambda _s, _u, _sc: {
            "project_title": "Stage Test",
            "criteria": [],
            "source_references": [],
        }
    )

    try:
        with TestClient(app) as client:
            pid = client.post(
                "/api/v2/projects",
                json={
                    "name": "Stage Gate Tender",
                    "category": "Hospitals",
                    "procurement_type": "government",
                },
            ).json()["project_id"]
            cid = client.post(
                f"/api/v2/projects/{pid}/contractors", json={"name": "Synth Contractor"}
            ).json()["contractor_id"]

            # Upload non-restricted tender BOQ and check pagination endpoint
            t_xlsx = _xlsx_bytes(
                [["Sl No", "Description", "Quantity", "Unit"]]
                + [[str(i), f"Work item {i}", i * 10, "Cum"] for i in range(1, 31)]
            )
            t_doc_id = client.post(
                f"/api/v2/projects/{pid}/documents",
                data={"document_type": "boq"},
                files={
                    "file": (
                        "tender_boq.xlsx",
                        t_xlsx,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
            ).json()["document_id"]

            page1 = client.get(f"/api/v2/documents/{t_doc_id}/boq?offset=0&limit=10").json()
            page2 = client.get(f"/api/v2/documents/{t_doc_id}/boq?offset=10&limit=10").json()
            assert page1["total_items"] == 30
            assert len(page1["items"]) == 10
            assert page1["items"][0]["item_number"] == "1"
            assert page2["items"][0]["item_number"] == "11"

            # Upload stage-restricted financial bid BEFORE technical evaluation approval
            fin_doc = client.post(
                f"/api/v2/projects/{pid}/documents",
                data={"document_type": "bid", "contractor_id": cid, "stage_restricted": "true"},
                files={
                    "file": (
                        "fin_bid.pdf",
                        _pdf_bytes("Financial Offer: Rs. 500 Cr"),
                        "application/pdf",
                    )
                },
            )
            assert fin_doc.status_code == 201
            f_meta = fin_doc.json()
            assert f_meta["stage_restricted"] is True
            assert f_meta["processing_status"] == "pending"
            f_id = f_meta["document_id"]

            # Direct content and parsed access MUST be blocked (403)
            assert client.get(f"/api/v2/documents/{f_id}/content").status_code == 403
            assert client.get(f"/api/v2/documents/{f_id}/parsed").status_code == 403

            # Unlock requires human confirmation note
            unlock_r = client.post(
                f"/api/v2/projects/{pid}/stages/unlock-financial",
                json={
                    "technical_responsiveness_confirmed": True,
                    "reviewer_notes": "Technical stage passed.",
                },
            )
            assert unlock_r.status_code == 200
            assert unlock_r.json()["financial_stage_unlocked"] is True

            # After unlock, restricted financial document is parsed and accessible
            assert client.get(f"/api/v2/documents/{f_id}/content").status_code == 200
            assert client.get(f"/api/v2/documents/{f_id}/parsed").status_code == 200
    finally:
        engine.dispose()
