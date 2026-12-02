"""Deterministic BOQ item extraction and column/summary-row normalization."""

from __future__ import annotations

import re
from decimal import Decimal

from core.contracts_v2 import ParsedDocument, SourceReference
from core.contracts_v2_eval import BOQItem
from core.financial.calculations import normalize_unit, parse_decimal_amount

_SUMMARY_KEYWORDS = (
    "subtotal",
    "sub-total",
    "sub total",
    "grand total",
    "total amount",
    "total rs",
    "carried forward",
    "brought forward",
    "abstract total",
)

_HEADER_SYNONYMS: dict[str, str] = {
    "item no": "item_number",
    "item no.": "item_number",
    "item": "item_number",
    "sl no": "item_number",
    "sl. no": "item_number",
    "sr no": "item_number",
    "sr. no": "item_number",
    "s.no": "item_number",
    "description": "description",
    "particulars": "description",
    "work description": "description",
    "item description": "description",
    "qty": "quantity",
    "quantity": "quantity",
    "unit": "unit",
    "uom": "unit",
    "units": "unit",
    "estimated rate": "rate",
    "quoted rate": "rate",
    "unit rate": "rate",
    "rate": "rate",
    "amount": "amount",
    "total": "amount",
    "total amount": "amount",
    "quoted amount": "amount",
    "estimated amount": "amount",
}

_ITEM_NUM_PREFIX_RE = re.compile(r"^(?:[A-Z]?\d+(?:\.\d+){0,3}[a-z]?)$", re.IGNORECASE)


def _is_header_segment(parts: list[str]) -> bool:
    """Return True if a row contains BOQ column header labels rather than work data."""
    hits = 0
    for part in parts:
        key = part.strip().lower().rstrip(":")
        if key in _HEADER_SYNONYMS:
            hits += 1
    return hits >= 2


def _parse_labeled_parts(parts: list[str]) -> dict[str, str]:
    """Parse 'Header: Value' cells emitted by Excel/CSV parser into canonical keys."""
    mapped: dict[str, str] = {}
    for part in parts:
        if ":" not in part:
            continue
        label, val = part.split(":", 1)
        canonical = _HEADER_SYNONYMS.get(label.strip().lower().rstrip("."))
        if canonical and val.strip():
            mapped[canonical] = val.strip()
    return mapped


def _looks_like_summary_row(text: str) -> bool:
    """Detect subtotal/grand-total summary rows to prevent double-counting."""
    lowered = text.lower()
    return any(kw in lowered for kw in _SUMMARY_KEYWORDS)


def extract_boq_items_from_documents(
    parsed_docs: list[ParsedDocument],
) -> tuple[list[BOQItem], list[str]]:
    """Extract structured BOQItem records from parsed spreadsheet and PDF table segments."""
    items: list[BOQItem] = []
    warnings: list[str] = []
    counter = 0

    for doc in parsed_docs:
        for seg in doc.text_segments:
            if seg.kind not in {"spreadsheet_row", "table_row"}:
                continue

            parts = [p.strip() for p in seg.text.split("|") if p.strip()]
            if not parts or _is_header_segment(parts):
                continue

            labeled = _parse_labeled_parts(parts)
            is_summary = _looks_like_summary_row(seg.text)

            item_no: str | None = labeled.get("item_number")
            description: str | None = labeled.get("description")
            qty: Decimal | None = parse_decimal_amount(labeled.get("quantity"))
            unit: str | None = normalize_unit(labeled.get("unit")) or labeled.get("unit")
            rate: Decimal | None = parse_decimal_amount(labeled.get("rate"))
            amount: Decimal | None = parse_decimal_amount(labeled.get("amount"))
            needs_review = False
            row_warnings: list[str] = []

            if not labeled:
                # Fallback heuristic for positional table rows without explicit header labels.
                first_tok = parts[0]
                idx_start = 0
                if _ITEM_NUM_PREFIX_RE.match(first_tok):
                    item_no = first_tok
                    idx_start = 1
                remaining = parts[idx_start:]
                if not remaining:
                    continue
                description = remaining[0]
                numeric_vals: list[Decimal] = []
                for cell in remaining[1:]:
                    parsed_num = parse_decimal_amount(cell)
                    if parsed_num is not None:
                        numeric_vals.append(parsed_num)
                    elif unit is None and len(cell) <= 16:
                        unit = normalize_unit(cell) or cell
                if len(numeric_vals) >= 3:
                    qty, rate, amount = numeric_vals[0], numeric_vals[1], numeric_vals[2]
                elif len(numeric_vals) == 2:
                    rate, amount = numeric_vals[0], numeric_vals[1]
                elif len(numeric_vals) == 1:
                    amount = numeric_vals[0]
                if not is_summary and (qty is None and rate is None):
                    needs_review = True
                    row_warnings.append(
                        "Ambiguous BOQ table columns without explicit header labels."
                    )

            if not description:
                description = seg.source.source_text or seg.text

            if any("=" in p for p in parts):
                needs_review = True
                row_warnings.append("Row contains an unresolved spreadsheet formula.")

            counter += 1
            src = SourceReference(
                document_id=seg.source.document_id,
                filename=seg.source.filename,
                page_no=seg.source.page_no,
                sheet_name=seg.source.sheet_name,
                row_start=seg.source.row_start,
                row_end=seg.source.row_end,
                source_text=seg.source.source_text or seg.text,
            )
            items.append(
                BOQItem(
                    boq_item_id=f"boq_{doc.document_id}_{counter}",
                    item_number=item_no,
                    description=description,
                    quantity=qty,
                    unit=unit,
                    estimated_rate=rate,
                    estimated_amount=amount,
                    is_summary_row=is_summary,
                    needs_review=needs_review,
                    warnings=row_warnings,
                    source_references=[src],
                )
            )

    return items, warnings
