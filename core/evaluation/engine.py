"""Hybrid deterministic + retrieval-augmented local-LLM contractor evaluation engine."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from core.contracts import Status as FrozenScopeStatus
from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference
from core.contracts_v2_eval import (
    ContractorEvaluation,
    ContractorFinancialSummary,
    ContractorProfile,
    CriterionFinding,
    EvaluationCriterion,
    EvaluationStatus,
    FormulaEvaluationResult,
    MandatoryCriteriaSummary,
    RiskFinding,
    ScopeEvaluationFinding,
    TenderSummary,
)
from core.evaluation.conditions import (
    evaluate_condition_tree,
    evaluate_equipment_requirements,
    evaluate_personnel_requirements,
    three_way_to_v2_status,
)
from core.evaluation.evidence_confidence import assess_finding_evidence
from core.evaluation.formulas import evaluate_formula_spec
from core.evaluation.scope_precedence import ScopeSignal, resolve_scope_precedence
from core.evaluation.spec_evaluator import evaluate_specification_criterion
from core.extraction.evidence import validate_source_references
from core.financial.calculations import (
    compare_durations,
    compute_budget_deviation,
    compute_leveled_cost,
    compute_tax_and_grand_total,
    parse_decimal_amount,
)
from core.llm.base import LLMClient, load_prompt
from core.matching.boq_matcher import match_boq_items
from core.matching.embeddings import EmbedderProtocol
from core.matching.retrieval import HybridRetriever, RetrievedCandidate
from core.matching.vector_store import ContractorVectorStore


class _TechnicalJudgeOutput(BaseModel):
    """Structured LLM judgment for a technical, commercial, or experience criterion."""

    observed_value: str | None = None
    reason: str
    status: EvaluationStatus
    evidence: list[SourceReference] = Field(default_factory=list)
    requires_human_review: bool = False
    clarification_question: str | None = None


class _BatchedCriterionJudgment(BaseModel):
    """Single item inside a batched technical/commercial LLM judgment response."""

    criterion_id: str
    observed_value: str | None = None
    reason: str
    status: EvaluationStatus
    evidence: list[SourceReference] = Field(default_factory=list)
    requires_human_review: bool = False
    clarification_question: str | None = None


class _BatchedTechnicalJudgeOutput(BaseModel):
    """Batched structured LLM judgments for multiple semantic criteria."""

    judgments: list[_BatchedCriterionJudgment] = Field(default_factory=list)


class _ScopeJudgeOutput(BaseModel):
    """Structured LLM scope classification preserving frozen V1 statuses."""

    scope_status: FrozenScopeStatus
    reason: str
    evidence: list[SourceReference] = Field(default_factory=list)
    requires_human_review: bool = False


def _format_candidate_excerpts(candidates: list[RetrievedCandidate]) -> str:
    """Format retrieved candidates with locator tags and retrieval/qualification hints."""
    lines: list[str] = []
    for cand in candidates:
        src = cand.source
        if src.page_no is not None:
            loc = f"[doc={src.document_id} file={src.filename} page={src.page_no}]"
        else:
            loc = (
                f"[doc={src.document_id} file={src.filename} "
                f"sheet={src.sheet_name} row={src.row_start}]"
            )
        ind = (
            f" [indicators={','.join(cand.qualification_indicators)}]"
            if cand.qualification_indicators
            else ""
        )
        lines.append(f"{loc}{ind} {cand.text}")
    return "\n".join(lines)


def _evaluate_numeric_criterion(
    criterion: EvaluationCriterion,
    profile: ContractorProfile,
    incomplete_processing: bool,
) -> CriterionFinding:
    """Deterministically evaluate numeric eligibility/threshold criteria."""
    fid = f"find_{uuid.uuid4().hex[:10]}"
    threshold = parse_decimal_amount(criterion.expected_value)
    if threshold is None:
        return assess_finding_evidence(
            CriterionFinding(
                finding_id=fid,
                criterion_id=criterion.criterion_id,
                contractor_id=profile.contractor_id,
                category=criterion.category,
                status="Unavailable",
                expected_value=criterion.expected_value,
                observed_value=None,
                reason=(
                    "No numeric threshold specified in tender criterion; "
                    "cannot invent threshold."
                ),
                requires_human_review=True,
            ),
            incomplete_processing=incomplete_processing,
        )

    title_lower = f"{criterion.title} {criterion.description}".lower()
    observed_val: Decimal | None = None
    observed_str: str | None = None
    evidence: list[SourceReference] = []

    if "turnover" in title_lower:
        observed_val = profile.annual_turnover
        observed_str = str(observed_val) if observed_val is not None else None
        evidence = list(
            profile.field_evidence.get("annual_turnover", profile.source_references[:2])
        )
    elif "experience" in title_lower or "year" in title_lower:
        if profile.years_of_experience is not None:
            observed_val = Decimal(str(profile.years_of_experience))
            observed_str = f"{profile.years_of_experience:g}"
            evidence = list(
                profile.field_evidence.get("years_of_experience", profile.source_references[:2])
            )
    elif "similar" in title_lower and "project" in title_lower:
        if profile.similar_projects:
            observed_val = Decimal(len(profile.similar_projects))
            observed_str = str(len(profile.similar_projects))
            evidence = list(profile.source_references[:2])
    elif "quote" in title_lower or "price" in title_lower or "budget" in title_lower:
        observed_val = profile.quoted_amount
        observed_str = str(observed_val) if observed_val is not None else None
        evidence = list(profile.field_evidence.get("quoted_amount", profile.source_references[:2]))

    if observed_val is None:
        status: EvaluationStatus = (
            "Requires Review" if incomplete_processing else "Insufficient Evidence"
        )
        return assess_finding_evidence(
            CriterionFinding(
                finding_id=fid,
                criterion_id=criterion.criterion_id,
                contractor_id=profile.contractor_id,
                category=criterion.category,
                status=status,
                expected_value=str(threshold),
                observed_value=None,
                reason=(
                    "Submission processing was incomplete."
                    if incomplete_processing
                    else f"No documented value located for '{criterion.title}'."
                ),
                evidence=evidence,
                requires_human_review=True,
                clarification_question=(
                    f"Please provide documented evidence for '{criterion.title}'."
                ),
            ),
            incomplete_processing=incomplete_processing,
        )

    op = criterion.comparison_operator or "minimum"
    meets = False
    if op == "minimum":
        meets = observed_val >= threshold
    elif op == "maximum":
        meets = observed_val <= threshold
    elif op == "equal":
        meets = observed_val == threshold
    else:
        return assess_finding_evidence(
            CriterionFinding(
                finding_id=fid,
                criterion_id=criterion.criterion_id,
                contractor_id=profile.contractor_id,
                category=criterion.category,
                status="Requires Review",
                expected_value=str(threshold),
                observed_value=observed_str,
                reason=f"Operator '{op}' requires human verification.",
                evidence=evidence,
                requires_human_review=True,
            ),
            incomplete_processing=incomplete_processing,
        )

    if meets:
        return assess_finding_evidence(
            CriterionFinding(
                finding_id=fid,
                criterion_id=criterion.criterion_id,
                contractor_id=profile.contractor_id,
                category=criterion.category,
                status="Meets Requirement",
                expected_value=str(threshold),
                observed_value=observed_str,
                reason=f"Documented value ({observed_str}) satisfies threshold ({threshold}).",
                evidence=evidence,
                requires_human_review=False,
            ),
            has_deterministic_rule_agreement=True,
            incomplete_processing=incomplete_processing,
        )

    return assess_finding_evidence(
        CriterionFinding(
            finding_id=fid,
            criterion_id=criterion.criterion_id,
            contractor_id=profile.contractor_id,
            category=criterion.category,
            status="Deviation",
            expected_value=str(threshold),
            observed_value=observed_str,
            reason=f"Documented value ({observed_str}) does not meet required ({threshold}).",
            evidence=evidence,
            requires_human_review=True,
            clarification_question=(
                f"Submitted value ({observed_str}) differs from required '{criterion.title}' "
                f"({threshold}); please clarify."
            ),
        ),
        has_deterministic_rule_agreement=True,
        incomplete_processing=incomplete_processing,
    )


def _evaluate_document_presence(
    criterion: EvaluationCriterion,
    profile: ContractorProfile,
    all_segments: list[ParsedSegment],
    incomplete_processing: bool,
) -> CriterionFinding:
    """Deterministically verify whether a required document appears in submission records."""
    fid = f"find_{uuid.uuid4().hex[:10]}"
    target = (criterion.expected_value or criterion.title).lower()
    keywords = [tok for tok in target.replace("-", " ").split() if len(tok) >= 3]

    for doc_name in profile.supplied_documents:
        low_doc = doc_name.lower()
        if target in low_doc or (keywords and all(kw in low_doc for kw in keywords)):
            return assess_finding_evidence(
                CriterionFinding(
                    finding_id=fid,
                    criterion_id=criterion.criterion_id,
                    contractor_id=profile.contractor_id,
                    category=criterion.category,
                    status="Meets Requirement",
                    expected_value=criterion.expected_value or criterion.title,
                    observed_value=doc_name,
                    reason=f"Supplied document list references '{doc_name}'.",
                    evidence=list(profile.source_references[:2]),
                    requires_human_review=False,
                ),
                has_deterministic_rule_agreement=True,
                incomplete_processing=incomplete_processing,
            )

    for seg in all_segments:
        low_seg = seg.text.lower()
        if keywords and all(kw in low_seg for kw in keywords):
            return assess_finding_evidence(
                CriterionFinding(
                    finding_id=fid,
                    criterion_id=criterion.criterion_id,
                    contractor_id=profile.contractor_id,
                    category=criterion.category,
                    status="Meets Requirement",
                    expected_value=criterion.expected_value or criterion.title,
                    observed_value="Referenced in submission text",
                    reason=f"Submission references '{criterion.title}'.",
                    evidence=[seg.source],
                    requires_human_review=True,
                ),
                has_deterministic_rule_agreement=True,
                incomplete_processing=incomplete_processing,
            )

    reason = (
        f"Document '{criterion.title}' was not located; processing was incomplete."
        if incomplete_processing
        else (
            f"Document '{criterion.title}' was not located in supplied submission. "
            "Missing file does not prove absence of underlying qualification."
        )
    )
    return assess_finding_evidence(
        CriterionFinding(
            finding_id=fid,
            criterion_id=criterion.criterion_id,
            contractor_id=profile.contractor_id,
            category=criterion.category,
            status="Requires Review" if incomplete_processing else "Insufficient Evidence",
            expected_value=criterion.expected_value or criterion.title,
            observed_value=None,
            reason=reason,
            evidence=[],
            rule_flags=["MISSING_MANDATORY_DOCUMENT"] if criterion.mandatory else [],
            requires_human_review=True,
            clarification_question=f"Please submit '{criterion.title}' for verification.",
        ),
        incomplete_processing=incomplete_processing,
    )


def _map_scope_to_v2_status(
    scope_status: FrozenScopeStatus,
    incomplete_processing: bool,
) -> EvaluationStatus:
    """Map frozen V1 scope coverage statuses to V2 criterion finding statuses."""
    if scope_status == "Included":
        return "Meets Requirement"
    if scope_status == "Excluded":
        return "Deviation"
    if scope_status in {"Partial", "Unclear"}:
        return "Requires Review"
    return "Requires Review" if incomplete_processing else "Insufficient Evidence"


def evaluate_contractor(
    *,
    contractor_profile: ContractorProfile,
    contractor_docs: list[ParsedDocument],
    tender_summary: TenderSummary,
    llm_client: LLMClient,
    model: str,
    project_id: str | None = None,
    vector_store: ContractorVectorStore | None = None,
    embedder: EmbedderProtocol | None = None,
    retrieval_top_k: int = 5,
    batch_semantic_criteria: bool = False,
    context_size: int = 8192,
) -> ContractorEvaluation:
    """Evaluate a contractor using isolated FAISS/hybrid retrieval + deterministic rules."""
    system_prompt, prompt_version = load_prompt("technical_judge_v2.md")
    all_segments = [seg for doc in contractor_docs for seg in doc.text_segments]
    incomplete_processing = any(
        doc.processing_status in {"failed", "needs_ocr"} for doc in contractor_docs
    )
    warnings: list[str] = list(contractor_profile.warnings)
    if incomplete_processing:
        warnings.append(
            "One or more contractor documents failed parsing or require OCR; "
            "missing items are flagged as Requires Review rather than Not Found."
        )

    effective_project_id = project_id or "default_project"
    effective_embedder = embedder or (vector_store.embedder if vector_store is not None else None)
    retriever = HybridRetriever(vector_store=vector_store)

    criterion_findings: list[CriterionFinding] = []
    scope_findings: list[ScopeEvaluationFinding] = []
    pending_tech_criteria: list[tuple[EvaluationCriterion, list[RetrievedCandidate]]] = []

    active_criteria = [c for c in tender_summary.criteria if c.review_status != "removed"]
    non_scope_semantic_count = sum(
        1
        for crit in active_criteria
        if all_segments
        and crit.criterion_type
        not in {"numeric", "duration", "document_presence", "scope_requirement"}
        and crit.category not in {"timeline", "documentation", "scope"}
    )
    should_batch_tech = batch_semantic_criteria and non_scope_semantic_count > 1

    def _to_tech_finding(
        crit: EvaluationCriterion,
        judged_item: _TechnicalJudgeOutput,
    ) -> CriterionFinding:
        """Convert validated technical LLM judgment into an evidence-checked finding."""
        valid_ev, ev_warnings = validate_source_references(judged_item.evidence, contractor_docs)
        warnings.extend(ev_warnings)
        final_status: EvaluationStatus = judged_item.status
        needs_review = judged_item.requires_human_review
        if judged_item.evidence and not valid_ev:
            final_status = "Requires Review"
            needs_review = True
        if final_status in {"Deviation", "Requires Review"}:
            needs_review = True
        return assess_finding_evidence(
            CriterionFinding(
                finding_id=f"find_{uuid.uuid4().hex[:10]}",
                criterion_id=crit.criterion_id,
                contractor_id=contractor_profile.contractor_id,
                category=crit.category,
                status=final_status,
                expected_value=crit.expected_value,
                observed_value=judged_item.observed_value,
                reason=judged_item.reason,
                evidence=valid_ev,
                requires_human_review=needs_review,
                clarification_question=judged_item.clarification_question,
                confidence=None,
            ),
            incomplete_processing=incomplete_processing,
        )

    def _evaluate_single_tech(
        crit: EvaluationCriterion,
        cands: list[RetrievedCandidate],
    ) -> CriterionFinding:
        """Evaluate one non-scope technical/commercial criterion with retrieved excerpts."""
        cand_excerpts = _format_candidate_excerpts(cands)
        expected_line = f"Expected Value: {crit.expected_value}\n" if crit.expected_value else ""
        user_prompt = (
            f"Criterion ({crit.category}): {crit.title}\n"
            f"Description: {crit.description}\n"
            f"{expected_line}"
            f"Contractor Excerpts:\n{cand_excerpts}"
        )
        judged_tech = llm_client.complete_json(
            system=system_prompt,
            user=user_prompt,
            schema=_TechnicalJudgeOutput,
            model=model,
            temperature=0.0,
            prompt_version=prompt_version,
            schema_version="technical_judge_v2",
            extra_cache_key=f"{contractor_profile.contractor_id}:{crit.criterion_id}",
        )
        return _to_tech_finding(crit, judged_tech)

    for criterion in active_criteria:
        if criterion.condition_tree is not None:
            cond_status, cond_reason = evaluate_condition_tree(
                criterion.condition_tree, contractor_profile
            )
            criterion_findings.append(
                assess_finding_evidence(
                    CriterionFinding(
                        finding_id=f"find_{uuid.uuid4().hex[:10]}",
                        criterion_id=criterion.criterion_id,
                        contractor_id=contractor_profile.contractor_id,
                        category=criterion.category,
                        status=three_way_to_v2_status(
                            cond_status, incomplete_processing=incomplete_processing
                        ),
                        expected_value=criterion.expected_value,
                        observed_value=cond_status,
                        reason=cond_reason,
                        evidence=list(contractor_profile.source_references[:2]),
                        requires_human_review=(cond_status != "Supported"),
                    ),
                    has_deterministic_rule_agreement=True,
                    incomplete_processing=incomplete_processing,
                )
            )
            continue

        if criterion.criterion_type == "numeric":
            criterion_findings.append(
                _evaluate_numeric_criterion(criterion, contractor_profile, incomplete_processing)
            )
            continue

        if criterion.criterion_type == "duration" or criterion.category == "timeline":
            req_val = (
                float(criterion.expected_value)
                if criterion.expected_value and parse_decimal_amount(criterion.expected_value)
                else tender_summary.completion_duration
            )
            req_unit = criterion.expected_unit or tender_summary.completion_duration_unit
            cmp = compare_durations(
                req_val,
                req_unit,
                contractor_profile.proposed_duration,
                contractor_profile.proposed_duration_unit,
            )
            status_val: EvaluationStatus = cmp["status"]
            if incomplete_processing and status_val == "Insufficient Evidence":
                status_val = "Requires Review"
            finding = CriterionFinding(
                finding_id=f"find_{uuid.uuid4().hex[:10]}",
                criterion_id=criterion.criterion_id,
                contractor_id=contractor_profile.contractor_id,
                category=criterion.category,
                status=status_val,
                expected_value=f"{req_val:g} {req_unit}" if req_val and req_unit else None,
                observed_value=(
                    f"{contractor_profile.proposed_duration:g} "
                    f"{contractor_profile.proposed_duration_unit}"
                    if contractor_profile.proposed_duration is not None
                    and contractor_profile.proposed_duration_unit
                    else None
                ),
                reason=cmp["reason"],
                evidence=list(
                    contractor_profile.field_evidence.get(
                        "proposed_duration", contractor_profile.source_references[:2]
                    )
                ),
                requires_human_review=bool(cmp["requires_human_review"]),
                clarification_question=(
                    "Please confirm proposed completion timeline and milestones."
                    if cmp["requires_human_review"]
                    else None
                ),
            )
            criterion_findings.append(
                assess_finding_evidence(
                    finding,
                    has_deterministic_rule_agreement=True,
                    incomplete_processing=incomplete_processing,
                )
            )
            continue

        if criterion.criterion_type == "document_presence" or criterion.category == "documentation":
            criterion_findings.append(
                _evaluate_document_presence(
                    criterion, contractor_profile, all_segments, incomplete_processing
                )
            )
            continue

        if not all_segments:
            if criterion.criterion_type == "scope_requirement" or criterion.category == "scope":
                resolved_empty = resolve_scope_precedence(
                    [], incomplete_processing=incomplete_processing
                )
                scope_findings.append(
                    ScopeEvaluationFinding(
                        finding_id=f"scope_{uuid.uuid4().hex[:10]}",
                        criterion_id=criterion.criterion_id,
                        contractor_id=contractor_profile.contractor_id,
                        status=resolved_empty.status,
                        reason=resolved_empty.reason,
                        rule_flags=resolved_empty.rule_flags,
                        requires_human_review=True,
                    )
                )
            criterion_findings.append(
                assess_finding_evidence(
                    CriterionFinding(
                        finding_id=f"find_{uuid.uuid4().hex[:10]}",
                        criterion_id=criterion.criterion_id,
                        contractor_id=contractor_profile.contractor_id,
                        category=criterion.category,
                        status="Requires Review"
                        if incomplete_processing
                        else "Insufficient Evidence",
                        expected_value=criterion.expected_value,
                        observed_value=None,
                        reason="No parsed submission text available for evaluation.",
                        requires_human_review=True,
                    ),
                    incomplete_processing=incomplete_processing,
                )
            )
            continue

        query = f"{criterion.title} {criterion.description} {criterion.expected_value or ''}"
        candidates = retriever.retrieve(
            project_id=effective_project_id,
            contractor_id=contractor_profile.contractor_id,
            docs=contractor_docs,
            query=query,
            top_k=retrieval_top_k,
        )
        excerpts = _format_candidate_excerpts(candidates)

        if criterion.criterion_type == "scope_requirement" or criterion.category == "scope":
            user_prompt = (
                f"Scope Requirement: {criterion.title}\n"
                f"Description: {criterion.description}\n"
                f"Contractor Excerpts:\n{excerpts}"
            )
            judged = llm_client.complete_json(
                system=system_prompt,
                user=user_prompt,
                schema=_ScopeJudgeOutput,
                model=model,
                temperature=0.0,
                prompt_version=prompt_version,
                schema_version="scope_judge_v2",
                extra_cache_key=f"{contractor_profile.contractor_id}:{criterion.criterion_id}",
            )
            valid_ev, ev_warnings = validate_source_references(judged.evidence, contractor_docs)
            warnings.extend(ev_warnings)

            signals = [
                ScopeSignal(
                    status=judged.scope_status,
                    reason=judged.reason,
                    source=ev_ref,
                    is_relevant=True,
                )
                for ev_ref in (valid_ev or [None])
            ]
            resolved_scope = resolve_scope_precedence(
                signals, incomplete_processing=incomplete_processing
            )
            final_scope_status = resolved_scope.status

            scope_findings.append(
                ScopeEvaluationFinding(
                    finding_id=f"scope_{uuid.uuid4().hex[:10]}",
                    criterion_id=criterion.criterion_id,
                    contractor_id=contractor_profile.contractor_id,
                    status=final_scope_status,
                    reason=resolved_scope.reason,
                    evidence=resolved_scope.evidence,
                    rule_flags=resolved_scope.rule_flags,
                    requires_human_review=judged.requires_human_review
                    or bool(ev_warnings)
                    or resolved_scope.requires_human_review,
                )
            )
            criterion_findings.append(
                assess_finding_evidence(
                    CriterionFinding(
                        finding_id=f"find_{uuid.uuid4().hex[:10]}",
                        criterion_id=criterion.criterion_id,
                        contractor_id=contractor_profile.contractor_id,
                        category=criterion.category,
                        status=_map_scope_to_v2_status(final_scope_status, incomplete_processing),
                        expected_value=criterion.expected_value or criterion.title,
                        observed_value=final_scope_status,
                        reason=resolved_scope.reason,
                        evidence=resolved_scope.evidence,
                        requires_human_review=judged.requires_human_review
                        or final_scope_status != "Included",
                    ),
                    incomplete_processing=incomplete_processing,
                )
            )
        else:
            cand_segs = [
                ParsedSegment(
                    segment_id=c.segment_id,
                    text=c.text,
                    kind="paragraph",
                    source=c.source,
                )
                for c in candidates
            ]
            spec_finding = evaluate_specification_criterion(
                criterion=criterion,
                contractor_id=contractor_profile.contractor_id,
                contractor_docs=contractor_docs,
                candidate_segments=cand_segs,
                incomplete_processing=incomplete_processing,
            )
            if spec_finding is not None:
                criterion_findings.append(spec_finding)
            elif should_batch_tech:
                pending_tech_criteria.append((criterion, candidates))
            else:
                criterion_findings.append(_evaluate_single_tech(criterion, candidates))

    # Evaluate remaining semantic technical/commercial criteria in one batch when multiple exist.
    if pending_tech_criteria:
        batched_handled = False
        combined_blocks: list[str] = []
        for crit, cands in pending_tech_criteria:
            exp = f" (Expected: {crit.expected_value})" if crit.expected_value else ""
            combined_blocks.append(
                f"--- CRITERION {crit.criterion_id} ({crit.category}): {crit.title}{exp}\n"
                f"Description: {crit.description}\n"
                f"Excerpts:\n{_format_candidate_excerpts(cands)}"
            )
        batch_prompt = (
            "Evaluate each listed criterion independently and return one judgment per "
            "criterion_id.\n\n" + "\n\n".join(combined_blocks)
        )
        # Only batch when safely inside ~55% of context budget.
        if (len(batch_prompt) // 3) < max(512, int(context_size * 0.55)):
            try:
                batch_out = llm_client.complete_json(
                    system=system_prompt,
                    user=batch_prompt,
                    schema=_BatchedTechnicalJudgeOutput,
                    model=model,
                    temperature=0.0,
                    prompt_version=prompt_version,
                    schema_version="technical_judge_batch_v2",
                    extra_cache_key=(
                        f"{contractor_profile.contractor_id}:batch:"
                        f"{','.join(c.criterion_id for c, _ in pending_tech_criteria)}"
                    ),
                )
                by_cid = {j.criterion_id: j for j in batch_out.judgments}
                if all(c.criterion_id in by_cid for c, _ in pending_tech_criteria):
                    batched_handled = True
                    for crit, _ in pending_tech_criteria:
                        j = by_cid[crit.criterion_id]
                        criterion_findings.append(
                            _to_tech_finding(
                                crit,
                                _TechnicalJudgeOutput(
                                    status=j.status,
                                    observed_value=j.observed_value,
                                    reason=j.reason,
                                    evidence=j.evidence,
                                    requires_human_review=j.requires_human_review,
                                    clarification_question=j.clarification_question,
                                ),
                            )
                        )
            except Exception:
                batched_handled = False

        if not batched_handled:
            for crit, cands in pending_tech_criteria:
                criterion_findings.append(_evaluate_single_tech(crit, cands))

    # Deterministic specification-aware BOQ & Financial Summary
    approved_deemed = any(
        r.rule_type == "deemed_included_blank_rate" and r.approved
        for r in tender_summary.pricing_rules
    )
    boq_rows = match_boq_items(
        tender_summary.boq_items,
        contractor_profile.boq_items,
        embedder=effective_embedder,
        approved_deemed_included=approved_deemed,
    )
    computed_boq_total: Decimal | None = None
    row_totals = [
        r.computed_amount or r.submitted_amount
        for r in boq_rows
        if (r.computed_amount or r.submitted_amount) is not None
    ]
    if row_totals:
        computed_boq_total = sum(row_totals, Decimal("0"))

    tax_info = compute_tax_and_grand_total(
        quoted_amount=contractor_profile.quoted_amount,
        tax_inclusion=contractor_profile.tax_inclusion,
        tax_amount=contractor_profile.tax_amount,
        discount_amount=contractor_profile.discount_amount,
        additional_charges=contractor_profile.additional_charges,
    )
    warnings.extend(tax_info["warnings"])

    budget_dev, budget_pct = compute_budget_deviation(
        contractor_profile.quoted_amount, tender_summary.estimated_budget
    )
    arith_count = sum(1 for r in boq_rows if "ARITHMETIC_DISCREPANCY" in r.flags)
    missing_boq_count = sum(1 for r in boq_rows if r.matching_method == "unmatched")

    unresolved_adjustments = (
        contractor_profile.tax_inclusion in {"unclear", "unavailable"}
        or missing_boq_count > 0
        or (
            contractor_profile.tax_inclusion == "excluded" and contractor_profile.tax_amount is None
        )
    )
    leveled_cost, still_unresolved = compute_leveled_cost(
        tax_info["grand_total"],
        approved_additions=Decimal("0"),
        approved_deductions=Decimal("0"),
        has_unknown_adjustments=unresolved_adjustments,
    )

    fin_summary = ContractorFinancialSummary(
        contractor_id=contractor_profile.contractor_id,
        quoted_amount=contractor_profile.quoted_amount,
        currency=contractor_profile.currency,
        base_amount=tax_info["base_amount"],
        tax_amount=contractor_profile.tax_amount,
        tax_inclusion=contractor_profile.tax_inclusion,
        discount_amount=contractor_profile.discount_amount,
        additional_charges=contractor_profile.additional_charges,
        grand_total=tax_info["grand_total"],
        computed_boq_total=computed_boq_total,
        arithmetic_discrepancy_count=arith_count,
        budget_deviation=budget_dev,
        budget_deviation_percent=budget_pct,
        leveled_cost=leveled_cost,
        has_unresolved_adjustments=still_unresolved,
        missing_boq_item_count=missing_boq_count,
        warnings=list(tax_info["warnings"]),
    )

    mandatory_summary = MandatoryCriteriaSummary()
    active_map = {c.criterion_id: c for c in active_criteria}
    risks: list[RiskFinding] = []
    clarifications: list[str] = []

    for finding in criterion_findings:
        crit = active_map.get(finding.criterion_id)
        if crit and crit.mandatory:
            if finding.status == "Meets Requirement":
                mandatory_summary.meets_requirement += 1
            elif finding.status == "Deviation":
                mandatory_summary.deviation += 1
            elif finding.status == "Insufficient Evidence":
                mandatory_summary.insufficient_evidence += 1
            elif finding.status == "Unavailable":
                mandatory_summary.unavailable += 1
            elif finding.status == "Requires Review":
                mandatory_summary.requires_review += 1

        if finding.clarification_question:
            clarifications.append(finding.clarification_question)

        if "MISSING_MANDATORY_DOCUMENT" in finding.rule_flags:
            risks.append(
                RiskFinding(
                    risk_id=f"risk_{uuid.uuid4().hex[:10]}",
                    contractor_id=contractor_profile.contractor_id,
                    category="missing_mandatory_document",
                    severity="high",
                    title=f"Missing document: {crit.title if crit else finding.criterion_id}",
                    explanation=finding.reason,
                    evidence=finding.evidence,
                    related_finding_ids=[finding.finding_id],
                    suggested_action=(
                        "Request missing document from contractor before shortlisting."
                    ),
                )
            )
        elif finding.status == "Deviation":
            severity: Literal["informational", "low", "medium", "high"] = (
                "high" if (crit and crit.mandatory) else "medium"
            )
            risks.append(
                RiskFinding(
                    risk_id=f"risk_{uuid.uuid4().hex[:10]}",
                    contractor_id=contractor_profile.contractor_id,
                    category=f"{finding.category}_deviation",
                    severity=severity,
                    title=f"Deviation on {crit.title if crit else finding.criterion_id}",
                    explanation=finding.reason,
                    evidence=finding.evidence,
                    related_finding_ids=[finding.finding_id],
                    suggested_action=(
                        "Review deviation and issue technical/commercial clarification."
                    ),
                )
            )

    if contractor_profile.tax_inclusion in {"unclear", "unavailable"} or (
        contractor_profile.tax_inclusion == "excluded" and contractor_profile.tax_amount is None
    ):
        q = (
            "Please confirm whether the quoted total includes applicable GST/taxes "
            "and identify the corresponding tax amount."
        )
        clarifications.append(q)
        risks.append(
            RiskFinding(
                risk_id=f"risk_{uuid.uuid4().hex[:10]}",
                contractor_id=contractor_profile.contractor_id,
                category="unclear_tax_inclusion",
                severity="high",
                title="Unclear tax inclusion or missing tax amount",
                explanation="Tax treatment of quoted total is unclear or unspecified.",
                evidence=list(contractor_profile.source_references[:2]),
                related_finding_ids=[],
                suggested_action="Confirm tax applicability before financial comparison.",
            )
        )

    if arith_count > 0:
        clarifications.append(
            "Please reconcile BOQ line-item arithmetic discrepancies where Quantity x Rate "
            "differs from the submitted line amount."
        )
        risks.append(
            RiskFinding(
                risk_id=f"risk_{uuid.uuid4().hex[:10]}",
                contractor_id=contractor_profile.contractor_id,
                category="arithmetic_discrepancy",
                severity="high",
                title=f"{arith_count} BOQ arithmetic discrepancy(ies) detected",
                explanation="Submitted BOQ line amount(s) do not match Quantity x Rate.",
                evidence=[],
                related_finding_ids=[],
                suggested_action="Verify unit rates and corrected line totals per tender rules.",
            )
        )

    if budget_pct is not None and budget_pct > Decimal("10"):
        risks.append(
            RiskFinding(
                risk_id=f"risk_{uuid.uuid4().hex[:10]}",
                contractor_id=contractor_profile.contractor_id,
                category="budget_overrun",
                severity="medium",
                title=f"Quoted amount exceeds estimated budget by {budget_pct}%",
                explanation=(
                    f"Quoted {contractor_profile.quoted_amount} vs budget "
                    f"{tender_summary.estimated_budget}."
                ),
                evidence=list(contractor_profile.source_references[:2]),
                related_finding_ids=[],
                suggested_action="Review cost drivers and budget allocation.",
            )
        )

    eq_findings = evaluate_equipment_requirements(
        tender_summary.equipment_requirements, contractor_profile, all_segments
    )
    pers_findings = evaluate_personnel_requirements(
        tender_summary.personnel_requirements, contractor_profile, all_segments
    )
    formula_results: list[FormulaEvaluationResult] = []
    for fspec in tender_summary.formulas:
        if fspec.review_status in {"approved", "modified", "manual"}:
            formula_results.append(
                evaluate_formula_spec(
                    fspec,
                    inputs={},
                    threshold=tender_summary.estimated_budget,
                )
            )

    return ContractorEvaluation(
        contractor_id=contractor_profile.contractor_id,
        contractor_profile=contractor_profile,
        criterion_findings=criterion_findings,
        scope_findings=scope_findings,
        financial_summary=fin_summary,
        boq_comparison=boq_rows,
        formula_results=formula_results,
        equipment_findings=eq_findings,
        personnel_findings=pers_findings,
        risks=risks,
        clarification_questions=list(dict.fromkeys(clarifications)),
        evaluation_status="completed",
        mandatory_criteria_summary=mandatory_summary,
        warnings=list(dict.fromkeys(warnings)),
    )
