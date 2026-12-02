"""Chunked tender requirement and criterion extraction with conflict detection."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field

from core.contracts_v2 import ParsedDocument, SourceReference
from core.contracts_v2_eval import (
    ComparisonOperator,
    CriterionCategory,
    CriterionType,
    EvaluationCriterion,
    TenderSummary,
)
from core.extraction.boq_extractor import extract_boq_items_from_documents
from core.extraction.evidence import validate_source_references
from core.extraction.tender_rules import enrich_tender_summary_with_rules
from core.financial.normalization import ground_monetary_field, normalize_monetary_text
from core.llm.base import LLMClient, load_prompt
from core.parsing.chunking import build_context_chunks


class _ExtractedCriterionPayload(BaseModel):
    """LLM schema for a single extracted tender criterion."""

    criterion_id: str | None = None
    category: CriterionCategory = "other"
    title: str
    description: str
    mandatory: bool | None = None
    criterion_type: CriterionType = "text"
    expected_value: str | None = None
    expected_unit: str | None = None
    comparison_operator: ComparisonOperator | None = None
    weight: float | None = None
    evaluation_stage: str | None = None
    source_references: list[SourceReference] = Field(default_factory=list)


class _TenderChunkExtraction(BaseModel):
    """Structured LLM extraction response for a single tender chunk."""

    project_title: str | None = None
    tender_reference: str | None = None
    issuing_authority: str | None = None
    project_description: str | None = None
    project_location: str | None = None
    estimated_budget: str | float | None = None
    currency: str | None = None
    bid_submission_deadline: str | None = None
    completion_duration: float | None = None
    completion_duration_unit: str | None = None
    eligibility_summary: str | None = None
    technical_summary: str | None = None
    commercial_summary: str | None = None
    contractual_summary: str | None = None
    evaluation_method: str | None = None
    criteria: list[_ExtractedCriterionPayload] = Field(default_factory=list)
    source_references: list[SourceReference] = Field(default_factory=list)


def _normalize_key(value: str | None) -> str:
    """Normalize text for duplicate/conflict comparison."""
    if not value:
        return ""
    return " ".join(value.strip().lower().split())


def _merge_text_field(existing: str | None, candidate: str | None) -> str | None:
    """Conservatively combine summary text across chunks without overwriting valid data."""
    if not candidate or not candidate.strip():
        return existing
    cleaned = candidate.strip()
    if not existing:
        return cleaned
    if cleaned.lower() in existing.lower():
        return existing
    return f"{existing}\n{cleaned}"


def extract_tender_summary(
    *,
    parsed_docs: list[ParsedDocument],
    project_title: str,
    project_category: str,
    currency: str,
    llm_client: LLMClient,
    model: str,
    context_size: int = 8192,
    max_chunks: int | None = None,
) -> tuple[TenderSummary, dict[str, Any]]:
    """Extract TenderSummary and dynamic criteria from tender and BOQ documents only."""
    # Deduplicate identical uploaded tender documents by content_hash before chunking/rules
    unique_docs: list[ParsedDocument] = []
    seen_hashes: set[str] = set()
    for doc in parsed_docs:
        key = f"{doc.content_hash}:{doc.document_role or ''}"
        if doc.content_hash and key in seen_hashes:
            continue
        if doc.content_hash:
            seen_hashes.add(key)
        unique_docs.append(doc)
    parsed_docs = unique_docs

    # BOQ spreadsheet rows are extracted deterministically via extract_boq_items_from_documents;
    # keep only narrative/PDF text and workbook metadata banners for LLM criterion extraction.
    llm_docs: list[ParsedDocument] = []
    for doc in parsed_docs:
        kept_segs = [
            seg
            for seg in doc.text_segments
            if seg.kind != "spreadsheet_row"
            or (isinstance(seg.metadata, dict) and seg.metadata.get("row_band") == "metadata")
        ]
        if kept_segs:
            llm_docs.append(doc.model_copy(update={"text_segments": kept_segs}))

    system_prompt, prompt_version = load_prompt("tender_extract_v2.md")
    plan = build_context_chunks(
        llm_docs,
        context_size=context_size,
        max_chunks=max_chunks,
        max_chunk_chars=2400,
    )

    warnings: list[str] = list(plan.warnings)
    for doc in parsed_docs:
        if doc.processing_status in {"failed", "needs_ocr"}:
            warnings.append(
                f"Tender document '{doc.document_id}' has status '{doc.processing_status}'; "
                "extraction may be incomplete."
            )

    summary_fields: dict[str, Any] = {
        "project_title": project_title,
        "tender_reference": None,
        "issuing_authority": None,
        "project_category": project_category,
        "project_description": None,
        "project_location": None,
        "estimated_budget": None,
        "currency": currency,
        "bid_submission_deadline": None,
        "completion_duration": None,
        "completion_duration_unit": None,
        "eligibility_summary": None,
        "technical_summary": None,
        "commercial_summary": None,
        "contractual_summary": None,
        "evaluation_method": None,
    }
    raw_criteria: list[EvaluationCriterion] = []
    summary_refs: list[SourceReference] = []

    processed_chunks = [c for c in plan.chunks if c.chunk_id in set(plan.processed_chunk_ids)]
    if max_chunks is None and len(processed_chunks) > 6:
        _signals = (
            "notice inviting",
            "estimated cost",
            "earnest money",
            "turnover",
            "bid capacity",
            "similar work",
            "completion period",
            "time for completion",
            "qualification",
            "evaluation criteria",
            "submission",
            "technical specification",
            "two bid",
        )

        def _chunk_score(chk: Any) -> tuple[int, int]:
            low = chk.text.lower()
            hits = sum(2 if kw in low else 0 for kw in _signals)
            if "........" in low:
                hits -= 4
            # Slight bonus for early NIT/ITB pages
            early = 1 if chk.page_numbers and min(chk.page_numbers) <= 35 else 0
            return (hits + early, -(min(chk.page_numbers) if chk.page_numbers else 999))

        ranked = sorted(processed_chunks, key=_chunk_score, reverse=True)[:3]
        ranked_ids = {c.chunk_id for c in ranked}
        skipped_count = len(processed_chunks) - len(ranked)
        processed_chunks = [c for c in processed_chunks if c.chunk_id in ranked_ids]
        warnings.append(
            f"Prioritized {len(processed_chunks)} high-signal tender sections for LLM extraction "
            f"({skipped_count} secondary boilerplate chunks skipped; "
            "deterministic rules scanned all pages)."
        )
    for chunk in processed_chunks:
        user_prompt = (
            f"Project Category (context only, do NOT invent criteria from category): "
            f"{project_category}\n"
            f"Document Chunk ({chunk.filename}):\n{chunk.text}"
        )
        extracted = llm_client.complete_json(
            system=system_prompt,
            user=user_prompt,
            schema=_TenderChunkExtraction,
            model=model,
            temperature=0.0,
            prompt_version=prompt_version,
            schema_version="tender_extract_v2",
            content_hash=chunk.content_hash,
            extra_cache_key=chunk.chunk_id,
        )

        for simple_key in (
            "tender_reference",
            "issuing_authority",
            "project_location",
            "bid_submission_deadline",
            "evaluation_method",
        ):
            val = getattr(extracted, simple_key)
            if val and not summary_fields[simple_key]:
                summary_fields[simple_key] = val.strip()

        if extracted.project_description:
            summary_fields["project_description"] = _merge_text_field(
                summary_fields["project_description"], extracted.project_description
            )

        valid_chunk_refs, ref_warnings = validate_source_references(
            extracted.source_references, parsed_docs
        )
        warnings.extend(ref_warnings)
        summary_refs.extend(valid_chunk_refs)

        chunk_segment_refs = [
            SourceReference(
                document_id=s.source.document_id,
                filename=s.source.filename,
                page_no=s.source.page_no,
                sheet_name=s.source.sheet_name,
                row_start=s.source.row_start,
                row_end=s.source.row_end,
                source_text=s.text,
            )
            for s in chunk.segments
        ]
        if summary_fields["estimated_budget"] is None:
            if extracted.estimated_budget is not None:
                budget_refs = valid_chunk_refs or (
                    chunk_segment_refs if not extracted.source_references else []
                )
                grounded_budget = ground_monetary_field(
                    concept="estimated_budget",
                    raw_model_value=extracted.estimated_budget,
                    source_references=budget_refs,
                    parsed_docs=parsed_docs,
                    default_currency=currency,
                )
                warnings.extend(grounded_budget.correction_warnings)
                if grounded_budget.value is not None:
                    summary_fields["estimated_budget"] = grounded_budget.value
                elif not grounded_budget.needs_review:
                    parsed_budget = normalize_monetary_text(
                        str(extracted.estimated_budget), default_currency=currency
                    ).value
                    if parsed_budget is not None:
                        summary_fields["estimated_budget"] = parsed_budget
            else:
                recovered_budget = ground_monetary_field(
                    concept="estimated_budget",
                    raw_model_value=None,
                    source_references=chunk_segment_refs,
                    parsed_docs=parsed_docs,
                    default_currency=currency,
                    allow_omission_recovery=True,
                )
                warnings.extend(recovered_budget.correction_warnings)
                if recovered_budget.value is not None:
                    summary_fields["estimated_budget"] = recovered_budget.value

        if (
            extracted.completion_duration is not None
            and summary_fields["completion_duration"] is None
        ):
            summary_fields["completion_duration"] = extracted.completion_duration
            summary_fields["completion_duration_unit"] = extracted.completion_duration_unit

        for text_key in (
            "eligibility_summary",
            "technical_summary",
            "commercial_summary",
            "contractual_summary",
        ):
            summary_fields[text_key] = _merge_text_field(
                summary_fields[text_key], getattr(extracted, text_key)
            )

        for item in extracted.criteria:
            valid_crit_refs, crit_ref_warnings = validate_source_references(
                item.source_references, parsed_docs
            )
            warnings.extend(crit_ref_warnings)
            crit_id = item.criterion_id or f"crit_{uuid.uuid4().hex[:10]}"
            raw_criteria.append(
                EvaluationCriterion(
                    criterion_id=crit_id,
                    category=item.category,
                    title=item.title.strip(),
                    description=item.description.strip(),
                    mandatory=item.mandatory,
                    criterion_type=item.criterion_type,
                    expected_value=item.expected_value,
                    expected_unit=item.expected_unit,
                    comparison_operator=item.comparison_operator,
                    weight=item.weight,
                    evaluation_stage=item.evaluation_stage,
                    source_references=valid_crit_refs,
                    review_status="draft",
                    user_notes=(
                        "Evidence citation validation removed ungrounded reference(s)."
                        if crit_ref_warnings
                        else None
                    ),
                )
            )

    # Consolidate genuine duplicates while preserving distinct and conflicting obligations.
    consolidated: list[EvaluationCriterion] = []
    seen_exact: dict[tuple[str, str, str], EvaluationCriterion] = {}
    seen_by_title: dict[tuple[str, str], list[EvaluationCriterion]] = {}

    for crit in raw_criteria:
        exact_key = (
            crit.category,
            _normalize_key(crit.title),
            _normalize_key(crit.expected_value),
        )
        if exact_key in seen_exact:
            existing = seen_exact[exact_key]
            existing_keys = {
                (r.document_id, r.page_no, r.sheet_name, r.row_start)
                for r in existing.source_references
            }
            for ref in crit.source_references:
                rk = (ref.document_id, ref.page_no, ref.sheet_name, ref.row_start)
                if rk not in existing_keys:
                    existing.source_references.append(ref)
                    existing_keys.add(rk)
            continue

        seen_exact[exact_key] = crit
        title_key = (crit.category, _normalize_key(crit.title))
        prior_same_title = seen_by_title.get(title_key, [])
        if prior_same_title:
            for prev in prior_same_title:
                if _normalize_key(prev.expected_value) != _normalize_key(crit.expected_value) or (
                    prev.mandatory != crit.mandatory
                ):
                    warnings.append(
                        f"Conflicting tender requirements detected for '{crit.title}': "
                        f"'{prev.expected_value or prev.description}' vs "
                        f"'{crit.expected_value or crit.description}'. Human review required."
                    )
                    note = "Conflicting requirement detected across tender sections."
                    prev.user_notes = (
                        f"{prev.user_notes} {note}".strip() if prev.user_notes else note
                    )
                    crit.user_notes = (
                        f"{crit.user_notes} {note}".strip() if crit.user_notes else note
                    )
        seen_by_title.setdefault(title_key, []).append(crit)
        consolidated.append(crit)

    boq_items, boq_warnings = extract_boq_items_from_documents(parsed_docs)
    warnings.extend(boq_warnings)

    tender_summary = TenderSummary(
        **summary_fields,
        criteria=consolidated,
        boq_items=boq_items,
        warnings=list(dict.fromkeys(warnings)),
        source_references=summary_refs,
        review_status="draft",
    )
    tender_summary = enrich_tender_summary_with_rules(tender_summary, parsed_docs)
    if tender_summary.estimated_budget is None and boq_items:
        work_sum = sum(
            (it.estimated_amount or Decimal("0"))
            for it in boq_items
            if it.row_classification == "work_item"
        )
        if work_sum > Decimal("0"):
            tender_summary.estimated_budget = work_sum.quantize(Decimal("0.01"))
            tender_summary.warnings.append(
                "Derived tender estimated_budget deterministically from Employer BOQ items."
            )
    metadata = {
        "prompt_version": prompt_version,
        "model": model,
        "processed_chunks": len(plan.processed_chunk_ids),
        "unprocessed_chunks": len(plan.unprocessed_chunk_ids),
        "metrics": llm_client.metrics.model_dump(mode="json"),
    }
    return tender_summary, metadata
