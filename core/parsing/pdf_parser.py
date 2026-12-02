"""PyMuPDF PDF parser with optional Tesseract OCR fallback."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import fitz
import pytesseract
from PIL import Image

from core.contracts_v2 import ParsedDocument, ParsedSegment, ProcessingStatus, SourceReference

PARSER_VERSION = "pdf-pymupdf-1.0.0"
MIN_USABLE_ALNUM_CHARS = 20
TESSERACT_INSTALL_HINT = (
    "Install Tesseract OCR (Windows: 'winget install UB-Mannheim.TesseractOCR') "
    "and ensure 'tesseract' is on PATH or set TESSERACT_CMD in .env."
)


@dataclass(slots=True)
class PdfParseResult:
    """Container pairing ParsedDocument output with PDF page count."""

    parsed_document: ParsedDocument
    page_count: int | None


def _normalize_whitespace(text: str) -> str:
    """Normalize horizontal whitespace and blank lines while preserving punctuation and symbols."""
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    cleaned = "\n".join(line for line in lines if line)
    return cleaned.strip()


def _usable_char_count(text: str) -> int:
    """Count alphanumeric characters to distinguish digital text from blank/scanned pages."""
    return sum(1 for ch in text if ch.isalnum())


def _is_heading_candidate(text: str) -> bool:
    """Heuristically identify short standalone section headings."""
    if "\n" in text or len(text) > 90:
        return False
    words = text.split()
    if not words or len(words) > 10:
        return False
    return text.isupper() or text.istitle()


def _detect_repeated_edge_lines(page_blocks: list[list[str]]) -> set[str]:
    """Identify identical short header/footer lines repeated across 3+ pages."""
    if len(page_blocks) < 3:
        return set()

    edge_counts: Counter[str] = Counter()
    for blocks in page_blocks:
        if not blocks:
            continue
        candidates = {blocks[0].splitlines()[0].strip(), blocks[-1].splitlines()[-1].strip()}
        for cand in candidates:
            if 2 <= len(cand) <= 80 and "exclud" not in cand.lower():
                edge_counts[cand] += 1

    threshold = max(3, len(page_blocks) // 2 + 1)
    return {line for line, count in edge_counts.items() if count >= threshold}


def _run_ocr_on_page(page: fitz.Page, tesseract_cmd: str | None) -> str:
    """Render a PDF page and extract text using Tesseract OCR."""
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
    pixmap = page.get_pixmap(dpi=200)
    mode = "RGBA" if pixmap.alpha else "RGB"
    image = Image.frombytes(mode, (pixmap.width, pixmap.height), pixmap.samples)
    return _normalize_whitespace(pytesseract.image_to_string(image))


def parse_pdf(
    file_path: Path,
    document_id: str,
    filename: str,
    content_hash: str,
    *,
    ocr_available: bool = False,
    tesseract_cmd: str | None = None,
) -> PdfParseResult:
    """Parse a PDF into structured ParsedSegment records with 1-based page references."""
    warnings: list[str] = []
    segments: list[ParsedSegment] = []

    try:
        doc = fitz.open(file_path)
    except Exception as exc:
        return PdfParseResult(
            parsed_document=ParsedDocument(
                document_id=document_id,
                content_hash=content_hash,
                text_segments=[],
                warnings=[f"Invalid or corrupted PDF '{filename}': {exc}"],
                parser_version=PARSER_VERSION,
                processing_status="failed",
            ),
            page_count=None,
        )

    try:
        if doc.needs_pass and not doc.authenticate(""):
            return PdfParseResult(
                parsed_document=ParsedDocument(
                    document_id=document_id,
                    content_hash=content_hash,
                    text_segments=[],
                    warnings=[
                        f"PDF '{filename}' is password-protected and cannot be parsed "
                        "without decryption."
                    ],
                    parser_version=PARSER_VERSION,
                    processing_status="failed",
                ),
                page_count=doc.page_count,
            )

        page_count = doc.page_count
        if page_count == 0:
            return PdfParseResult(
                parsed_document=ParsedDocument(
                    document_id=document_id,
                    content_hash=content_hash,
                    text_segments=[],
                    warnings=[f"PDF '{filename}' contains zero pages."],
                    parser_version=PARSER_VERSION,
                    processing_status="failed",
                ),
                page_count=0,
            )

        raw_page_blocks: list[list[str]] = []
        raw_page_tables: list[list[list[str]]] = []

        for page in doc:
            blocks = page.get_text("blocks", sort=True)
            text_blocks = [
                _normalize_whitespace(block[4])
                for block in blocks
                if len(block) >= 7 and block[6] == 0 and _normalize_whitespace(block[4])
            ]
            raw_page_blocks.append(text_blocks)

            table_rows: list[list[str]] = []
            try:
                tables = page.find_tables()
                for table in tables.tables:
                    for row in table.extract():
                        cleaned_cells = [
                            _normalize_whitespace(cell)
                            for cell in row
                            if cell and _normalize_whitespace(cell)
                        ]
                        if cleaned_cells:
                            table_rows.append(cleaned_cells)
            except Exception:
                # Table detection is best-effort; digital text blocks still preserve content.
                pass
            raw_page_tables.append(table_rows)

        repeated_edges = _detect_repeated_edge_lines(raw_page_blocks)
        if repeated_edges:
            warnings.append(
                f"Filtered {len(repeated_edges)} repeated page header/footer boilerplate line(s)."
            )

        needs_ocr_pages: list[int] = []
        ocr_applied_pages: list[int] = []
        blank_pages: list[int] = []
        segment_counter = 0

        for idx, page in enumerate(doc):
            page_no = idx + 1
            filtered_blocks: list[str] = []
            for block_text in raw_page_blocks[idx]:
                lines = [
                    line for line in block_text.splitlines() if line.strip() not in repeated_edges
                ]
                joined = "\n".join(lines).strip()
                if joined:
                    filtered_blocks.append(joined)

            page_alnum = _usable_char_count("\n".join(filtered_blocks))
            has_images = bool(page.get_images(full=False))
            has_drawings = bool(page.get_drawings())
            needs_page_ocr = (page_alnum == 0 and (has_images or has_drawings)) or (
                page_alnum < MIN_USABLE_ALNUM_CHARS and has_images
            )
            if page_alnum == 0 and not has_images and not has_drawings:
                blank_pages.append(page_no)
            if needs_page_ocr:
                if ocr_available:
                    try:
                        ocr_text = _run_ocr_on_page(page, tesseract_cmd)
                        if _usable_char_count(ocr_text) >= MIN_USABLE_ALNUM_CHARS:
                            filtered_blocks.append(ocr_text)
                            ocr_applied_pages.append(page_no)
                            warnings.append(f"OCR applied to page {page_no} of '{filename}'.")
                        else:
                            needs_ocr_pages.append(page_no)
                    except Exception as exc:
                        warnings.append(f"OCR failed on page {page_no} of '{filename}': {exc}")
                        needs_ocr_pages.append(page_no)
                else:
                    needs_ocr_pages.append(page_no)

            for block_text in filtered_blocks:
                segment_counter += 1
                kind = "heading" if _is_heading_candidate(block_text) else "paragraph"
                segments.append(
                    ParsedSegment(
                        segment_id=f"{document_id}_p{page_no}_s{segment_counter}",
                        text=block_text,
                        kind=kind,
                        source=SourceReference(
                            document_id=document_id,
                            filename=filename,
                            page_no=page_no,
                            source_text=block_text,
                        ),
                    )
                )

            for row_cells in raw_page_tables[idx]:
                segment_counter += 1
                row_text = " | ".join(row_cells)
                segments.append(
                    ParsedSegment(
                        segment_id=f"{document_id}_p{page_no}_t{segment_counter}",
                        text=row_text,
                        kind="table_row",
                        source=SourceReference(
                            document_id=document_id,
                            filename=filename,
                            page_no=page_no,
                            source_text=row_text,
                        ),
                    )
                )

        status: ProcessingStatus = "completed"
        if needs_ocr_pages:
            page_list = ", ".join(str(p) for p in needs_ocr_pages)
            warnings.append(
                f"Page(s) {page_list} of '{filename}' contain little or no selectable text. "
                f"{TESSERACT_INSTALL_HINT}"
            )
            status = "needs_ocr"

        extracted_pages = len({s.source.page_no for s in segments if s.source.page_no is not None})
        return PdfParseResult(
            parsed_document=ParsedDocument(
                document_id=document_id,
                content_hash=content_hash,
                text_segments=segments,
                warnings=warnings,
                parser_version=PARSER_VERSION,
                processing_status=status,
                detected_format="pdf",
                parse_coverage={
                    "total_pages": page_count,
                    "extracted_pages": extracted_pages,
                    "ocr_applied_pages": ocr_applied_pages,
                    "ocr_required_pages": needs_ocr_pages,
                    "blank_pages": blank_pages,
                    "table_row_count": sum(1 for s in segments if s.kind == "table_row"),
                    "text_coverage_ratio": round(extracted_pages / max(1, page_count), 4),
                },
            ),
            page_count=page_count,
        )
    finally:
        doc.close()
