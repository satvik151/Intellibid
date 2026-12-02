"""Versioned V2 evaluation, BOQ, financial, risk, and orchestration Pydantic contracts.

Preserves original frozen contracts in core/contracts.py unchanged.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, PlainSerializer

from core.contracts import Status as FrozenScopeStatus
from core.contracts_v2 import SourceReference, WorkbookSummary  # noqa: F401
from core.llm.base import InferenceMetrics

MoneyDecimal = Annotated[
    Decimal,
    PlainSerializer(lambda value: str(value), return_type=str, when_used="json"),
]

CriterionCategory = Literal[
    "financial",
    "technical",
    "experience",
    "documentation",
    "timeline",
    "scope",
    "commercial",
    "contractual",
    "other",
]
CriterionType = Literal[
    "numeric",
    "text",
    "document_presence",
    "boolean",
    "date",
    "duration",
    "scope_requirement",
    "complex",
]
ComparisonOperator = Literal[
    "equal",
    "minimum",
    "maximum",
    "range",
    "required",
    "semantic",
    "manual_review",
]
CriterionReviewStatus = Literal["draft", "approved", "modified", "removed", "manual"]
EvaluationStatus = Literal[
    "Meets Requirement",
    "Deviation",
    "Insufficient Evidence",
    "Unavailable",
    "Not Applicable",
    "Requires Review",
]
TaxInclusion = Literal["included", "excluded", "unclear", "unavailable"]
RiskSeverity = Literal["informational", "low", "medium", "high"]
RiskResolutionStatus = Literal["open", "acknowledged", "resolved"]
AnalysisStage = Literal[
    "queued",
    "extracting_tender",
    "awaiting_review",
    "evaluating",
    "completed",
    "partial_success",
    "failed",
]
RowClassification = Literal[
    "metadata",
    "header",
    "section_heading",
    "work_item",
    "continuation",
    "subtotal",
    "grand_total",
    "note",
    "blank",
    "requires_review",
]
ThreeWayStatus = Literal["Supported", "Not Supported", "Unknown"]


class ConditionNode(BaseModel):
    """Restricted deterministic eligibility condition AST (never uses eval)."""

    op: Literal[
        "AND",
        "OR",
        "minimum",
        "maximum",
        "equal",
        "range",
        "document_presence",
        "date_window",
        "minimum_project_count",
        "alternative",
    ]
    field: str | None = None
    expected_value: str | None = None
    expected_min: str | None = None
    expected_max: str | None = None
    expected_unit: str | None = None
    inclusive_min: bool = True
    inclusive_max: bool = True
    description: str | None = None
    children: list[ConditionNode] = Field(default_factory=list)


class FormulaSpec(BaseModel):
    """Approved restricted arithmetic formula specification (Decimal-only AST)."""

    formula_id: str
    name: str
    expression: str
    comparison_operator: ComparisonOperator = "minimum"
    variables: dict[str, str] = Field(default_factory=dict)
    constants: dict[str, str] = Field(default_factory=dict)
    unit: str | None = None
    notes: str | None = None
    source_references: list[SourceReference] = Field(default_factory=list)
    review_status: CriterionReviewStatus = "draft"


class FormulaEvaluationResult(BaseModel):
    """Deterministic evaluation output for a reviewed tender formula."""

    formula_id: str
    name: str
    expression: str
    inputs_used: dict[str, str | None] = Field(default_factory=dict)
    computed_value: MoneyDecimal | None = None
    threshold_value: MoneyDecimal | None = None
    status: ThreeWayStatus = "Unknown"
    missing_inputs: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    evidence: list[SourceReference] = Field(default_factory=list)


class TenderConflict(BaseModel):
    """Detected cross-section monetary, date, or rule inconsistency within tender docs."""

    conflict_id: str
    topic: str
    classification: Literal[
        "contradiction",
        "different_concept",
        "different_cost_basis",
        "amendment",
        "stage_difference",
        "historical_vs_current",
        "ambiguous",
    ] = "ambiguous"
    description: str
    values: list[str] = Field(default_factory=list)
    source_references: list[SourceReference] = Field(default_factory=list)
    resolution_status: RiskResolutionStatus = "open"
    requires_human_review: bool = True


class EquipmentRequirement(BaseModel):
    """Structured equipment/machinery requirement from tender schedules/annexures."""

    name: str
    min_quantity: int | None = None
    max_age_years: float | None = None
    min_capacity: str | None = None
    ownership_condition: str | None = None
    mandatory: bool | None = True
    source_references: list[SourceReference] = Field(default_factory=list)


class PersonnelRequirement(BaseModel):
    """Structured key personnel requirement from tender schedules/annexures."""

    role: str
    required_count: int | None = None
    min_years_experience: float | None = None
    education: str | None = None
    alternative_qualifications: list[str] = Field(default_factory=list)
    required_documents: list[str] = Field(default_factory=list)
    source_references: list[SourceReference] = Field(default_factory=list)


class EvaluationStageRule(BaseModel):
    """Tender-prescribed evaluation stage gating financial opening until approval."""

    stage_order: int = Field(ge=1)
    stage_name: str
    stage_type: Literal[
        "initial_review",
        "technical",
        "qualification",
        "clarification",
        "responsiveness_gate",
        "financial",
        "final_comparison",
    ]
    gates_financial_access: bool = False
    description: str | None = None
    source_references: list[SourceReference] = Field(default_factory=list)


class BOQPricingRule(BaseModel):
    """Tender-specific rule governing blank rates, words vs figures, and totals."""

    rule_id: str
    rule_type: Literal[
        "deemed_included_blank_rate",
        "unit_rate_governs",
        "words_govern",
        "tax_included",
        "rounding",
    ]
    description: str
    approved: bool = False
    source_references: list[SourceReference] = Field(default_factory=list)


class EvaluationCriterion(BaseModel):
    """Dynamic evaluation criterion extracted from tender documents or added by reviewer."""

    criterion_id: str
    category: CriterionCategory
    title: str
    description: str
    mandatory: bool | None = None
    criterion_type: CriterionType
    expected_value: str | None = None
    expected_unit: str | None = None
    comparison_operator: ComparisonOperator | None = None
    weight: float | None = None
    evaluation_stage: str | None = None
    clause_reference: str | None = None
    referenced_section: str | None = None
    is_incomplete_reference: bool = False
    condition_tree: ConditionNode | None = None
    formula_spec: FormulaSpec | None = None
    source_references: list[SourceReference] = Field(default_factory=list)
    review_status: CriterionReviewStatus = "draft"
    user_notes: str | None = None


class BOQItem(BaseModel):
    """Structured Bill of Quantities line item with exact decimal values and provenance."""

    boq_item_id: str
    composite_item_id: str | None = None
    item_number: str | None = None
    description: str
    quantity: MoneyDecimal | None = None
    unit: str | None = None
    estimated_rate: MoneyDecimal | None = None
    estimated_amount: MoneyDecimal | None = None
    cached_amount: MoneyDecimal | None = None
    amount_in_words: str | None = None
    formula_text: str | None = None
    section_title: str | None = None
    section_path: str | None = None
    row_classification: RowClassification = "work_item"
    is_blank_rate: bool = False
    is_zero_rate: bool = False
    deemed_included: bool = False
    extracted_specs: dict[str, Any] = Field(default_factory=dict)
    is_summary_row: bool = False
    needs_review: bool = False
    warnings: list[str] = Field(default_factory=list)
    source_references: list[SourceReference] = Field(default_factory=list)


class TenderSummary(BaseModel):
    """Structured summary of tender requirements, metadata, and extracted criteria."""

    project_title: str
    tender_reference: str | None = None
    issuing_authority: str | None = None
    project_category: str
    project_description: str | None = None
    project_location: str | None = None
    estimated_budget: MoneyDecimal | None = None
    currency: str = "INR"
    bid_submission_deadline: str | None = None
    completion_duration: float | None = None
    completion_duration_unit: str | None = None
    eligibility_summary: str | None = None
    technical_summary: str | None = None
    commercial_summary: str | None = None
    contractual_summary: str | None = None
    evaluation_method: str | None = None
    criteria: list[EvaluationCriterion] = Field(default_factory=list)
    boq_items: list[BOQItem] = Field(default_factory=list)
    tender_conflicts: list[TenderConflict] = Field(default_factory=list)
    equipment_requirements: list[EquipmentRequirement] = Field(default_factory=list)
    personnel_requirements: list[PersonnelRequirement] = Field(default_factory=list)
    evaluation_stages: list[EvaluationStageRule] = Field(default_factory=list)
    pricing_rules: list[BOQPricingRule] = Field(default_factory=list)
    formulas: list[FormulaSpec] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    source_references: list[SourceReference] = Field(default_factory=list)
    review_status: Literal["draft", "approved"] = "draft"


class ContractorProfile(BaseModel):
    """Structured commercial, technical, experience, and timeline evidence for one contractor."""

    contractor_id: str
    contractor_name: str
    quoted_amount: MoneyDecimal | None = None
    currency: str = "INR"
    tax_amount: MoneyDecimal | None = None
    tax_inclusion: TaxInclusion = "unavailable"
    discount_amount: MoneyDecimal | None = None
    additional_charges: MoneyDecimal | None = None
    years_of_experience: float | None = None
    annual_turnover: MoneyDecimal | None = None
    turnover_period: str | None = None
    similar_projects: list[dict[str, Any]] = Field(default_factory=list)
    proposed_duration: float | None = None
    proposed_duration_unit: str | None = None
    warranty: str | None = None
    payment_terms: str | None = None
    supplied_documents: list[str] = Field(default_factory=list)
    proposed_materials: list[str] = Field(default_factory=list)
    equipment_details: list[str] = Field(default_factory=list)
    manpower_details: list[str] = Field(default_factory=list)
    qualifications: list[str] = Field(default_factory=list)
    exclusions: list[str] = Field(default_factory=list)
    commercial_terms: list[str] = Field(default_factory=list)
    boq_items: list[BOQItem] = Field(default_factory=list)
    field_evidence: dict[str, list[SourceReference]] = Field(default_factory=dict)
    source_references: list[SourceReference] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class CriterionFinding(BaseModel):
    """Evidence-backed V2 evaluation finding for a single criterion and contractor."""

    finding_id: str
    criterion_id: str
    contractor_id: str
    category: CriterionCategory
    status: EvaluationStatus
    expected_value: str | None = None
    observed_value: str | None = None
    reason: str
    evidence: list[SourceReference] = Field(default_factory=list)
    rule_flags: list[str] = Field(default_factory=list)
    requires_human_review: bool = False
    clarification_question: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class ScopeEvaluationFinding(BaseModel):
    """Scope-coverage finding using exact frozen V1 status taxonomy and precedence."""

    finding_id: str
    criterion_id: str
    contractor_id: str
    status: FrozenScopeStatus
    reason: str
    evidence: list[SourceReference] = Field(default_factory=list)
    rule_flags: list[str] = Field(default_factory=list)
    requires_human_review: bool = False


class RiskFinding(BaseModel):
    """Structured procurement review risk indicator derived from findings."""

    risk_id: str
    contractor_id: str
    category: str
    severity: RiskSeverity
    title: str
    explanation: str
    evidence: list[SourceReference] = Field(default_factory=list)
    related_finding_ids: list[str] = Field(default_factory=list)
    suggested_action: str
    resolution_status: RiskResolutionStatus = "open"


class BOQComparisonRow(BaseModel):
    """Deterministic BOQ line-by-line comparison between tender and contractor submission."""

    tender_boq_item_id: str
    item_number: str | None = None
    description: str
    tender_quantity: MoneyDecimal | None = None
    tender_unit: str | None = None
    estimated_rate: MoneyDecimal | None = None
    estimated_amount: MoneyDecimal | None = None
    contractor_boq_item_id: str | None = None
    contractor_quantity: MoneyDecimal | None = None
    contractor_unit: str | None = None
    contractor_rate: MoneyDecimal | None = None
    submitted_amount: MoneyDecimal | None = None
    computed_amount: MoneyDecimal | None = None
    arithmetic_discrepancy: MoneyDecimal | None = None
    rate_difference: MoneyDecimal | None = None
    rate_difference_percent: MoneyDecimal | None = None
    quantity_difference: MoneyDecimal | None = None
    matching_method: str = "unmatched"
    flags: list[str] = Field(default_factory=list)
    needs_review: bool = False
    evidence: list[SourceReference] = Field(default_factory=list)


class ContractorFinancialSummary(BaseModel):
    """Deterministic financial summary for one contractor."""

    contractor_id: str
    quoted_amount: MoneyDecimal | None = None
    currency: str = "INR"
    base_amount: MoneyDecimal | None = None
    tax_amount: MoneyDecimal | None = None
    tax_inclusion: TaxInclusion = "unavailable"
    discount_amount: MoneyDecimal | None = None
    additional_charges: MoneyDecimal | None = None
    grand_total: MoneyDecimal | None = None
    computed_boq_total: MoneyDecimal | None = None
    arithmetic_discrepancy_count: int = 0
    budget_deviation: MoneyDecimal | None = None
    budget_deviation_percent: MoneyDecimal | None = None
    leveled_cost: MoneyDecimal | None = None
    has_unresolved_adjustments: bool = False
    missing_boq_item_count: int = 0
    warnings: list[str] = Field(default_factory=list)


class MandatoryCriteriaSummary(BaseModel):
    """Counts of mandatory criteria outcomes without arbitrary overall ranking scores."""

    meets_requirement: int = 0
    deviation: int = 0
    insufficient_evidence: int = 0
    unavailable: int = 0
    requires_review: int = 0


class ContractorEvaluation(BaseModel):
    """Complete evaluation result for a single contractor."""

    contractor_id: str
    contractor_profile: ContractorProfile
    criterion_findings: list[CriterionFinding] = Field(default_factory=list)
    scope_findings: list[ScopeEvaluationFinding] = Field(default_factory=list)
    financial_summary: ContractorFinancialSummary
    boq_comparison: list[BOQComparisonRow] = Field(default_factory=list)
    formula_results: list[FormulaEvaluationResult] = Field(default_factory=list)
    equipment_findings: list[CriterionFinding] = Field(default_factory=list)
    personnel_findings: list[CriterionFinding] = Field(default_factory=list)
    risks: list[RiskFinding] = Field(default_factory=list)
    clarification_questions: list[str] = Field(default_factory=list)
    evaluation_status: Literal["completed", "failed", "pending"] = "completed"
    stage_status: str = "technical_evaluated"
    error_message: str | None = None
    mandatory_criteria_summary: MandatoryCriteriaSummary = Field(
        default_factory=MandatoryCriteriaSummary
    )
    warnings: list[str] = Field(default_factory=list)


class AnalysisResult(BaseModel):
    """Top-level persisted evaluation result returned by Phase 2 analysis APIs."""

    analysis_id: str
    project_id: str
    tender_analysis_id: str
    status: AnalysisStage
    tender_summary: TenderSummary
    contractor_evaluations: list[ContractorEvaluation] = Field(default_factory=list)
    financial_comparison: list[ContractorFinancialSummary] = Field(default_factory=list)
    comparison_rows: list[dict[str, Any]] = Field(default_factory=list)
    risk_summary: dict[str, int] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    model_metadata: dict[str, Any] = Field(default_factory=dict)
    stage_state: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    completed_at: datetime | None = None


class TenderAnalysisRecord(BaseModel):
    """API response representing a persisted tender extraction and criteria review state."""

    tender_analysis_id: str
    project_id: str
    status: AnalysisStage
    criteria_version: int = 1
    tender_summary: TenderSummary
    model_metadata: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class CriterionPatchRequest(BaseModel):
    """Reviewer edits to an extracted evaluation criterion."""

    title: str | None = None
    description: str | None = None
    mandatory: bool | None = None
    criterion_type: CriterionType | None = None
    expected_value: str | None = None
    expected_unit: str | None = None
    comparison_operator: ComparisonOperator | None = None
    weight: float | None = None
    review_status: CriterionReviewStatus | None = None
    user_notes: str | None = None


class CriterionCreateManualRequest(BaseModel):
    """Manual criterion added by a human procurement reviewer."""

    category: CriterionCategory
    title: str
    description: str
    mandatory: bool | None = True
    criterion_type: CriterionType = "text"
    expected_value: str | None = None
    expected_unit: str | None = None
    comparison_operator: ComparisonOperator | None = "manual_review"
    weight: float | None = None
    user_notes: str | None = None


class FindingReviewRequest(BaseModel):
    """Human review override or note on a criterion finding."""

    status: EvaluationStatus | None = None
    requires_human_review: bool | None = None
    reviewer_notes: str | None = None
    clarification_question: str | None = None


class FindingReviewResponse(BaseModel):
    """Response after recording a human review event on a finding."""

    finding_id: str
    status: EvaluationStatus
    requires_human_review: bool
    reviewer_notes: str | None = None
    reviewed_at: datetime


class AnalysisProgress(BaseModel):
    """Live progress snapshot for a persistent contractor evaluation run."""

    analysis_id: str
    project_id: str
    status: AnalysisStage
    total_contractors: int = 0
    completed_contractors: int = 0
    failed_contractors: int = 0
    current_stage: str = "queued"
    current_contractor_id: str | None = None
    current_contractor_name: str | None = None
    error_message: str | None = None
    metrics: InferenceMetrics = Field(default_factory=InferenceMetrics)
    updated_at: datetime


class ProjectHistoryResponse(BaseModel):
    """Historical tender analyses, evaluation runs, and review events for a project."""

    project_id: str
    tender_analyses: list[dict[str, Any]] = Field(default_factory=list)
    evaluation_runs: list[dict[str, Any]] = Field(default_factory=list)
    review_events: list[dict[str, Any]] = Field(default_factory=list)


class ConflictPatchRequest(BaseModel):
    """Human review update for a detected tender inconsistency."""

    resolution_status: RiskResolutionStatus
    selected_value: str | None = None
    reviewer_notes: str | None = None


class FormulaEvaluateRequest(BaseModel):
    """Validated Decimal variable inputs for safe AST formula evaluation."""

    inputs: dict[str, str | None] = Field(default_factory=dict)
    threshold: str | None = None
    reviewer_notes: str | None = None
