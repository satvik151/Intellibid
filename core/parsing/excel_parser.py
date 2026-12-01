"""Excel (.xlsx) and CSV (.csv) parsers preserving sheet and row provenance."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import openpyxl

from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference

EXCEL_PARSER_VERSION = "excel-openpyxl-1.0.0"
CSV_PARSER_VERSION = "csv-stdlib-1.0.0"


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


def _build_merged_lookup(
    sheet: openpyxl.worksheet.worksheet.Worksheet,
) -> dict[tuple[int, int], Any]:
    """Map non-origin coordinates of merged ranges to None to avoid noisy duplication."""
    merged_non_origin: dict[tuple[int, int], Any] = {}
    for merged_range in sheet.merged_cells.ranges:
        for row in range(merged_range.min_row, merged_range.max_row + 1):
            for col in range(merged_range.min_col, merged_range.max_col + 1):
                if row == merged_range.min_row and col == merged_range.min_col:
                    continue
                merged_non_origin[(row, col)] = None
    return merged_non_origin


def _looks_like_header_row(values: list[str]) -> bool:
    """Heuristically identify a BOQ header row containing column labels."""
    joined = " ".join(v.lower() for v in values if v)
    keywords = ("description", "item", "qty", "quantity", "unit", "rate", "amount", "gst", "tax")
    matches = sum(1 for kw in keywords if kw in joined)
    return matches >= 2


def parse_excel(
    file_path: Path,
    document_id: str,
    filename: str,
    content_hash: str,
) -> ParsedDocument:
    """Parse an .xlsx workbook preserving sheet names, 1-based row numbers, and formula warnings."""
    warnings: list[str] = []
    segments: list[ParsedSegment] = []

    try:
        wb_values = openpyxl.load_workbook(file_path, data_only=True, read_only=False)
        wb_formulas = openpyxl.load_workbook(file_path, data_only=False, read_only=False)
    except Exception as exc:
        return ParsedDocument(
            document_id=document_id,
            content_hash=content_hash,
            text_segments=[],
            warnings=[f"Invalid or unreadable Excel workbook '{filename}': {exc}"],
            parser_version=EXCEL_PARSER_VERSION,
            processing_status="failed",
        )

    try:
        segment_counter = 0
        for sheet_name in wb_values.sheetnames:
            ws_val = wb_values[sheet_name]
            ws_frm = wb_formulas[sheet_name]
            merged_skip = _build_merged_lookup(ws_val)
            active_headers: list[str] | None = None

            for row_idx in range(1, ws_val.max_row + 1):
                row_texts: list[str] = []
                raw_cells_present = False

                for col_idx in range(1, ws_val.max_column + 1):
                    if (row_idx, col_idx) in merged_skip:
                        row_texts.append("")
                        continue

                    val_cell = ws_val.cell(row=row_idx, column=col_idx)
                    frm_cell = ws_frm.cell(row=row_idx, column=col_idx)
                    raw_expr = frm_cell.value
                    cached_val = val_cell.value

                    if isinstance(raw_expr, str) and raw_expr.startswith("="):
                        raw_cells_present = True
                        if cached_val is None:
                            coord = val_cell.coordinate
                            warnings.append(
                                f"Sheet '{sheet_name}' cell {coord} contains formula "
                                f"'{raw_expr}' without a cached value; openpyxl does not "
                                "evaluate formulas."
                            )
                            row_texts.append(raw_expr)
                        else:
                            row_texts.append(_format_cell_value(cached_val))
                    else:
                        formatted = _format_cell_value(cached_val)
                        if formatted:
                            raw_cells_present = True
                        row_texts.append(formatted)

                if not raw_cells_present:
                    continue

                non_empty = [cell for cell in row_texts if cell]
                raw_row_text = " | ".join(non_empty)

                if _looks_like_header_row(row_texts):
                    active_headers = row_texts
                    segment_text = raw_row_text
                elif active_headers is not None:
                    labeled_parts = []
                    for idx, cell_val in enumerate(row_texts):
                        if not cell_val:
                            continue
                        header = active_headers[idx] if idx < len(active_headers) else ""
                        if header:
                            labeled_parts.append(f"{header}: {cell_val}")
                        else:
                            labeled_parts.append(cell_val)
                    segment_text = " | ".join(labeled_parts) if labeled_parts else raw_row_text
                else:
                    segment_text = raw_row_text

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
                            sheet_name=sheet_name,
                            row_start=row_idx,
                            row_end=row_idx,
                            source_text=raw_row_text,
                        ),
                    )
                )

        if not segments:
            warnings.append(f"Excel workbook '{filename}' contains no non-empty rows.")

        return ParsedDocument(
            document_id=document_id,
            content_hash=content_hash,
            text_segments=segments,
            warnings=warnings,
            parser_version=EXCEL_PARSER_VERSION,
            processing_status="completed",
        )
    finally:
        wb_values.close()
        wb_formulas.close()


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
    )
