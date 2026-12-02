"""Tests-first suite for Amendment §1 deterministic spec evaluation and BOQ tech specs."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference
from core.contracts_v2_eval import EvaluationCriterion, TenderSummary
from core.evaluation.engine import evaluate_contractor
from core.evaluation.spec_evaluator import (
    evaluate_specification_criterion,
    extract_comparable_specs,
)
from core.extraction.boq_specs import summarize_boq_technical_specs
from core.extraction.contractor_extractor import extract_contractor_profile
from core.llm.base import FakeLLMClient
from core.parsing.document_parser import parse_document


def test_deterministic_spec_eval_catches_m25_vs_m30_and_strict_equality_vs_minimum() -> None:
    """Verify M25 vs M30 resolves deterministically as Deviation & respects exact vs minimum."""
    doc_m25 = ParsedDocument(
        document_id="doc_b1",
        content_hash="hb1",
        parser_version="1.0",
        processing_status="completed",
        text_segments=[
            ParsedSegment(
                segment_id="s1",
                text="Concrete grade M25 proposed instead of M30.",
                kind="paragraph",
                source=SourceReference(
                    document_id="doc_b1",
                    filename="bid.pdf",
                    page_no=1,
                    source_text="Concrete grade M25 proposed instead of M30.",
                ),
            )
        ],
    )
    crit_eq_m30 = EvaluationCriterion(
        criterion_id="b_tech",
        category="technical",
        title="Concrete Grade",
        description="Structural concrete grade M30 required",
        mandatory=True,
        criterion_type="text",
        expected_value="M30",
        comparison_operator="equal",
        review_status="approved",
    )

    # Zero LLM calls needed: deterministic spec evaluator resolves M25 vs M30 cleanly
    res = evaluate_specification_criterion(
        criterion=crit_eq_m30,
        contractor_id="ctr_1",
        contractor_docs=[doc_m25],
        candidate_segments=doc_m25.text_segments,
    )
    assert res is not None
    assert res.status == "Deviation"
    assert res.observed_value is not None and "M25" in res.observed_value
    assert "DETERMINISTIC_RULE_AGREEMENT" in res.rule_flags

    # Higher grade M35 must NOT auto-pass when tender specifies exact 'equal' M30
    doc_m35 = ParsedDocument(
        document_id="doc_b2",
        content_hash="hb2",
        parser_version="1.0",
        processing_status="completed",
        text_segments=[
            ParsedSegment(
                segment_id="s1",
                text="Proposed mix is concrete grade M35.",
                kind="paragraph",
                source=SourceReference(document_id="doc_b2", filename="bid2.pdf", page_no=1),
            )
        ],
    )
    res_eq_higher = evaluate_specification_criterion(
        criterion=crit_eq_m30,
        contractor_id="ctr_2",
        contractor_docs=[doc_m35],
        candidate_segments=doc_m35.text_segments,
    )
    assert res_eq_higher is not None
    assert res_eq_higher.status == "Deviation"

    # Under comparison_operator='minimum', M35 meets >= M30
    crit_min_m30 = crit_eq_m30.model_copy(update={"comparison_operator": "minimum"})
    res_min_higher = evaluate_specification_criterion(
        criterion=crit_min_m30,
        contractor_id="ctr_2",
        contractor_docs=[doc_m35],
        candidate_segments=doc_m35.text_segments,
    )
    assert res_min_higher is not None
    assert res_min_higher.status == "Meets Requirement"


def test_evaluate_contractor_reproduces_benchmark_m25_deviation_without_llm_tech_call() -> None:
    """Reproduce Phase 2.1A M25 vs M30 benchmark case: Deviation with 0 tech LLM calls."""
    tender = TenderSummary(
        project_title="NHAI Benchmark Culvert",
        project_category="Bridges",
        estimated_budget=Decimal("10000000"),
        completion_duration=18,
        completion_duration_unit="months",
        review_status="approved",
        criteria=[
            EvaluationCriterion(
                criterion_id="b_tech",
                category="technical",
                title="Concrete Grade",
                description="Structural concrete grade M30 required",
                mandatory=True,
                criterion_type="text",
                expected_value="M30",
                comparison_operator="equal",
                review_status="approved",
            )
        ],
    )
    bid_doc = ParsedDocument(
        document_id="bench_bid_tech",
        content_hash="bench_bt",
        parser_version="1.0",
        processing_status="completed",
        text_segments=[
            ParsedSegment(
                segment_id="bt_b1",
                text="Concrete grade M25 proposed instead of M30.",
                kind="paragraph",
                source=SourceReference(
                    document_id="bench_bid_tech",
                    filename="bid_tech.pdf",
                    page_no=1,
                    source_text="Concrete grade M25 proposed instead of M30.",
                ),
            )
        ],
    )
    # Simulate faulty 4B extraction proposing M25, plus ZERO LLM calls during evaluate_contractor
    prof_llm = FakeLLMClient(
        responses=[{"proposed_materials": ["Concrete grade M25"], "source_references": []}]
    )
    prof = extract_contractor_profile(
        contractor_id="ctr_bench",
        contractor_name="Bench Infra",
        parsed_docs=[bid_doc],
        llm_client=prof_llm,
        model="qwen3:4b",
    )
    eval_llm = FakeLLMClient(responses=[])
    ev = evaluate_contractor(
        contractor_profile=prof,
        contractor_docs=[bid_doc],
        tender_summary=tender,
        llm_client=eval_llm,
        model="qwen3:4b",
    )
    assert len(eval_llm.calls) == 0
    assert ev.criterion_findings[0].status == "Deviation"


def test_unit_incompatible_or_ambiguous_spec_requires_human_review() -> None:
    """Verify incompatible units (kW vs cum/hr) or conflicting grades trigger Requires Review."""
    specs = extract_comparable_specs(
        "Concrete Batching Plant 15 m3/hour capacity; fire endurance 120 minutes; EN196-1 >110 MPa"
    )
    assert specs["capacity_cum_hr"] == [Decimal("15")]
    assert specs["compressive_strength_mpa"] == [Decimal("110")]
    assert "EN 196-1" in specs["standards"] or "EN196-1" in specs["standards"]

    crit_cap = EvaluationCriterion(
        criterion_id="c_cap",
        category="technical",
        title="Plant Capacity",
        description="Concrete Batching Plant minimum 15 cum/hr",
        mandatory=True,
        criterion_type="numeric",
        expected_value="15",
        expected_unit="cum/hr",
        comparison_operator="minimum",
        review_status="approved",
    )
    doc_bad_unit = ParsedDocument(
        document_id="doc_u",
        content_hash="hu",
        parser_version="1.0",
        processing_status="completed",
        text_segments=[
            ParsedSegment(
                segment_id="su1",
                text="Concrete Batching Plant supplied is 15 kW electric motor.",
                kind="paragraph",
                source=SourceReference(document_id="doc_u", filename="bid.pdf", page_no=1),
            )
        ],
    )
    res_incompat = evaluate_specification_criterion(
        criterion=crit_cap,
        contractor_id="ctr_u",
        contractor_docs=[doc_bad_unit],
        candidate_segments=doc_bad_unit.text_segments,
    )
    assert res_incompat is not None
    assert res_incompat.status == "Requires Review"


def test_boq_tech_specs_deduplicate_repeated_preambles_and_keep_variants_distinct() -> None:
    """Verify repeated technical text is deduplicated while item dimensions stay distinct."""
    out = parse_document(
        Path("data/real_world/JSBCCL_65_2026_27/BOQ_164128.xls"),
        "real_xls_spec",
        "BOQ_164128.xls",
        "h_spec",
    )
    spec_summary = summarize_boq_technical_specs([out.parsed_document])
    assert spec_summary["work_item_count"] >= 1300
    # Repeated preambles dramatically fewer than total work items
    assert spec_summary["unique_preamble_count"] < spec_summary["work_item_count"]
    assert spec_summary["llm_requests_used"] == 0
    assert spec_summary["items_with_specs_count"] > 100
