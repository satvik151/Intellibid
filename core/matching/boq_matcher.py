"""Deterministic BOQ item matching with unit compatibility and ambiguity flags."""

from __future__ import annotations

import re

from core.contracts_v2_eval import BOQComparisonRow, BOQItem
from core.financial.calculations import (
    are_units_compatible,
    check_line_amount,
    compute_quantity_deviation,
    compute_rate_deviation,
    normalize_unit,
)

_WORD_RE = re.compile(r"[a-z0-9]+")


def _normalize_item_number(value: str | None) -> str | None:
    """Normalize BOQ item numbers (e.g. '1.01.' -> '1.01')."""
    if not value:
        return None
    cleaned = value.strip().lower().rstrip(".")
    return cleaned or None


def _token_jaccard(text_a: str, text_b: str) -> float:
    """Compute simple token Jaccard overlap for normalized descriptions."""
    tokens_a = set(_WORD_RE.findall(text_a.lower()))
    tokens_b = set(_WORD_RE.findall(text_b.lower()))
    if not tokens_a or not tokens_b:
        return 0.0
    return len(tokens_a & tokens_b) / len(tokens_a | tokens_b)


def match_boq_items(
    tender_items: list[BOQItem],
    contractor_items: list[BOQItem],
    *,
    description_threshold: float = 0.45,
) -> list[BOQComparisonRow]:
    """Match contractor BOQ items against tender BOQ items deterministically."""
    work_tender = [item for item in tender_items if not item.is_summary_row]
    work_contractor = [item for item in contractor_items if not item.is_summary_row]

    used_contractor_ids: set[str] = set()
    rows: list[BOQComparisonRow] = []

    for t_item in work_tender:
        t_num = _normalize_item_number(t_item.item_number)
        matched: BOQItem | None = None
        method = "unmatched"
        flags: list[str] = list(t_item.warnings)
        needs_review = t_item.needs_review

        # 1. Exact item-number match first.
        if t_num:
            num_candidates = [
                c
                for c in work_contractor
                if c.boq_item_id not in used_contractor_ids
                and _normalize_item_number(c.item_number) == t_num
            ]
            if len(num_candidates) == 1:
                matched = num_candidates[0]
                method = "item_number"
            elif len(num_candidates) > 1:
                matched = num_candidates[0]
                method = "item_number"
                flags.append("AMBIGUOUS_MATCH")
                needs_review = True

        # 2. Normalized description fallback if no item-number match.
        if matched is None:
            scored: list[tuple[float, BOQItem]] = []
            for c in work_contractor:
                if c.boq_item_id in used_contractor_ids:
                    continue
                score = _token_jaccard(t_item.description, c.description)
                if score >= description_threshold:
                    scored.append((score, c))
            scored.sort(key=lambda pair: pair[0], reverse=True)
            if scored:
                matched = scored[0][1]
                method = "normalized_description"
                if len(scored) > 1 and (scored[0][0] - scored[1][0]) < 0.08:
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
                    flags=flags,
                    needs_review=True,
                    evidence=list(t_item.source_references),
                )
            )
            continue

        used_contractor_ids.add(matched.boq_item_id)
        compatible_units = are_units_compatible(t_item.unit, matched.unit)
        if t_item.unit and matched.unit and not compatible_units:
            flags.append("INCOMPATIBLE_UNITS")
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
                flags=flags,
                needs_review=needs_review,
                evidence=evidence,
            )
        )

    return rows
