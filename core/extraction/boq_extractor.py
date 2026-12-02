"""Generic BOQ extraction, 10-way row classification, and provenance preservation."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from core.contracts_v2 import ParsedDocument, SourceReference
from core.contracts_v2_eval import BOQItem, RowClassification
from core.financial.calculations import normalize_unit, parse_decimal_amount
from core.matching.boq_matcher import extract_critical_specs

_SUBTOTAL_KEYWORDS = (
    "subtotal",
    "sub-total",
    "sub total",
    "carried forward",
    "brought forward",
)
_GRAND_TOTAL_KEYWORDS = (
    "grand total",
    "total in figures",
    "total amount",
    "total rs",
    "abstract total",
    "quoted rate in figures",
    "quoted rate in words",
)
_TAX_ADJ_RE = re.compile(r"^\s*(?:add|less)\s+(?:gst|labour\s+cess|cess|tax)\b", re.IGNORECASE)
_NOTE_RE = re.compile(r"^\s*(?:note\b|notes\b|disclaimer\b|\*{1,3}\s)", re.IGNORECASE)
_ITEM_NUM_PREFIX_RE = re.compile(r"^(?:[A-Z]?\d+(?:\.\d+){0,3}[a-z]?)$", re.IGNORECASE)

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
    "estimated rate": "estimated_rate",
    "quoted rate": "bidder_rate",
    "unit rate": "bidder_rate",
    "rate": "bidder_rate",
    "amount": "amount",
    "total": "amount",
    "total amount": "amount",
    "quoted amount": "amount",
    "estimated amount": "amount",
}


def _slugify(value: str | None) -> str:
    """Create compact filesystem-safe slug for composite BOQ identifiers."""
    if not value:
        return "root"
    cleaned = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return cleaned[:40] or "root"


def _is_header_segment(parts: list[str]) -> bool:
    """Return True if a row contains BOQ column header labels rather than work data."""
    hits = 0
    for part in parts:
        key = part.strip().lower().rstrip(":")
        if key in _HEADER_SYNONYMS:
            hits += 1
    return hits >= 2


def _parse_labeled_parts(parts: list[str]) -> dict[str, str]:
    """Parse 'Header: Value' cells emitted by text/CSV parsers into canonical keys."""
    mapped: dict[str, str] = {}
    for part in parts:
        if ":" not in part:
            continue
        label, val = part.split(":", 1)
        canonical = _HEADER_SYNONYMS.get(label.strip().lower().rstrip("."))
        if canonical and val.strip():
            mapped[canonical] = val.strip()
    return mapped


def _classify_summary_or_note(text: str, unit: str | None) -> RowClassification | None:
    """Classify grand totals, subtotals, tax adjustments, and notes cleanly."""
    lowered = text.lower()
    if any(kw in lowered for kw in _GRAND_TOTAL_KEYWORDS):
        return "grand_total"
    if any(kw in lowered for kw in _SUBTOTAL_KEYWORDS):
        return "subtotal"
    if _TAX_ADJ_RE.search(text) and (not unit or unit.lower() in {"per", "%", "percent"}):
        return "subtotal"
    if _NOTE_RE.search(text):
        return "note"
    return None


def _extract_from_structured_cells(
    cells: list[dict[str, Any]],
    doc_role: str | None,
) -> tuple[
    str | None,
    str | None,
    Decimal | None,
    str | None,
    Decimal | None,
    Decimal | None,
    str | None,
    str | None,
    bool,
    bool,
    dict[str, Any] | None,
    list[str],
    bool,
]:
    """Extract typed BOQ fields from structured cell records keeping blank vs zero distinct."""
    by_role: dict[str, dict[str, Any]] = {}
    for cell in cells:
        role = str(cell.get("header_role") or "unmapped")
        if role != "unmapped" and role not in by_role:
            by_role[role] = cell

    desc_cell = by_role.get("description")
    item_no_cell = by_role.get("item_number")
    qty_cell = by_role.get("quantity")
    unit_cell = by_role.get("unit")
    bid_rate_cell = by_role.get("bidder_rate")
    est_rate_cell = by_role.get("estimated_rate")
    amt_cell = by_role.get("amount") or by_role.get("amount_with_tax")
    words_cell = by_role.get("amount_in_words")

    item_no = str(item_no_cell["display"]).strip() if item_no_cell else None
    desc = str(desc_cell["display"]).strip() if desc_cell else None
    qty = parse_decimal_amount(qty_cell["display"]) if qty_cell else None
    raw_unit = str(unit_cell["display"]).strip() if unit_cell else None
    unit = normalize_unit(raw_unit) or raw_unit

    rate: Decimal | None = None
    is_blank_rate = False
    is_zero_rate = False
    row_warnings: list[str] = []
    needs_review = False

    if bid_rate_cell is not None:
        raw_bid_val = bid_rate_cell.get("raw_value")
        parsed_bid = parse_decimal_amount(bid_rate_cell.get("display"))
        if parsed_bid is not None and isinstance(raw_bid_val, (int, float, Decimal, str)):
            rate = parsed_bid
            if rate == Decimal("0"):
                is_zero_rate = True
        else:
            is_blank_rate = True
    elif est_rate_cell is not None and est_rate_cell.get("display"):
        rate = parse_decimal_amount(est_rate_cell.get("display"))
        if rate is None:
            is_blank_rate = True
        elif rate == Decimal("0"):
            is_zero_rate = True
    else:
        # Employer templates with blank rate cells or absent populated bidder column
        if qty is not None and doc_role in {"employer_template", "contractor_bid"}:
            is_blank_rate = True

    cached_amount = parse_decimal_amount(amt_cell["display"]) if amt_cell else None
    formula_text: str | None = None
    for candidate_c in (amt_cell, bid_rate_cell, est_rate_cell):
        if candidate_c and candidate_c.get("formula_text"):
            formula_text = str(candidate_c["formula_text"])
            break

    amount_words = str(words_cell["display"]).strip() if words_cell else None

    # Preserve submitted/cached line amount verbatim when rate is not blank; never invent zero.
    effective_amount: Decimal | None = None
    if not is_blank_rate and cached_amount is not None:
        effective_amount = cached_amount

    if formula_text and cached_amount is None:
        needs_review = True
        row_warnings.append("Formula cell has no cached value; left unevaluated.")

    if not by_role:
        needs_review = True
        row_warnings.append("Missing recognized header role mappings on spreadsheet row.")

    anchor = desc_cell or item_no_cell or (cells[0] if cells else None)
    return (
        item_no,
        desc,
        qty,
        unit,
        rate,
        effective_amount,
        formula_text,
        amount_words,
        is_blank_rate,
        is_zero_rate,
        anchor,
        row_warnings,
        needs_review,
    )


def extract_boq_items_from_documents(
    parsed_docs: list[ParsedDocument],
) -> tuple[list[BOQItem], list[str]]:
    """Extract structured BOQItem records with 10-way classification and exact coordinates."""
    items: list[BOQItem] = []
    warnings: list[str] = []
    counter = 0
    has_spreadsheet_boq = any(
        s.kind == "spreadsheet_row" for d in parsed_docs for s in d.text_segments
    )

    for doc in parsed_docs:
        section_by_sheet: dict[str, str] = {}
        work_count = 0
        heading_count = 0
        ambiguous_count = 0

        for seg in doc.text_segments:
            if seg.kind not in {"spreadsheet_row", "table_row"}:
                continue
            if has_spreadsheet_boq and seg.kind == "table_row":
                continue

            row_band = seg.metadata.get("row_band") if isinstance(seg.metadata, dict) else None
            if row_band in {"metadata", "header"}:
                continue

            cells = seg.metadata.get("cells") if isinstance(seg.metadata, dict) else None
            sheet_key = seg.source.sheet_name or "__default__"

            if isinstance(cells, list) and cells:
                (
                    item_no,
                    description,
                    qty,
                    unit,
                    rate,
                    amount,
                    formula_text,
                    amount_words,
                    is_blank_rate,
                    is_zero_rate,
                    anchor,
                    row_warnings,
                    needs_review,
                ) = _extract_from_structured_cells(cells, doc.document_role)

                # Fallback when headers were unmapped (ambiguous multi-numeric table)
                if needs_review and not description:
                    raw_parts = [
                        str(c.get("display") or "").strip() for c in cells if c.get("display")
                    ]
                    if raw_parts:
                        first_tok = raw_parts[0]
                        idx_start = 1 if _ITEM_NUM_PREFIX_RE.match(first_tok) else 0
                        item_no = first_tok if idx_start else None
                        description = (
                            raw_parts[idx_start] if idx_start < len(raw_parts) else raw_parts[0]
                        )
                        row_warnings.append(
                            "Ambiguous BOQ headers; preserved raw cells without guessing "
                            "column roles."
                        )

                cached_amt_raw = next(
                    (
                        parse_decimal_amount(c.get("display"))
                        for c in cells
                        if c.get("header_role") in {"amount", "amount_with_tax"}
                        and c.get("display")
                    ),
                    None,
                )

                # Determine 10-way row classification
                summary_or_note = _classify_summary_or_note(
                    f"{item_no or ''} {description or ''}".strip(), unit
                )
                row_class: RowClassification
                is_summary = False
                if not description and not item_no and qty is None and rate is None:
                    row_class = "blank"
                    continue
                elif summary_or_note is not None:
                    row_class = summary_or_note
                    is_summary = row_class in {"subtotal", "grand_total"}
                elif description and qty is None and unit is None and rate is None:
                    if item_no or len(description) <= 120:
                        row_class = "section_heading"
                        section_by_sheet[sheet_key] = description
                        heading_count += 1
                    else:
                        row_class = "continuation"
                elif needs_review and "Missing recognized header role mappings" in " ".join(
                    row_warnings
                ):
                    row_class = "requires_review"
                    ambiguous_count += 1
                else:
                    row_class = "work_item"
                    work_count += 1

                cur_section = (
                    None
                    if row_class in {"section_heading", "grand_total"}
                    else section_by_sheet.get(sheet_key)
                )
                row_no = seg.source.row_start or (counter + 1)
                composite_id = (
                    f"{doc.document_id}::{sheet_key}::row{row_no}::{_slugify(cur_section)}"
                )
                counter += 1
                src = SourceReference(
                    document_id=seg.source.document_id,
                    filename=seg.source.filename,
                    page_no=seg.source.page_no,
                    sheet_name=seg.source.sheet_name,
                    row_start=seg.source.row_start,
                    row_end=seg.source.row_end,
                    column_letter=(
                        str(anchor["col_letter"])
                        if anchor and anchor.get("col_letter")
                        else seg.source.column_letter
                    ),
                    column_index=(
                        int(anchor["col_idx"])
                        if anchor and anchor.get("col_idx")
                        else seg.source.column_index
                    ),
                    cell_ref=(
                        str(anchor["cell_ref"])
                        if anchor and anchor.get("cell_ref")
                        else seg.source.cell_ref
                    ),
                    header_role=(
                        str(anchor["header_role"])
                        if anchor and anchor.get("header_role") not in {None, "unmapped"}
                        else seg.source.header_role
                    ),
                    source_text=seg.source.source_text or seg.text,
                )
                specs = (
                    extract_critical_specs(description or "") if row_class == "work_item" else {}
                )
                items.append(
                    BOQItem(
                        boq_item_id=f"boq_{doc.document_id}_{counter}",
                        composite_item_id=composite_id,
                        item_number=item_no,
                        description=description or seg.text,
                        quantity=qty,
                        unit=unit,
                        estimated_rate=rate,
                        estimated_amount=amount,
                        cached_amount=cached_amt_raw,
                        amount_in_words=amount_words,
                        formula_text=formula_text,
                        section_title=cur_section,
                        section_path=cur_section,
                        row_classification=row_class,
                        is_blank_rate=is_blank_rate,
                        is_zero_rate=is_zero_rate,
                        extracted_specs=specs,
                        is_summary_row=is_summary,
                        needs_review=needs_review,
                        warnings=row_warnings,
                        source_references=[src],
                    )
                )
                continue

            # Legacy / CSV / PDF table_row fallback path
            parts = [p.strip() for p in seg.text.split("|") if p.strip()]
            if not parts or _is_header_segment(parts):
                continue

            labeled = _parse_labeled_parts(parts)
            summary_cls = _classify_summary_or_note(seg.text, None)
            is_summary = summary_cls in {"subtotal", "grand_total"}

            item_no = labeled.get("item_number")
            description = labeled.get("description")
            qty = parse_decimal_amount(labeled.get("quantity"))
            unit = normalize_unit(labeled.get("unit")) or labeled.get("unit")
            rate = parse_decimal_amount(labeled.get("bidder_rate") or labeled.get("estimated_rate"))
            amount = parse_decimal_amount(labeled.get("amount"))
            needs_review = False
            row_warnings = []

            if not labeled:
                first_tok = parts[0]
                idx_start = 1 if _ITEM_NUM_PREFIX_RE.match(first_tok) else 0
                item_no = first_tok if idx_start else None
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

            row_class_fb: RowClassification = (
                summary_cls
                if summary_cls is not None
                else (
                    "requires_review"
                    if needs_review and qty is None and rate is None
                    else "work_item"
                )
            )
            if row_class_fb == "work_item":
                work_count += 1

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
                    composite_item_id=(
                        f"{doc.document_id}::{sheet_key}::row{seg.source.row_start or counter}"
                    ),
                    item_number=item_no,
                    description=description,
                    quantity=qty,
                    unit=unit,
                    estimated_rate=rate,
                    estimated_amount=amount,
                    row_classification=row_class_fb,
                    is_zero_rate=(rate == Decimal("0")),
                    is_blank_rate=(rate is None and qty is not None),
                    extracted_specs=extract_critical_specs(description),
                    is_summary_row=is_summary,
                    needs_review=needs_review,
                    warnings=row_warnings,
                    source_references=[src],
                )
            )

        if doc.workbook_summary is not None:
            doc.workbook_summary.work_item_count = work_count
            doc.workbook_summary.section_heading_count = heading_count
            doc.workbook_summary.ambiguous_row_count = ambiguous_count

    return items, warnings
