"""Specification-aware BOQ item matching protecting critical dimensions and grades."""

from __future__ import annotations

import re
from collections import Counter

import numpy as np

from core.contracts_v2_eval import BOQComparisonRow, BOQItem
from core.financial.calculations import (
    are_units_compatible,
    check_line_amount,
    compute_quantity_deviation,
    compute_rate_deviation,
    normalize_unit,
)
from core.matching.embeddings import EmbedderProtocol

_WORD_RE = re.compile(r"[a-z0-9]+")
_GRADE_RE = re.compile(r"\b(M\d{2,3}|Fe\s?\d{3}[A-Z]?|C\d{2}/\d{2}|OPC\s?\d{2})\b", re.IGNORECASE)
_DIM_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(mm|cm|inch|in)\b", re.IGNORECASE)
_RATING_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(kv|kva|kw|mw|hp|amp|cum/hr|tph)\b",
    re.IGNORECASE,
)


def _normalize_item_number(value: str | None) -> str | None:
    """Normalize BOQ item numbers (e.g. '1.01.' -> '1.01')."""
    if not value:
        return None
    cleaned = value.strip().lower().rstrip(".")
    return cleaned or None


def _normalize_description(value: str) -> str:
    return " ".join(value.strip().lower().split())


def _token_jaccard(text_a: str, text_b: str) -> float:
    """Compute token Jaccard overlap for normalized descriptions."""
    tokens_a = set(_WORD_RE.findall(text_a.lower()))
    tokens_b = set(_WORD_RE.findall(text_b.lower()))
    if not tokens_a or not tokens_b:
        return 0.0
    return len(tokens_a & tokens_b) / len(tokens_a | tokens_b)


def extract_critical_specs(description: str) -> dict[str, set[str]]:
    """Extract critical engineering dimensions, material grades, and capacity ratings."""
    grades = {m.upper().replace(" ", "") for m in _GRADE_RE.findall(description)}
    dims = {f"{num}{unit.lower()}" for num, unit in _DIM_RE.findall(description)}
    ratings = {f"{num}{unit.lower()}" for num, unit in _RATING_RE.findall(description)}
    return {
        "grades": grades,
        "dimensions": dims,
        "ratings": ratings,
    }


def check_specs_compatible(
    spec_a: dict[str, set[str]],
    spec_b: dict[str, set[str]],
) -> tuple[bool, list[str]]:
    """Return (False, reasons) if both items specify conflicting grades/dimensions/ratings."""
    reasons: list[str] = []
    for category in ("grades", "dimensions", "ratings"):
        vals_a = spec_a.get(category, set())
        vals_b = spec_b.get(category, set())
        if vals_a and vals_b and vals_a != vals_b:
            reasons.append(f"{category} mismatch ({sorted(vals_a)} vs {sorted(vals_b)})")
    return len(reasons) == 0, reasons


