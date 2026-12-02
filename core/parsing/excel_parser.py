"""Spreadsheet (.xls BIFF8 via xlrd, .xlsx OOXML via openpyxl, and .csv) readers."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import openpyxl
import xlrd

from core.contracts_v2 import (
    ParsedDocument,
    ParsedSegment,
    SourceReference,
    SpreadsheetRole,
    WorkbookSummary,
)

EXCEL_PARSER_VERSION = "excel-unified-2.0.0"
CSV_PARSER_VERSION = "csv-stdlib-1.1.0"

_CONTRACT_REF_RE = re.compile(
    r"(?:contract\s*(?:no|number|ref(?:erence)?)|tender\s*(?:ref|no))\s*[:\-]?\s*([A-Z0-9/_-]+)",
    re.IGNORECASE,
)
_BIDDER_LABEL_RE = re.compile(
    r"(?:name\s+of\s+(?:the\s+)?bidder|bidding\s+firm|company\s+name|contractor\s+name)",
    re.IGNORECASE,
)
_COL_INDEX_ROW_RE = re.compile(r"^\d+(?:\.0)?$")

_ROLE_PATTERNS: list[tuple[str, tuple[str, ...]]] = [
    ("item_number", ("sl. no", "sl no", "sr. no", "sr no", "s.no", "item no", "serial")),
    (
        "item_code",
        ("item code", "code / make", "sor code", "dsr code"),
    ),
    (
        "description",
        ("item description", "work description", "particulars", "description"),
    ),
    ("quantity", ("quantity", "qty")),
    ("unit", ("units", "unit", "uom")),
    ("estimated_rate", ("estimated rate", "departmental rate", "sor rate")),
    (
        "bidder_rate",
        (
            "basic rate in figures",
            "rate in figures to be entered by the bidder",
            "quoted rate",
            "bidder rate",
            "unit rate",
            "rate",
        ),
    ),
    ("amount_in_words", ("total amount in words", "amount in words", "quoted rate in words")),
    (
        "amount_with_tax",
        ("total amount with taxes", "amount with tax", "gross amount"),
    ),
    (
        "amount",
        (
            "total amount without taxes",
            "quoted amount",
            "estimated amount",
            "total amount",
            "amount",
            "total",
        ),
    ),
]


@dataclass(slots=True)
class _CellData:
    """Normalized spreadsheet cell with raw, display, coordinate, and formula info."""

    col_idx: int  # 1-based
    col_letter: str
    display_value: str
    raw_value: Any
    formula_text: str | None = None
    is_hidden_col: bool = False


@dataclass(slots=True)
class _SheetData:
    """Unified sheet grid extracted cleanly from either XLSX or XLS."""

    name: str
    visibility: str
    nrows: int
    ncols: int
    hidden_cols: set[int] = field(default_factory=set)
    hidden_rows: set[int] = field(default_factory=set)
    merged_ranges: list[tuple[int, int, int, int]] = field(default_factory=list)
    rows: dict[int, list[_CellData]] = field(default_factory=dict)  # 1-based row_idx -> cells


def _col_letter(col_idx_1based: int) -> str:
    """Convert 1-based column index to Excel column letter (e.g. 1->A, 53->BA)."""
    idx = col_idx_1based - 1
    out: list[str] = []
    while idx >= 0:
        out.append(chr(ord("A") + (idx % 26)))
        idx = idx // 26 - 1
    return "".join(reversed(out))


def _format_cell_value(value: Any) -> str:
    """Convert spreadsheet cell values to clean strings preserving numeric accuracy."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return f"{value:g}" if abs(value) >= 1e12 else str(value)
    return " ".join(str(value).split())


def _canonical_header_role(text: str) -> str | None:
    """Map column header text to a canonical BOQ role using ordered specificity rules."""
    cleaned = " ".join(text.lower().replace("\n", " ").split()).strip(" .:")
    if not cleaned:
        return None
    for role, patterns in _ROLE_PATTERNS:
        for pat in patterns:
            if pat == cleaned or (len(pat) >= 4 and pat in cleaned):
                return role
    return None


