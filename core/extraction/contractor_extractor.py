"""Independent per-contractor evidence extraction using chunked LLM + BOQ parsing."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field

from core.contracts_v2 import ParsedDocument, SourceReference
from core.contracts_v2_eval import ContractorProfile, TaxInclusion
from core.extraction.boq_extractor import extract_boq_items_from_documents
from core.extraction.evidence import validate_source_references
from core.financial.normalization import ground_monetary_field
from core.llm.base import LLMClient, load_prompt
from core.parsing.chunking import build_context_chunks


class _ContractorChunkExtraction(BaseModel):
    """Structured LLM extraction output for one chunk of contractor documents."""

    quoted_amount: str | float | None = None
    currency: str | None = None
    tax_amount: str | float | None = None
    tax_inclusion: TaxInclusion = "unavailable"
    discount_amount: str | float | None = None
    additional_charges: str | float | None = None
    years_of_experience: float | None = None
    annual_turnover: str | float | None = None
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
    field_evidence: dict[str, list[SourceReference]] = Field(default_factory=dict)
    source_references: list[SourceReference] = Field(default_factory=list)


def _extend_unique(target: list[str], additions: list[str]) -> None:
    """Append stripped non-empty items while preserving order and uniqueness."""
    seen = {item.lower() for item in target}
    for raw in additions:
        cleaned = raw.strip()
        if cleaned and cleaned.lower() not in seen:
            target.append(cleaned)
            seen.add(cleaned.lower())


def extract_contractor_profile(
    *,
    contractor_id: str,
    contractor_name: str,
    parsed_docs: list[ParsedDocument],
    llm_client: LLMClient,
    model: str,
    default_currency: str = "INR",
    context_size: int = 8192,
) -> ContractorProfile:
    """Extract a grounded ContractorProfile from one contractor's parsed documents."""
    system_prompt, prompt_version = load_prompt("contractor_extract_v2.md")
    warnings: list[str] = []

    for doc in parsed_docs:
        if doc.processing_status in {"failed", "needs_ocr"}:
            warnings.append(
                f"Document '{doc.document_id}' has status '{doc.processing_status}'; "
                "contractor evaluation may be incomplete."
            )

    boq_items, boq_warnings = extract_boq_items_from_documents(parsed_docs)
    warnings.extend(boq_warnings)

    # Exclude bulk BOQ work-item/heading spreadsheet rows from LLM prompts (already parsed
    # deterministically above), while keeping metadata banners, totals, notes, and non-BOQ sheets.
    llm_docs: list[ParsedDocument] = []
    for doc in parsed_docs:
        kept_segs = []
        for seg in doc.text_segments:
            if seg.kind != "spreadsheet_row":
                kept_segs.append(seg)
                continue
            meta = seg.metadata if isinstance(seg.metadata, dict) else {}
            row_band = str(meta.get("row_band", "")).lower()
            row_cls = str(meta.get("row_classification", "")).lower()
            sheet_l = str(seg.source.sheet_name or "").lower()
            if (
                row_band == "metadata"
                or row_cls in {"metadata", "grand_total", "subtotal", "note"}
                or any(k in sheet_l for k in ("summary", "equip", "plant", "person", "staff"))
            ):
                kept_segs.append(seg)
        if kept_segs:
            llm_docs.append(doc.model_copy(update={"text_segments": kept_segs}))

    plan = build_context_chunks(llm_docs, context_size=context_size, max_chunk_chars=3200)
    warnings.extend(plan.warnings)

    profile = ContractorProfile(
        contractor_id=contractor_id,
        contractor_name=contractor_name,
        currency=default_currency,
        boq_items=boq_items,
        warnings=warnings,
    )

    if not plan.chunks:
        profile.warnings.append(
            f"No usable text segments were extracted for contractor '{contractor_name}'."
        )
        return profile

    processed = [c for c in plan.chunks if c.chunk_id in set(plan.processed_chunk_ids)]
    if len(processed) > 4:
        _signals = (
            "quoted",
            "total amount",
            "turnover",
            "completion",
            "duration",
            "warranty",
            "defect",
            "payment",
            "tax",
            "gst",
            "excluded",
            "similar project",
            "experience",
            "certificate",
            "register",
            "bid security",
        )

        def _score_ctr_chunk(chk: Any) -> int:
            low = chk.text.lower()
            score = sum(2 for kw in _signals if kw in low)
            if any(
                k in chk.filename.lower()
                for k in ("summary", "financial", "commercial", "experience")
            ):
                score += 3
            return score

        ranked_ids = {c.chunk_id for c in sorted(processed, key=_score_ctr_chunk, reverse=True)[:3]}
        skipped = len(processed) - len(ranked_ids)
        processed = [c for c in processed if c.chunk_id in ranked_ids]
        warnings.append(
            f"Prioritized {len(processed)} high-signal contractor chunks "
            f"({skipped} secondary chunks skipped from LLM extraction)."
        )
    for chunk in processed:
        user_prompt = (
            f"Contractor ID: {contractor_id}\n"
            f"Contractor Name (context only, do NOT infer capabilities from name): "
            f"{contractor_name}\n"
            f"Document Chunk ({chunk.filename}):\n{chunk.text}"
        )
        extracted = llm_client.complete_json(
            system=system_prompt,
            user=user_prompt,
            schema=_ContractorChunkExtraction,
            model=model,
            temperature=0.0,
            prompt_version=prompt_version,
            schema_version="contractor_extract_v2",
            content_hash=chunk.content_hash,
            extra_cache_key=f"{contractor_id}:{chunk.chunk_id}",
        )

        valid_refs, ref_warnings = validate_source_references(
            extracted.source_references, parsed_docs
        )
        profile.warnings.extend(ref_warnings)
        profile.source_references.extend(valid_refs)

        fallback_chunk_refs = [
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
        for field_name, field_refs in extracted.field_evidence.items():
            valid_f_refs, f_warnings = validate_source_references(field_refs, parsed_docs)
            profile.warnings.extend(f_warnings)
            if valid_f_refs:
                profile.field_evidence.setdefault(field_name, []).extend(valid_f_refs)

        def _ground_money(
            concept: str,
            raw_val: str | float | None,
            field_key: str,
            *,
            allow_recovery: bool = False,
        ) -> Decimal | None:
            if raw_val is None and not allow_recovery:
                return None
            explicit_field_refs = extracted.field_evidence.get(field_key)
            refs_to_use = (
                profile.field_evidence.get(field_key, [])
                if explicit_field_refs and raw_val is not None
                else fallback_chunk_refs
            )
            grounded = ground_monetary_field(
                concept=concept,  # type: ignore[arg-type]
                raw_model_value=raw_val,
                source_references=refs_to_use,
                parsed_docs=parsed_docs,
                default_currency=profile.currency,
                allow_omission_recovery=allow_recovery,
            )
            profile.warnings.extend(grounded.correction_warnings)
            if grounded.source_references:
                profile.field_evidence.setdefault(field_key, []).extend(grounded.source_references)
            if grounded.value is not None and grounded.value < Decimal("0"):
                return None
            return grounded.value

        if profile.quoted_amount is None:
            profile.quoted_amount = _ground_money(
                "quoted_total",
                extracted.quoted_amount,
                "quoted_amount",
                allow_recovery=True,
            )
        if extracted.currency:
            profile.currency = extracted.currency
        if profile.tax_amount is None and extracted.tax_amount is not None:
            profile.tax_amount = _ground_money("taxes", extracted.tax_amount, "tax_amount")
        if profile.tax_inclusion == "unavailable" and extracted.tax_inclusion != "unavailable":
            profile.tax_inclusion = extracted.tax_inclusion
        elif (
            profile.tax_inclusion != "unavailable"
            and extracted.tax_inclusion != "unavailable"
            and profile.tax_inclusion != extracted.tax_inclusion
        ):
            profile.tax_inclusion = "unclear"
            profile.warnings.append("Conflicting tax inclusion statements across contractor docs.")

        if profile.discount_amount is None and extracted.discount_amount is not None:
            profile.discount_amount = _ground_money(
                "discounts", extracted.discount_amount, "discount_amount"
            )
        if profile.additional_charges is None and extracted.additional_charges is not None:
            profile.additional_charges = _ground_money(
                "additional_charges", extracted.additional_charges, "additional_charges"
            )
        if profile.years_of_experience is None and extracted.years_of_experience is not None:
            profile.years_of_experience = extracted.years_of_experience
        if profile.annual_turnover is None:
            profile.annual_turnover = _ground_money(
                "annual_turnover",
                extracted.annual_turnover,
                "annual_turnover",
                allow_recovery=True,
            )
        if profile.turnover_period is None and extracted.turnover_period:
            profile.turnover_period = extracted.turnover_period
        if profile.proposed_duration is None and extracted.proposed_duration is not None:
            profile.proposed_duration = extracted.proposed_duration
            profile.proposed_duration_unit = extracted.proposed_duration_unit
        if profile.warranty is None and extracted.warranty:
            profile.warranty = extracted.warranty
        if profile.payment_terms is None and extracted.payment_terms:
            profile.payment_terms = extracted.payment_terms

        profile.similar_projects.extend(extracted.similar_projects)
        _extend_unique(profile.supplied_documents, extracted.supplied_documents)
        _extend_unique(profile.proposed_materials, extracted.proposed_materials)
        _extend_unique(profile.equipment_details, extracted.equipment_details)
        _extend_unique(profile.manpower_details, extracted.manpower_details)
        _extend_unique(profile.qualifications, extracted.qualifications)
        _extend_unique(profile.exclusions, extracted.exclusions)
        _extend_unique(profile.commercial_terms, extracted.commercial_terms)

    if profile.quoted_amount is None and profile.boq_items:
        grand_rows = [
            it.estimated_amount or it.cached_amount
            for it in profile.boq_items
            if it.row_classification == "grand_total"
            and (it.estimated_amount or it.cached_amount) is not None
        ]
        if grand_rows:
            val = grand_rows[-1]
            if val is not None and val > Decimal("0"):
                profile.quoted_amount = val
        if profile.quoted_amount is None:
            work_sum = sum(
                (it.estimated_amount or Decimal("0"))
                for it in profile.boq_items
                if it.row_classification == "work_item"
            )
            if work_sum > Decimal("0"):
                profile.quoted_amount = work_sum.quantize(Decimal("0.01"))
                profile.warnings.append(
                    "Derived contractor quoted_amount deterministically from BOQ work items."
                )

    profile.warnings = list(dict.fromkeys(profile.warnings))
    return profile