def match_boq_items(
    tender_items: list[BOQItem],
    contractor_items: list[BOQItem],
    *,
    description_threshold: float = 0.45,
    embedder: EmbedderProtocol | None = None,
    semantic_threshold: float = 0.65,
    approved_deemed_included: bool = False,
) -> list[BOQComparisonRow]:
    """Match contractor BOQ items against tender BOQ items with specification awareness."""
    work_tender = [
        item
        for item in tender_items
        if not item.is_summary_row and item.row_classification == "work_item"
    ]
    work_contractor = [
        item
        for item in contractor_items
        if not item.is_summary_row and item.row_classification == "work_item"
    ]

    tender_num_counts = Counter(
        _normalize_item_number(item.item_number)
        for item in work_tender
        if _normalize_item_number(item.item_number) is not None
    )
    tender_desc_counts = Counter(_normalize_description(item.description) for item in work_tender)

    tender_specs = {i.boq_item_id: extract_critical_specs(i.description) for i in work_tender}
    contractor_specs = {
        c.boq_item_id: extract_critical_specs(c.description) for c in work_contractor
    }

    # Precompute contractor item embeddings once if embedder provided.
    contractor_vecs: np.ndarray | None = None
    tender_vecs: np.ndarray | None = None
    if embedder is not None and work_tender and work_contractor:
        tender_vecs = embedder.embed_texts([t.description for t in work_tender])
        contractor_vecs = embedder.embed_texts([c.description for c in work_contractor])

    used_contractor_ids: set[str] = set()
    rows: list[BOQComparisonRow] = []

    for t_idx, t_item in enumerate(work_tender):
        t_num = _normalize_item_number(t_item.item_number)
        t_desc_norm = _normalize_description(t_item.description)
        matched: BOQItem | None = None
        method = "unmatched"
        flags: list[str] = list(t_item.warnings)
        needs_review = t_item.needs_review

        if t_num and tender_num_counts[t_num] > 1:
            flags.append("DUPLICATE_ITEM_NUMBER")
            needs_review = True
        if tender_desc_counts[t_desc_norm] > 1:
            flags.append("REPEATED_DESCRIPTION")
            needs_review = True

        # 1. Exact item-number match (still checks specification compatibility!).
        if t_num:
            num_candidates = [
                c
                for c in work_contractor
                if c.boq_item_id not in used_contractor_ids
                and _normalize_item_number(c.item_number) == t_num
            ]
            if num_candidates:
                matched = num_candidates[0]
                method = "item_number"
                if len(num_candidates) > 1:
                    flags.append("AMBIGUOUS_MATCH")
                    needs_review = True
                specs_ok, _ = check_specs_compatible(
                    tender_specs[t_item.boq_item_id],
                    contractor_specs[matched.boq_item_id],
                )
                if not specs_ok:
                    flags.append("SPECIFICATION_MISMATCH")
                    needs_review = True

        # 2. Exact normalized description match (with spec check).
        if matched is None:
            exact_desc_cands = [
                c
                for c in work_contractor
                if c.boq_item_id not in used_contractor_ids
                and _normalize_description(c.description) == t_desc_norm
            ]
            if exact_desc_cands:
                matched = exact_desc_cands[0]
                method = "exact_description"

        # 3. Specification-compatible normalized description / semantic match.
        if matched is None:
            scored: list[tuple[float, str, BOQItem]] = []
            for c_idx, c in enumerate(work_contractor):
                if c.boq_item_id in used_contractor_ids:
                    continue
                specs_ok, _ = check_specs_compatible(
                    tender_specs[t_item.boq_item_id],
                    contractor_specs[c.boq_item_id],
                )
                if not specs_ok:
                    # Critical dimensions/grades differ: never falsely merge!
                    continue

                jac = _token_jaccard(t_item.description, c.description)
                sem = 0.0
                if tender_vecs is not None and contractor_vecs is not None:
                    sem = float(np.dot(tender_vecs[t_idx], contractor_vecs[c_idx]))

                if jac >= description_threshold:
                    scored.append((jac, "normalized_description", c))
                elif embedder is not None and sem >= semantic_threshold:
                    scored.append((sem, "semantic_spec_compatible", c))

            scored.sort(key=lambda item: item[0], reverse=True)
            if scored:
                matched = scored[0][2]
                method = scored[0][1]
                if len(scored) > 1 and (scored[0][0] - scored[1][0]) < 0.06:
                    flags.append("AMBIGUOUS_MATCH")
                    needs_review = True

        if matched is None:
            flags.append("MISSING_BOQ_ITEM")
            rows.append(
                BOQComparisonRow(
                    tender_boq_item_id=t_item.boq_item_id,
                    item_number=t_item.item_number,
                    description=t_item.description,
                    tender_quantity=t_item.quantity,
                    tender_unit=normalize_unit(t_item.unit) or t_item.unit,
                    estimated_rate=t_item.estimated_rate,
                    estimated_amount=t_item.estimated_amount,
                    matching_method="unmatched",
                    flags=list(dict.fromkeys(flags)),
                    needs_review=True,
                    evidence=list(t_item.source_references),
                )
            )
            continue

        used_contractor_ids.add(matched.boq_item_id)
        if _token_jaccard(t_item.description, matched.description) < 0.45:
            flags.append("MODIFIED_DESCRIPTION")
            needs_review = True
        compatible_units = are_units_compatible(t_item.unit, matched.unit)
        if t_item.unit and matched.unit and not compatible_units:
            flags.append("INCOMPATIBLE_UNITS")
            needs_review = True

        if matched.is_blank_rate and matched.estimated_rate is None and not matched.is_zero_rate:
            if approved_deemed_included:
                flags.append("DEEMED_INCLUDED")
            else:
                flags.append("BLANK_RATE_REQUIRES_CLARIFICATION")
                needs_review = True

        computed_amt, arith_diff, is_arith_disc = check_line_amount(
            matched.quantity, matched.estimated_rate, matched.estimated_amount
        )
        if is_arith_disc:
            flags.append("ARITHMETIC_DISCREPANCY")
            needs_review = True

        rate_diff, rate_pct = (
            compute_rate_deviation(matched.estimated_rate, t_item.estimated_rate)
            if compatible_units or (t_item.unit is None or matched.unit is None)
            else (None, None)
        )
        qty_diff = compute_quantity_deviation(matched.quantity, t_item.quantity, compatible_units)
        if qty_diff is not None and qty_diff != 0:
            flags.append("QUANTITY_MISMATCH")

        evidence = list(t_item.source_references) + list(matched.source_references)
        rows.append(
            BOQComparisonRow(
                tender_boq_item_id=t_item.boq_item_id,
                item_number=t_item.item_number,
                description=t_item.description,
                tender_quantity=t_item.quantity,
                tender_unit=normalize_unit(t_item.unit) or t_item.unit,
                estimated_rate=t_item.estimated_rate,
                estimated_amount=t_item.estimated_amount,
                contractor_boq_item_id=matched.boq_item_id,
                contractor_quantity=matched.quantity,
                contractor_unit=normalize_unit(matched.unit) or matched.unit,
                contractor_rate=matched.estimated_rate,
                submitted_amount=matched.estimated_amount,
                computed_amount=computed_amt,
                arithmetic_discrepancy=arith_diff,
                rate_difference=rate_diff,
                rate_difference_percent=rate_pct,
                quantity_difference=qty_diff,
                matching_method=method,
                flags=list(dict.fromkeys(flags)),
                needs_review=needs_review,
                evidence=evidence,
            )
        )

    return rows