def _looks_like_header_row(values: list[str]) -> bool:
    """Return True if a row contains at least two recognized BOQ column headers."""
    roles = {_canonical_header_role(v) for v in values if v}
    roles.discard(None)
    return len(roles) >= 2


def _read_xlsx_sheets(
    file_path: Path,
    *,
    max_rows: int,
    max_cells: int,
    warnings: list[str],
) -> tuple[list[_SheetData], str]:
    """Read an OOXML .xlsx workbook into unified _SheetData records without running macros."""
    wb_values = openpyxl.load_workbook(file_path, data_only=True, read_only=False)
    wb_formulas = openpyxl.load_workbook(file_path, data_only=False, read_only=False)
    sheets: list[_SheetData] = []
    total_cells_read = 0

    try:
        for name in wb_values.sheetnames:
            ws_val = wb_values[name]
            ws_frm = wb_formulas[name]
            nrows = min(ws_val.max_row or 0, max_rows)
            ncols = ws_val.max_column or 0
            if (ws_val.max_row or 0) > max_rows:
                warnings.append(
                    f"Sheet '{name}' exceeds row limit {max_rows}; truncated to {max_rows} rows."
                )

            hidden_cols: set[int] = set()
            for col_let, dim in ws_val.column_dimensions.items():
                if getattr(dim, "hidden", False):
                    try:
                        c_idx = openpyxl.utils.column_index_from_string(col_let)
                        min_c = getattr(dim, "min", c_idx) or c_idx
                        max_c = getattr(dim, "max", c_idx) or c_idx
                        for idx in range(int(min_c), int(max_c) + 1):
                            hidden_cols.add(idx)
                    except Exception:
                        pass

            hidden_rows = {
                int(r_idx)
                for r_idx, r_dim in ws_val.row_dimensions.items()
                if getattr(r_dim, "hidden", False)
            }
            merged_non_origin: set[tuple[int, int]] = set()
            merged_ranges: list[tuple[int, int, int, int]] = []
            for mr in ws_val.merged_cells.ranges:
                merged_ranges.append((mr.min_row, mr.max_row, mr.min_col, mr.max_col))
                for r in range(mr.min_row, mr.max_row + 1):
                    for c in range(mr.min_col, mr.max_col + 1):
                        if not (r == mr.min_row and c == mr.min_col):
                            merged_non_origin.add((r, c))

            rows_map: dict[int, list[_CellData]] = {}
            for r_idx in range(1, nrows + 1):
                if total_cells_read >= max_cells:
                    warnings.append(f"Workbook cell limit ({max_cells}) reached in sheet '{name}'.")
                    break
                row_cells: list[_CellData] = []
                any_val = False
                for c_idx in range(1, ncols + 1):
                    total_cells_read += 1
                    if (r_idx, c_idx) in merged_non_origin:
                        continue
                    cached_val = ws_val.cell(row=r_idx, column=c_idx).value
                    raw_expr = ws_frm.cell(row=r_idx, column=c_idx).value
                    formula_text: str | None = None
                    if isinstance(raw_expr, str) and raw_expr.startswith("="):
                        formula_text = raw_expr
                        if cached_val is None:
                            coord = f"{_col_letter(c_idx)}{r_idx}"
                            warnings.append(
                                f"Sheet '{name}' cell {coord} contains formula '{raw_expr}' "
                                "without cached value; parser does not evaluate formulas."
                            )
                    disp = _format_cell_value(cached_val)
                    if disp or formula_text:
                        any_val = True
                        row_cells.append(
                            _CellData(
                                col_idx=c_idx,
                                col_letter=_col_letter(c_idx),
                                display_value=disp if disp else (formula_text or ""),
                                raw_value=cached_val,
                                formula_text=formula_text,
                                is_hidden_col=c_idx in hidden_cols,
                            )
                        )
                if any_val:
                    rows_map[r_idx] = row_cells

            vis = str(getattr(ws_val, "sheet_state", "visible") or "visible")
            sheets.append(
                _SheetData(
                    name=name,
                    visibility=vis,
                    nrows=nrows,
                    ncols=ncols,
                    hidden_cols=hidden_cols,
                    hidden_rows=hidden_rows,
                    merged_ranges=merged_ranges,
                    rows=rows_map,
                )
            )
    finally:
        wb_values.close()
        wb_formulas.close()

    return sheets, "xlsx_ooxml"


