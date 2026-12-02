"""Deterministic PDF and XLSX document builders for IntelliBid synthetic demo datasets."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

A4_WIDTH = 595.0
A4_HEIGHT = 842.0
MARGIN_X = 44.0
MARGIN_TOP = 64.0
MARGIN_BOTTOM = 48.0
CONTENT_WIDTH = A4_WIDTH - 2 * MARGIN_X

HEADER_BG = (0.11, 0.22, 0.36)
LIGHT_BG = (0.94, 0.96, 0.99)
WARN_BG = (1.0, 0.95, 0.88)
BORDER_GRAY = (0.76, 0.80, 0.86)
TEXT_DARK = (0.12, 0.15, 0.20)
TEXT_MUTED = (0.38, 0.43, 0.50)


def _pdf_safe(text: Any) -> str:
    """Normalize punctuation unsupported in PDF WinAnsi Helvetica so it never renders dots."""
    return (
        str(text if text is not None else "")
        .replace("\u2014", "-")
        .replace("\u2013", "-")
        .replace("\u2212", "-")
        .replace("\u20b9", "INR ")
    )


def _wrap_lines(text: str, font_size: float, max_width: float) -> list[str]:
    """Wrap text into lines that fit within ``max_width`` in Helvetica."""
    text = _pdf_safe(text)
    if not text:
        return [""]
    paragraphs = str(text).split("\n")
    wrapped: list[str] = []
    for para in paragraphs:
        words = para.split()
        if not words:
            wrapped.append("")
            continue
        current = words[0]
        for word in words[1:]:
            candidate = f"{current} {word}"
            w = fitz.get_text_length(candidate, fontname="helv", fontsize=font_size)
            if w <= max_width:
                current = candidate
            else:
                wrapped.append(current)
                current = word
        wrapped.append(current)
    return wrapped


class PdfStoryBuilder:
    """Builds clean multi-page A4 procurement PDFs with real tables and anchor tracking."""

    def __init__(
        self,
        *,
        doc_title: str,
        authority: str,
        tender_ref: str,
        synthetic_banner: str = "SYNTHETIC DATA — ACADEMIC DEMONSTRATION ONLY",
    ) -> None:
        self.doc_title = _pdf_safe(doc_title)
        self.authority = _pdf_safe(authority)
        self.tender_ref = _pdf_safe(tender_ref)
        self.synthetic_banner = _pdf_safe(synthetic_banner)
        self.pdf = fitz.open()
        self.page: fitz.Page | None = None
        self.y = MARGIN_TOP
        self.anchors: dict[str, int] = {}
        self._new_page()

    @property
    def page_no(self) -> int:
        """Return 1-based current page number."""
        return len(self.pdf)

    def _new_page(self) -> None:
        """Append a fresh A4 page with header watermark banner."""
        self.page = self.pdf.new_page(width=A4_WIDTH, height=A4_HEIGHT)
        banner_rect = fitz.Rect(MARGIN_X, 18, A4_WIDTH - MARGIN_X, 36)
        self.page.draw_rect(banner_rect, color=BORDER_GRAY, fill=WARN_BG, width=0.6)
        self.page.insert_text(
            (MARGIN_X + 6, 30),
            f"{self.synthetic_banner}  |  {self.doc_title[:58]}",
            fontname="hebo",
            fontsize=7.4,
            color=(0.58, 0.25, 0.04),
        )
        self.page.draw_line((MARGIN_X, 46), (A4_WIDTH - MARGIN_X, 46), color=BORDER_GRAY, width=0.5)
        self.y = MARGIN_TOP

    def _ensure_space(self, height_needed: float) -> None:
        """Start a new page when remaining vertical space is below ``height_needed``."""
        if self.y + height_needed > A4_HEIGHT - MARGIN_BOTTOM:
            self._new_page()

    def mark_anchor(self, anchor_id: str | None) -> None:
        """Record the 1-based page number of ``anchor_id`` if not already set."""
        if anchor_id and anchor_id not in self.anchors:
            self.anchors[anchor_id] = self.page_no

    def add_cover_block(
        self,
        title: str,
        subtitle: str,
        metadata_rows: list[tuple[str, str]],
        notice: str | None = None,
    ) -> None:
        """Render a clean header banner, compliance notice, and key metadata grid."""
        title = _pdf_safe(title)
        subtitle = _pdf_safe(subtitle)
        assert self.page is not None
        header_rect = fitz.Rect(MARGIN_X, self.y, A4_WIDTH - MARGIN_X, self.y + 52)
        self.page.draw_rect(header_rect, color=HEADER_BG, fill=HEADER_BG, width=0.8)
        self.page.insert_text(
            (MARGIN_X + 12, self.y + 22),
            title[:78],
            fontname="hebo",
            fontsize=12.5,
            color=(1, 1, 1),
        )
        self.page.insert_text(
            (MARGIN_X + 12, self.y + 40),
            subtitle[:96],
            fontname="helv",
            fontsize=8.8,
            color=(0.86, 0.91, 0.97),
        )
        self.y += 60

        notice_text = notice or (
            f"{self.synthetic_banner}. All organization names, monetary schedules, certificates, "
            "and registration codes in this document are fictional academic test fixtures."
        )
        lines = _wrap_lines(notice_text, 8.2, CONTENT_WIDTH - 16)
        box_h = 10 + len(lines) * 11.2
        notice_rect = fitz.Rect(MARGIN_X, self.y, A4_WIDTH - MARGIN_X, self.y + box_h)
        self.page.draw_rect(notice_rect, color=(0.82, 0.60, 0.30), fill=WARN_BG, width=0.6)
        ty = self.y + 12
        for line in lines:
            self.page.insert_text(
                (MARGIN_X + 8, ty), line, fontname="hebo", fontsize=8.2, color=(0.52, 0.24, 0.04)
            )
            ty += 11.2
        self.y += box_h + 10

        if metadata_rows:
            self.add_table(
                headers=["Parameter", "Value"],
                rows=[[k, v] for k, v in metadata_rows],
                col_widths=[170.0, CONTENT_WIDTH - 170.0],
                font_size=8.4,
            )

    def add_heading(self, text: str, *, level: int = 2, anchor_id: str | None = None) -> None:
        """Add a section heading with orphan prevention and anchor tracking."""
        sizes = {1: 12.0, 2: 10.6, 3: 9.6}
        fsize = sizes.get(level, 9.6)
        lines = _wrap_lines(text, fsize, CONTENT_WIDTH)
        needed = len(lines) * (fsize + 3.5) + 26
        self._ensure_space(needed)
        self.mark_anchor(anchor_id)
        assert self.page is not None
        self.y += 6
        if level <= 2:
            bar_rect = fitz.Rect(
                MARGIN_X, self.y - 2, MARGIN_X + 3.5, self.y + len(lines) * (fsize + 3) + 1
            )
            self.page.draw_rect(bar_rect, color=HEADER_BG, fill=HEADER_BG)
        for line in lines:
            self.page.insert_text(
                (MARGIN_X + (8 if level <= 2 else 0), self.y + fsize),
                line,
                fontname="hebo",
                fontsize=fsize,
                color=HEADER_BG if level <= 2 else TEXT_DARK,
            )
            self.y += fsize + 3.5
        self.y += 4

    def add_paragraph(
        self,
        text: str,
        *,
        anchor_id: str | None = None,
        bold: bool = False,
        font_size: float = 9.0,
    ) -> None:
        """Write wrapped paragraph text across page breaks as needed."""
        lines = _wrap_lines(text, font_size, CONTENT_WIDTH)
        line_h = font_size + 3.4
        font = "hebo" if bold else "helv"
        idx = 0
        while idx < len(lines):
            self._ensure_space(line_h * 2)
            self.mark_anchor(anchor_id)
            assert self.page is not None
            avail = int((A4_HEIGHT - MARGIN_BOTTOM - self.y) // line_h)
            take = max(1, avail)
            for line in lines[idx : idx + take]:
                self.page.insert_text(
                    (MARGIN_X, self.y + font_size),
                    line,
                    fontname=font,
                    fontsize=font_size,
                    color=TEXT_DARK,
                )
                self.y += line_h
            idx += take
            if idx < len(lines):
                self._new_page()
        self.y += 4

    def add_bullets(
        self, items: list[str], *, anchor_id: str | None = None, font_size: float = 8.9
    ) -> None:
        """Write bullet-pointed items cleanly."""
        line_h = font_size + 3.2
        for item in items:
            wrapped = _wrap_lines(item, font_size, CONTENT_WIDTH - 14)
            self._ensure_space(len(wrapped) * line_h + 4)
            self.mark_anchor(anchor_id)
            assert self.page is not None
            for i, line in enumerate(wrapped):
                prefix = "• " if i == 0 else "  "
                self.page.insert_text(
                    (MARGIN_X + 4, self.y + font_size),
                    f"{prefix}{line}",
                    fontname="helv",
                    fontsize=font_size,
                    color=TEXT_DARK,
                )
                self.y += line_h
            self.y += 2
        self.y += 3

    def add_table(
        self,
        headers: list[str],
        rows: list[list[Any]],
        col_widths: list[float],
        *,
        anchor_id: str | None = None,
        font_size: float = 8.0,
    ) -> None:
        """Draw a genuine bordered grid table so PyMuPDF ``find_tables`` detects every row."""
        padding_x = 5.0
        padding_y = 4.0
        line_h = font_size + 2.6

        def _measure_row(
            cells: list[Any], bold_cells: bool = False
        ) -> tuple[float, list[list[str]]]:
            wrapped_cols: list[list[str]] = []
            max_lines = 1
            for c_idx, cell in enumerate(cells):
                w = max(24.0, col_widths[c_idx] - 2 * padding_x)
                lines = _wrap_lines(str(cell if cell is not None else ""), font_size, w)
                wrapped_cols.append(lines)
                max_lines = max(max_lines, len(lines))
            return max_lines * line_h + 2 * padding_y, wrapped_cols

        def _draw_row(
            row_h: float,
            wrapped_cols: list[list[str]],
            *,
            is_header: bool = False,
            row_idx: int = 0,
        ) -> None:
            assert self.page is not None
            x = MARGIN_X
            fill = HEADER_BG if is_header else (LIGHT_BG if row_idx % 2 == 1 else (1, 1, 1))
            text_color = (1, 1, 1) if is_header else TEXT_DARK
            font = "hebo" if is_header else "helv"
            for c_idx, col_w in enumerate(col_widths):
                rect = fitz.Rect(x, self.y, x + col_w, self.y + row_h)
                self.page.draw_rect(rect, color=BORDER_GRAY, fill=fill, width=0.6)
                ty = self.y + padding_y + font_size - 1.0
                for line in wrapped_cols[c_idx]:
                    self.page.insert_text(
                        (x + padding_x, ty),
                        line,
                        fontname=font,
                        fontsize=font_size,
                        color=text_color,
                    )
                    ty += line_h
                x += col_w
            self.y += row_h

        hdr_h, hdr_wrapped = _measure_row(headers, bold_cells=True)
        first_row_h = _measure_row(rows[0])[0] if rows else 0.0
        self._ensure_space(hdr_h + first_row_h + 8)
        self.mark_anchor(anchor_id)
        _draw_row(hdr_h, hdr_wrapped, is_header=True)

        for r_idx, row in enumerate(rows):
            rh, wrapped = _measure_row(row)
            if self.y + rh > A4_HEIGHT - MARGIN_BOTTOM:
                self._new_page()
                _draw_row(hdr_h, hdr_wrapped, is_header=True)
            _draw_row(rh, wrapped, is_header=False, row_idx=r_idx)
        self.y += 8

    def save(self, out_path: Path) -> dict[str, Any]:
        """Stamp total page footers, save PDF cleanly, and return metadata + anchors."""
        out_path.parent.mkdir(parents=True, exist_ok=True)
        total = len(self.pdf)
        for idx, page in enumerate(self.pdf):
            pno = idx + 1
            fy = A4_HEIGHT - 24
            page.draw_line(
                (MARGIN_X, fy - 12), (A4_WIDTH - MARGIN_X, fy - 12), color=BORDER_GRAY, width=0.5
            )
            page.insert_text(
                (MARGIN_X, fy),
                f"{self.authority}  |  Tender Ref: {self.tender_ref}",
                fontname="helv",
                fontsize=7.3,
                color=TEXT_MUTED,
            )
            p_str = f"Page {pno} of {total}"
            pw = fitz.get_text_length(p_str, fontname="helv", fontsize=7.3)
            page.insert_text(
                (A4_WIDTH - MARGIN_X - pw, fy),
                p_str,
                fontname="helv",
                fontsize=7.3,
                color=TEXT_MUTED,
            )
        self.pdf.save(str(out_path))
        self.pdf.close()
        return {"path": str(out_path), "pages": total, "anchors": dict(self.anchors)}


def build_xlsx_workbook(out_path: Path, sheets: list[dict[str, Any]]) -> dict[str, Any]:
    """Create a multi-sheet styled XLSX workbook and return sheet geometry & metadata."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    wb.remove(wb.active)

    thin = Side(border_style="thin", color="CBD5E1")
    cell_border = Border(left=thin, right=thin, top=thin, bottom=thin)
    banner_fill = PatternFill(start_color="FFF3E0", end_color="FFF3E0", fill_type="solid")
    banner_font = Font(name="Calibri", size=10, bold=True, color="9A3412")
    hdr_fill = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
    hdr_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    sec_fill = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
    bold_font = Font(name="Calibri", size=10, bold=True, color="0F172A")
    body_font = Font(name="Calibri", size=10, color="0F172A")

    sheet_meta: dict[str, Any] = {}
    for spec in sheets:
        ws = wb.create_sheet(title=spec["name"][:31])
        headers: list[str] = spec["headers"]
        ncols = max(2, len(headers))

        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
        b_cell = ws.cell(
            row=1,
            column=1,
            value=spec.get("banner", "SYNTHETIC DATA — ACADEMIC DEMONSTRATION ONLY"),
        )
        b_cell.fill = banner_fill
        b_cell.font = banner_font
        b_cell.alignment = Alignment(horizontal="left", vertical="center")
        ws.row_dimensions[1].height = 22

        row_cursor = 2
        for key, val in spec.get("meta_rows", []):
            ws.cell(row=row_cursor, column=1, value=key).font = bold_font
            ws.cell(row=row_cursor, column=2, value=val).font = body_font
            row_cursor += 1

        row_cursor += 1
        header_row = row_cursor
        for c_idx, h_val in enumerate(headers, start=1):
            c = ws.cell(row=header_row, column=c_idx, value=h_val)
            c.fill = hdr_fill
            c.font = hdr_font
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = cell_border
        ws.row_dimensions[header_row].height = 24
        row_cursor += 1

        recorded_refs: dict[str, str] = {}
        currency_cols: set[int] = set(spec.get("currency_cols", []))
        qty_cols: set[int] = set(spec.get("qty_cols", []))

        for row_spec in spec["rows"]:
            values = row_spec["values"]
            kind = row_spec.get("kind", "data")
            tag = row_spec.get("tag")
            for c_idx, val in enumerate(values, start=1):
                cell = ws.cell(row=row_cursor, column=c_idx, value=val)
                cell.border = cell_border
                if kind in {"section", "total"}:
                    cell.fill = sec_fill
                    cell.font = bold_font
                else:
                    cell.font = body_font
                if c_idx in currency_cols and isinstance(val, (int, float)):
                    cell.number_format = "#,##0.00"
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                elif c_idx in qty_cols and isinstance(val, (int, float)):
                    cell.number_format = "#,##0.##"
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                else:
                    cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            if tag:
                ref_col = spec.get("tag_col", min(len(values), ncols))
                recorded_refs[tag] = f"{ws.title}!{get_column_letter(ref_col)}{row_cursor}"
            row_cursor += 1

        col_widths = spec.get("col_widths") or [18] * ncols
        for c_idx, width in enumerate(col_widths, start=1):
            ws.column_dimensions[get_column_letter(c_idx)].width = width
        ws.freeze_panes = f"A{header_row + 1}"
        sheet_meta[ws.title] = {
            "header_row": header_row,
            "data_rows": len(spec["rows"]),
            "refs": recorded_refs,
        }

    wb.save(str(out_path))
    return {"path": str(out_path), "sheets": sheet_meta}
