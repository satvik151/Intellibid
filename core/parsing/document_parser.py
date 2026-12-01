"""Unified document parser dispatching PDF, Excel (.xlsx), and CSV files."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from core.contracts_v2 import ParsedDocument
from core.parsing.excel_parser import parse_csv, parse_excel
from core.parsing.pdf_parser import parse_pdf


@dataclass(slots=True)
class DocumentParseOutcome:
    """Combined parse output and optional document page count."""

    parsed_document: ParsedDocument
    page_count: int | None = None


def parse_document(
    file_path: Path,
    document_id: str,
    filename: str,
    content_hash: str,
    *,
    ocr_available: bool = False,
    tesseract_cmd: str | None = None,
) -> DocumentParseOutcome:
    """Dispatch document parsing by file extension without importing backend modules."""
    ext = file_path.suffix.lower()
    if ext == ".pdf":
        pdf_res = parse_pdf(
            file_path=file_path,
            document_id=document_id,
            filename=filename,
            content_hash=content_hash,
            ocr_available=ocr_available,
            tesseract_cmd=tesseract_cmd,
        )
        return DocumentParseOutcome(
            parsed_document=pdf_res.parsed_document,
            page_count=pdf_res.page_count,
        )
    if ext == ".xlsx":
        parsed = parse_excel(
            file_path=file_path,
            document_id=document_id,
            filename=filename,
            content_hash=content_hash,
        )
        return DocumentParseOutcome(parsed_document=parsed, page_count=None)
    if ext == ".csv":
        parsed = parse_csv(
            file_path=file_path,
            document_id=document_id,
            filename=filename,
            content_hash=content_hash,
        )
        return DocumentParseOutcome(parsed_document=parsed, page_count=None)

    return DocumentParseOutcome(
        parsed_document=ParsedDocument(
            document_id=document_id,
            content_hash=content_hash,
            text_segments=[],
            warnings=[f"Unsupported document extension '{ext}'."],
            parser_version="dispatcher-1.0.0",
            processing_status="failed",
        ),
        page_count=None,
    )