def _read_xls_sheets(
    file_path: Path,
    *,
    max_rows: int,
    max_cells: int,
    warnings: list[str],
) -> tuple[list[_SheetData], str]:
    """Read legacy binary .xls via xlrd (read-only, zero macro execution)."""
    try:
        wb = xlrd.open_workbook(file_path, formatting_info=True)
    except Exception:
        wb = xlrd.open_workbook(file_path, formatting_info=False)

    fmt = f"xls_biff{wb.biff_version}"
    sheets: list[_SheetData] = []
    total_cells_read = 0

    try:
        for name in wb.sheet_names():
            sh = wb.sheet_by_name(name)
            nrows = min(sh.nrows, max_rows)
            ncols = sh.ncols
            if sh.nrows > max_rows:
                warnings.append(
                    f"Sheet '{name}' exceeds row limit {max_rows}; truncated to {max_rows} rows."
                )

            hidden_cols = {
                c + 1
                for c, info in getattr(sh, "colinfo_map", {}).items()
                if getattr(info, "hidden", 0)
            }
            hidden_rows = {
                r + 1
                for r, info in getattr(sh, "rowinfo_map", {}).items()
                if getattr(info, "hidden", 0)
            }
            merged_ranges: list[tuple[int, int, int, int]] = []
            merged_non_origin: set[tuple[int, int]] = set()
            for rlo, rhi, clo, chi in getattr(sh, "merged_cells", []):
                # xlrd uses 0-based [lo, hi) half-open bounds
                merged_ranges.append((rlo + 1, rhi, clo + 1, chi))
                for r in range(rlo + 1, rhi + 1):
                    for c in range(clo + 1, chi + 1):
                        if not (r == rlo + 1 and c == clo + 1):
                            merged_non_origin.add((r, c))

            rows_map: dict[int, list[_CellData]] = {}
            for r0 in range(nrows):
                if total_cells_read >= max_cells:
                    warnings.append(f"Workbook cell limit ({max_cells}) reached in sheet '{name}'.")
                    break
                r_idx = r0 + 1
                row_cells: list[_CellData] = []
                any_val = False
                for c0 in range(ncols):
                    total_cells_read += 1
                    c_idx = c0 + 1
                    if (r_idx, c_idx) in merged_non_origin:
                        continue
                    ctype = sh.cell_type(r0, c0)
                    if ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                        continue
                    raw_val = sh.cell_value(r0, c0)
                    if ctype == xlrd.XL_CELL_BOOLEAN:
                        raw_val = bool(raw_val)
                    disp = _format_cell_value(raw_val)
                    if disp:
                        any_val = True
                        row_cells.append(
                            _CellData(
                                col_idx=c_idx,
                                col_letter=_col_letter(c_idx),
                                display_value=disp,
                                raw_value=raw_val,
                                formula_text=None,
                                is_hidden_col=c_idx in hidden_cols,
                            )
                        )
                if any_val:
                    rows_map[r_idx] = row_cells

            vis_code = getattr(sh, "visibility", 0)
            vis_str = {0: "visible", 1: "hidden", 2: "very_hidden"}.get(vis_code, "visible")
            sheets.append(
                _SheetData(
                    name=name,
                    visibility=vis_str,
                    nrows=nrows,
                    ncols=ncols,
                    hidden_cols=hidden_cols,
                    hidden_rows=hidden_rows,
                    merged_ranges=merged_ranges,
                    rows=rows_map,
                )
            )
    finally:
        wb.release_resources()

    return sheets, fmt


def _is_macro_warning_sheet(sheet: _SheetData) -> bool:
    """Identify macro-disabled notice sheets containing no tabular BOQ data."""
    if len(sheet.rows) > 10:
        return False
    combined = " ".join(c.display_value.lower() for cells in sheet.rows.values() for c in cells)
    return "enable macros" in combined or (sheet.name.lower() == "macros" and len(sheet.rows) <= 3)


