"""Tests for V2 evaluation contracts and Decimal JSON serialization."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from core.contracts import Finding
from core.contracts_v2 import SourceReference
from core.contracts_v2_eval import (
    AnalysisResult,
    BOQItem,
    ContractorEvaluation,
    ContractorFinancialSummary,
    ContractorProfile,
    CriterionFinding,
    EvaluationCriterion,
    MandatoryCriteriaSummary,
    RiskFinding,
    TenderSummary,
)


def test_decimal_fields_serialize_as_exact_strings() -> None:
    """Verify Decimal financial amounts serialize as exact decimal strings in JSON."""
    boq = BOQItem(
        boq_item_id="boq_1",
        item_number="1.01",
        description="M30 Concrete",
        quantity=Decimal("125.50"),
        unit="cum",
        estimated_rate=Decimal("6400.25"),
        estimated_amount=Decimal("803231.375"),
        source_references=[],
    )
    dumped = json.loads(boq.model_dump_json())
    assert dumped["quantity"] == "125.50"
    assert dumped["estimated_rate"] == "6400.25"
    assert dumped["estimated_amount"] == "803231.375"


def test_v2_evaluation_statuses_and_frozen_scope_statuses_remain_distinct() -> None:
    """Verify V2 CriterionFinding statuses do not alter frozen V1 Finding statuses."""
    ref = SourceReference(document_id="doc1", filename="bid.pdf", page_no=1, source_text="M25")
    finding_v2 = CriterionFinding(
        finding_id="f_1",
        criterion_id="c_1",
        contractor_id="ctr_1",
        category="technical",
        status="Deviation",
        expected_value="M30",
        observed_value="M25",
        reason="Submitted concrete grade M25 differs from M30.",
        evidence=[ref],
        rule_flags=[],
        requires_human_review=True,
        clarification_question="Confirm upgrade to M30.",
        confidence=None,
    )
    assert finding_v2.status == "Deviation"
    assert finding_v2.confidence is None

    scope_v1 = Finding(
        req_id="R1",
        bid_id="ctr_1",
        status="Excluded",
        confidence=0.9,
        evidence_item_ids=["seg_1"],
        evidence_text="Traffic signage excluded.",
        page_no=2,
        reason="Explicitly excluded.",
    )
    assert scope_v1.status == "Excluded"

    with pytest.raises(ValidationError):
        CriterionFinding(
            finding_id="f_bad",
            criterion_id="c_1",
            contractor_id="ctr_1",
            category="technical",
            status="Included",
            reason="Wrong status taxonomy",
        )


def test_analysis_result_full_round_trip() -> None:
    """Verify TenderSummary, ContractorEvaluation, and AnalysisResult compose cleanly."""
    now = datetime.now(UTC)
    crit = EvaluationCriterion(
        criterion_id="c_1",
        category="technical",
        title="Concrete Grade",
        description="Minimum M30 RCC",
        mandatory=True,
        criterion_type="text",
        expected_value="M30",
        comparison_operator="equal",
        weight=None,
        review_status="approved",
    )
    tender = TenderSummary(
        project_title="Bridge Widening",
        project_category="Bridges",
        estimated_budget=Decimal("10000000.00"),
        currency="INR",
        criteria=[crit],
        review_status="approved",
    )
    profile = ContractorProfile(
        contractor_id="ctr_1",
        contractor_name="Apex Builders",
        quoted_amount=Decimal("9500000.00"),
        currency="INR",
        tax_inclusion="included",
    )
    risk = RiskFinding(
        risk_id="r_1",
        contractor_id="ctr_1",
        category="technical_deviation",
        severity="high",
        title="Concrete grade deviation",
        explanation="Proposed M25 instead of M30.",
        suggested_action="Seek technical clarification.",
    )
    ce = ContractorEvaluation(
        contractor_id="ctr_1",
        contractor_profile=profile,
        criterion_findings=[],
        scope_findings=[],
        financial_summary=ContractorFinancialSummary(
            contractor_id="ctr_1",
            quoted_amount=Decimal("9500000.00"),
            currency="INR",
        ),
        boq_comparison=[],
        risks=[risk],
        clarification_questions=["Please confirm M30 compliance."],
        evaluation_status="completed",
        mandatory_criteria_summary=MandatoryCriteriaSummary(),
        warnings=[],
    )
    result = AnalysisResult(
        analysis_id="run_1",
        project_id="proj_1",
        tender_analysis_id="ta_1",
        status="completed",
        tender_summary=tender,
        contractor_evaluations=[ce],
        financial_comparison=[],
        comparison_rows=[],
        risk_summary={"high": 1},
        warnings=[],
        model_metadata={"provider": "ollama", "model": "qwen3:4b"},
        created_at=now,
        completed_at=now,
    )
    restored = AnalysisResult.model_validate_json(result.model_dump_json())
    assert restored.analysis_id == "run_1"
    assert restored.tender_summary.estimated_budget == Decimal("10000000.00")
