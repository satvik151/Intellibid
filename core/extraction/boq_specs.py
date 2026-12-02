"""BOQ technical specification intelligence with preamble deduplication."""

from __future__ import annotations

import hashlib
from typing import Any

from core.contracts_v2 import ParsedDocument
from core.evaluation.spec_evaluator import extract_comparable_specs
from core.extraction.boq_extractor import extract_boq_items_from_documents


def _split_preamble_and_variant(description: str) -> tuple[str, str]:
    """Split repeated long preamble from row-specific trailing specification variant."""
    lines = [ln.strip() for ln in description.splitlines() if ln.strip()]
    if len(lines) >= 2 and len(lines[0]) >= 80:
        return "\n".join(lines[:-1]), lines[-1]
    return description.strip(), ""


def summarize_boq_technical_specs(parsed_docs: list[ParsedDocument]) -> dict[str, Any]:
    """Extract and summarize technical specs across large BOQs without per-row LLM calls."""
    items, _ = extract_boq_items_from_documents(parsed_docs)
    work_items = [i for i in items if i.row_classification == "work_item"]

    preamble_cache: dict[str, dict[str, Any]] = {}
    items_with_specs = 0

    for item in work_items:
        preamble, variant = _split_preamble_and_variant(item.description)
        p_hash = hashlib.sha256(preamble.encode("utf-8")).hexdigest()[:16]
        if p_hash not in preamble_cache:
            preamble_cache[p_hash] = extract_comparable_specs(preamble, for_contractor=False)
        shared_specs = preamble_cache[p_hash]
        variant_specs = extract_comparable_specs(variant, for_contractor=False) if variant else {}
        merged = {
            "shared_preamble_hash": p_hash,
            "shared_standards": shared_specs.get("standards", []),
            "shared_strength_mpa": [
                str(x) for x in shared_specs.get("compressive_strength_mpa", [])
            ],
            "shared_flexural_mpa": [str(x) for x in shared_specs.get("flexural_strength_mpa", [])],
            "variant_dimensions_mm": [
                str(x)
                for x in (
                    variant_specs.get("dimensions_mm") or shared_specs.get("dimensions_mm") or []
                )
            ],
            "critical_specs": item.extracted_specs,
        }
        has_spec = bool(
            merged["shared_standards"]
            or merged["shared_strength_mpa"]
            or merged["shared_flexural_mpa"]
            or merged["variant_dimensions_mm"]
            or item.extracted_specs
        )
        if has_spec:
            items_with_specs += 1
        item.extracted_specs = {**item.extracted_specs, **merged}

    return {
        "work_item_count": len(work_items),
        "unique_preamble_count": len(preamble_cache),
        "items_with_specs_count": items_with_specs,
        "llm_requests_used": 0,
    }