def _detect_header_structure(
    sheet: _SheetData,
) -> tuple[list[int], dict[int, tuple[str, str]], int, int]:
    """Detect BOQ header rows, canonical column role mappings, and active col bounds."""
    best_row: int | None = None
    best_score = 0
    best_roles: dict[int, tuple[str, str]] = {}

    sorted_rows = sorted(sheet.rows.keys())
    for r_idx in sorted_rows[:80]:
        cells = sheet.rows[r_idx]
        candidate_roles: dict[int, tuple[str, str]] = {}
        for cell in cells:
            role = _canonical_header_role(cell.display_value)
            if role:
                candidate_roles[cell.col_idx] = (cell.display_value, role)
        distinct_roles = {r for _, r in candidate_roles.values()}
        if len(distinct_roles) >= 2 and len(distinct_roles) > best_score:
            best_score = len(distinct_roles)
            best_row = r_idx
            best_roles = candidate_roles

    if best_row is None:
        max_col = max((c.col_idx for cells in sheet.rows.values() for c in cells), default=1)
        return [], {}, 1, max_col

    header_rows = [best_row]
    # Include immediate multi-row header above/below if stacked labels fill missing columns
    if best_row - 1 in sheet.rows:
        above = sheet.rows[best_row - 1]
        above_roles = {
            c.col_idx: (c.display_value, _canonical_header_role(c.display_value))
            for c in above
            if _canonical_header_role(c.display_value) and c.col_idx not in best_roles
        }
        if above_roles:
            header_rows.insert(0, best_row - 1)
            for c_idx, (lbl, role) in above_roles.items():
                if role:
                    best_roles[c_idx] = (lbl, role)

    if best_row + 1 in sheet.rows:
        below = sheet.rows[best_row + 1]
        # Only treat an adjacent row as a column-index header if all non-empty cells are
        # sequential 1..N integers (e.g., 1, 2, 3, ..., 55).
        vals = [c.display_value for c in below if c.display_value]
        if len(vals) >= 3 and all(_COL_INDEX_ROW_RE.match(v) for v in vals):
            try:
                ints = [int(float(v)) for v in vals]
                if ints == list(range(1, len(ints) + 1)):
                    header_rows.append(best_row + 1)
            except ValueError:
                pass

    # Active BOQ table span = leftmost to rightmost header-row cell (including spacer/total cols)
    header_col_span = [c.col_idx for c in sheet.rows[best_row]]
    for r_h in header_rows:
        header_col_span.extend(c.col_idx for c in sheet.rows[r_h])
    min_col = min(header_col_span) if header_col_span else 1
    max_col = max(header_col_span) if header_col_span else sheet.ncols
    # Ensure unlabeled columns on the header row keep their text header if useful
    for cell in sheet.rows[best_row]:
        if min_col <= cell.col_idx <= max_col and cell.col_idx not in best_roles:
            best_roles[cell.col_idx] = (cell.display_value, "unmapped")

    return header_rows, best_roles, min_col, max_col


def _infer_workbook_role(
    sheets: list[_SheetData],
    col_maps_by_sheet: dict[str, dict[int, tuple[str, str]]],
    header_rows_by_sheet: dict[str, list[int]],
) -> tuple[SpreadsheetRole, bool, str | None]:
    """Infer whether workbook is an employer template, estimated BOQ, contractor bid, etc."""
    contract_ref: str | None = None
    bidder_present = False
    bidder_label_seen = False
    has_recognized_boq = False
    est_rate_pop = 0
    bid_rate_pop = 0
    amount_cells_seen = 0
    amount_cells_zero = 0

    for sh in sheets:
        if _is_macro_warning_sheet(sh):
            continue
        col_map = col_maps_by_sheet.get(sh.name, {})
        h_rows = header_rows_by_sheet.get(sh.name, [])
        first_data_row = (max(h_rows) + 1) if h_rows else 1

        roles_present = {role for _, role in col_map.values()}
        if "description" in roles_present and (
            "quantity" in roles_present
            or "bidder_rate" in roles_present
            or "amount" in roles_present
        ):
            has_recognized_boq = True

        # Inspect metadata rows above headers for contract ref & bidder identity
        for r_idx, cells in sh.rows.items():
            if r_idx >= first_data_row:
                continue
            row_joined = " ".join(c.display_value for c in cells)
            if contract_ref is None:
                m_ref = _CONTRACT_REF_RE.search(row_joined)
                if m_ref:
                    contract_ref = m_ref.group(1).strip()
            if _BIDDER_LABEL_RE.search(row_joined):
                bidder_label_seen = True
                # Look for trailing non-empty value after ':' or in next column cell
                for pos, cell in enumerate(cells):
                    if _BIDDER_LABEL_RE.search(cell.display_value):
                        after_colon = (
                            cell.display_value.split(":", 1)[1].strip()
                            if ":" in cell.display_value
                            else ""
                        )
                        next_vals = [
                            c.display_value.strip()
                            for c in cells[pos + 1 :]
                            if c.display_value.strip() not in {"", ":", "-", "NA"}
                        ]
                        if len(after_colon) >= 2 or any(len(nv) >= 2 for nv in next_vals):
                            bidder_present = True

        # Inspect data rows for populated estimated/bidder rates & all-zero cached totals
        for r_idx, cells in sh.rows.items():
            if r_idx < first_data_row:
                continue
            for cell in cells:
                role = col_map.get(cell.col_idx, ("", ""))[1]
                if role == "estimated_rate" and isinstance(cell.raw_value, (int, float)):
                    est_rate_pop += 1
                elif role == "bidder_rate" and isinstance(cell.raw_value, (int, float)):
                    bid_rate_pop += 1
                elif role == "amount" and isinstance(cell.raw_value, (int, float)):
                    amount_cells_seen += 1
                    if float(cell.raw_value) == 0.0:
                        amount_cells_zero += 1

    if not has_recognized_boq:
        return "unknown", bidder_present, contract_ref

    if bid_rate_pop > 0 and bidder_present:
        return "contractor_bid", bidder_present, contract_ref
    if bid_rate_pop > 0:
        return "contractor_bid", bidder_present, contract_ref
    if bid_rate_pop == 0 and est_rate_pop > 0 and bidder_label_seen and not bidder_present:
        return "employer_estimated", bidder_present, contract_ref
    if bid_rate_pop == 0 and est_rate_pop > 0:
        return "employer_estimated", bidder_present, contract_ref
    if bid_rate_pop == 0 and (
        not bidder_present or (amount_cells_seen > 0 and amount_cells_seen == amount_cells_zero)
    ):
        return "employer_template", bidder_present, contract_ref
    return "unknown", bidder_present, contract_ref


def parse_excel(
    file_path: Path,
    document_id: str,
    filename: str,
    content_hash: str,
    *,
    max_rows: int = 50000,
    max_cells: int = 1000000,
) -> ParsedDocument:
    """Parse .xls or .xlsx generically preserving cell coordinates, roles, and formula limits."""
    warnings: list[str] = []
    segments: list[ParsedSegment] = []
    ext = file_path.suffix.lower()

    try:
        if ext == ".xls":
            sheets, detected_format = _read_xls_sheets(
                file_path, max_rows=max_rows, max_cells=max_cells, warnings=warnings
            )
            formula_note = (
                "xlrd (BIFF8) reads cached cell values only and does not expose legacy .xls "
                "formula strings; formulas are never evaluated."
            )
        else:
            sheets, detected_format = _read_xlsx_sheets(
                file_path, max_rows=max_rows, max_cells=max_cells, warnings=warnings
            )
            formula_note = (
                "openpyxl reads cached cell values alongside formula strings without recalculating "
                "or executing macros."
            )
    except Exception as exc:
        return ParsedDocument(
            document_id=document_id,
            content_hash=content_hash,
            text_segments=[],
            warnings=[f"Invalid or unreadable Excel workbook '{filename}': {exc}"],
            parser_version=EXCEL_PARSER_VERSION,
            processing_status="failed",
        )

    col_maps: dict[str, dict[int, tuple[str, str]]] = {}
    header_rows_map: dict[str, list[int]] = {}
    col_bounds: dict[str, tuple[int, int]] = {}
    visible_sheets: list[str] = []
    hidden_sheets: list[str] = []

    for sh in sheets:
        if sh.visibility == "visible":
            visible_sheets.append(sh.name)
        else:
            hidden_sheets.append(sh.name)
        if _is_macro_warning_sheet(sh):
            warnings.append(
                f"Skipped macro-prompt sheet '{sh.name}'; workbook parsed cleanly without macros."
            )
            continue
        h_rows, c_map, min_c, max_c = _detect_header_structure(sh)
        header_rows_map[sh.name] = h_rows
        col_maps[sh.name] = c_map
        col_bounds[sh.name] = (min_c, max_c)

    doc_role, bidder_present, contract_ref = _infer_workbook_role(sheets, col_maps, header_rows_map)

    segment_counter = 0
    total_rows = 0
    hidden_col_count = 0
    hidden_row_count = 0
    merged_range_count = 0
    ambiguities = 0

    for sh in sheets:
        total_rows += sh.nrows
        hidden_col_count = max(hidden_col_count, len(sh.hidden_cols))
        hidden_row_count += len(sh.hidden_rows)
        merged_range_count += len(sh.merged_ranges)

        if _is_macro_warning_sheet(sh):
            continue

        c_map = col_maps.get(sh.name, {})
        h_rows = set(header_rows_map.get(sh.name, []))
        first_data_row = (max(h_rows) + 1) if h_rows else 1
        min_c, max_c = col_bounds.get(sh.name, (1, sh.ncols))

        for r_idx in sorted(sh.rows.keys()):
            # Bound columns inside detected header span once inside data section
            row_cells = [
                c
                for c in sh.rows[r_idx]
                if (r_idx < first_data_row or (min_c <= c.col_idx <= max_c))
            ]
            if not row_cells:
                continue

            raw_parts = [c.display_value for c in row_cells if c.display_value]
            raw_row_text = " | ".join(raw_parts)

            if r_idx in h_rows:
                row_band = "header"
            elif r_idx < first_data_row:
                row_band = "metadata"
            else:
                row_band = "data"

            labeled_parts: list[str] = []
            cell_records: list[dict[str, Any]] = []
            primary_cell: _CellData | None = None

            for cell in row_cells:
                lbl, role = c_map.get(cell.col_idx, ("", "unmapped"))
                if role == "description" and primary_cell is None:
                    primary_cell = cell
                cell_records.append(
                    {
                        "col_idx": cell.col_idx,
                        "col_letter": cell.col_letter,
                        "cell_ref": f"{cell.col_letter}{r_idx}",
                        "header_label": lbl,
                        "header_role": role,
                        "display": cell.display_value,
                        "raw_value": (
                            cell.raw_value
                            if isinstance(cell.raw_value, (int, float, bool, str))
                            else cell.display_value
                        ),
                        "formula_text": cell.formula_text,
                        "is_hidden_col": cell.is_hidden_col,
                    }
                )
                if cell.display_value:
                    if row_band == "data" and lbl:
                        labeled_parts.append(f"{lbl}: {cell.display_value}")
                    else:
                        labeled_parts.append(cell.display_value)

            anchor = primary_cell or row_cells[0]
            anchor_role = c_map.get(anchor.col_idx, ("", ""))[1] or None
            segment_text = " | ".join(labeled_parts) if labeled_parts else raw_row_text

            if row_band == "data" and not c_map:
                ambiguities += 1

            segment_counter += 1
            segments.append(
                ParsedSegment(
                    segment_id=f"{document_id}_x{segment_counter}",
                    text=segment_text,
                    kind="spreadsheet_row",
                    source=SourceReference(
                        document_id=document_id,
                        filename=filename,
                        page_no=None,
                        sheet_name=sh.name,
                        row_start=r_idx,
                        row_end=r_idx,
                        column_letter=anchor.col_letter,
                        column_index=anchor.col_idx,
                        cell_ref=f"{anchor.col_letter}{r_idx}",
                        header_role=anchor_role if anchor_role != "unmapped" else None,
                        source_text=raw_row_text,
                    ),
                    metadata={
                        "row_band": row_band,
                        "is_hidden_row": r_idx in sh.hidden_rows,
                        "cells": cell_records,
                    },
                )
            )

    if not segments:
        warnings.append(f"Excel workbook '{filename}' contains no non-empty rows.")

    header_mappings_str: dict[str, dict[str, str]] = {
        sh_name: {
            f"{_col_letter(c_idx)} ({lbl})": role
            for c_idx, (lbl, role) in sorted(c_map.items())
            if role != "unmapped"
        }
        for sh_name, c_map in col_maps.items()
        if c_map
    }

    wb_summary = WorkbookSummary(
        detected_format=detected_format,
        document_role=doc_role,
        sheet_names=[sh.name for sh in sheets],
        visible_sheets=visible_sheets,
        hidden_sheets=hidden_sheets,
        header_rows=header_rows_map,
        header_mappings=header_mappings_str,
        total_rows=total_rows,
        ambiguous_row_count=ambiguities,
        hidden_column_count=hidden_col_count,
        hidden_row_count=hidden_row_count,
        merged_range_count=merged_range_count,
        formula_limitation_note=formula_note,
        bidder_name_present=bidder_present,
        contract_reference=contract_ref,
    )

    return ParsedDocument(
        document_id=document_id,
        content_hash=content_hash,
        text_segments=segments,
        warnings=warnings,
        parser_version=EXCEL_PARSER_VERSION,
        processing_status="completed",
        detected_format=detected_format,
        document_role=doc_role,
        workbook_summary=wb_summary,
        parse_coverage={
            "sheet_count": len(sheets),
            "total_rows": total_rows,
            "populated_segments": len(segments),
            "hidden_column_count": hidden_col_count,
            "hidden_row_count": hidden_row_count,
        },
    )


def parse_csv(
    file_path: Path,
    document_id: str,
    filename: str,
    content_hash: str,
) -> ParsedDocument:
    """Parse a CSV file into ParsedSegment records preserving 1-based row numbers."""
    warnings: list[str] = []
    segments: list[ParsedSegment] = []

    raw_bytes = file_path.read_bytes()
    decoded_text: str | None = None
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            decoded_text = raw_bytes.decode(encoding)
            if encoding != "utf-8-sig":
                warnings.append(f"CSV '{filename}' decoded using fallback encoding '{encoding}'.")
            break
        except UnicodeDecodeError:
            continue

    if decoded_text is None:
        return ParsedDocument(
            document_id=document_id,
            content_hash=content_hash,
            text_segments=[],
            warnings=[f"CSV '{filename}' could not be decoded as text."],
            parser_version=CSV_PARSER_VERSION,
            processing_status="failed",
        )

    reader = csv.reader(decoded_text.splitlines())
    active_headers: list[str] | None = None
    segment_counter = 0

    for row_idx, raw_row in enumerate(reader, start=1):
        cleaned = [" ".join(cell.split()) for cell in raw_row]
        non_empty = [cell for cell in cleaned if cell]
        if not non_empty:
            continue

        raw_row_text = " | ".join(non_empty)
        if row_idx == 1 and _looks_like_header_row(cleaned):
            active_headers = cleaned
            segment_text = raw_row_text
        elif active_headers is not None:
            labeled = []
            for idx, cell_val in enumerate(cleaned):
                if not cell_val:
                    continue
                header = active_headers[idx] if idx < len(active_headers) else ""
                labeled.append(f"{header}: {cell_val}" if header else cell_val)
            segment_text = " | ".join(labeled) if labeled else raw_row_text
        else:
            segment_text = raw_row_text

        segment_counter += 1
        segments.append(
            ParsedSegment(
                segment_id=f"{document_id}_c{segment_counter}",
                text=segment_text,
                kind="spreadsheet_row",
                source=SourceReference(
                    document_id=document_id,
                    filename=filename,
                    page_no=None,
                    sheet_name=None,
                    row_start=row_idx,
                    row_end=row_idx,
                    source_text=raw_row_text,
                ),
            )
        )

    if not segments:
        warnings.append(f"CSV '{filename}' contains no non-empty rows.")

    return ParsedDocument(
        document_id=document_id,
        content_hash=content_hash,
        text_segments=segments,
        warnings=warnings,
        parser_version=CSV_PARSER_VERSION,
        processing_status="completed",
        detected_format="csv",
    )
