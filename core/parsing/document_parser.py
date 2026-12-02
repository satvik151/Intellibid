"""Unified signature-aware document parser for PDF, XLS, XLSX, and CSV."""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass
from pathlib import Path

import xlrd

from core.contracts_v2 import ParsedDocument
from core.parsing.excel_parser import parse_csv, parse_excel
from core.parsing.pdf_parser import parse_pdf

_OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_ZIP_MAGICS = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")
_MAX_ZIP_UNCOMPRESSED_BYTES = 128 * 1024 * 1024


@dataclass(slots=True)
class DocumentParseOutcome:
    """Combined parse output and optional document page count."""

    parsed_document: ParsedDocument
    page_count: int | None = None


@dataclass(slots=True)
class SignatureCheckResult:
    """Result of container/signature inspection against declared file extension."""

    ok: bool
    detected_format: str
    error_message: str | None = None


def detect_document_signature(content: bytes, declared_ext: str) -> SignatureCheckResult:
    """Validate actual container magic bytes & workbook integrity against declared extension."""
    ext = declared_ext.lower()
    if ext == ".pdf":
        if not content.lstrip()[:16].startswith(b"%PDF-"):
            return SignatureCheckResult(
                ok=False,
                detected_format="unknown",
                error_message="File content does not match a valid PDF header.",
            )
        return SignatureCheckResult(ok=True, detected_format="pdf")

    if ext == ".xlsx":
        if content.startswith(_OLE_MAGIC):
            return SignatureCheckResult(
                ok=False,
                detected_format="ole2_cfbf",
                error_message=(
                    "File has binary OLE/XLS signature disguised with '.xlsx' extension; "
                    "signature mismatch rejected."
                ),
            )
        if not any(content.startswith(sig) for sig in _ZIP_MAGICS):
            return SignatureCheckResult(
                ok=False,
                detected_format="unknown",
                error_message="File content does not match a valid XLSX archive.",
            )
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                infos = zf.infolist()
                total_uncompressed = sum(info.file_size for info in infos)
                if total_uncompressed > _MAX_ZIP_UNCOMPRESSED_BYTES:
                    return SignatureCheckResult(
                        ok=False,
                        detected_format="ooxml_zip",
                        error_message="XLSX archive uncompressed size exceeds safety limit.",
                    )
                names = {info.filename for info in infos}
                if "[Content_Types].xml" not in names:
                    return SignatureCheckResult(
                        ok=False,
                        detected_format="ooxml_zip",
                        error_message="Archive is missing required XLSX workbook metadata.",
                    )
        except zipfile.BadZipFile:
            return SignatureCheckResult(
                ok=False,
                detected_format="corrupted_zip",
                error_message="Uploaded XLSX file is corrupted or unreadable.",
            )
        return SignatureCheckResult(ok=True, detected_format="xlsx_ooxml")

    if ext == ".xls":
        if any(content.startswith(sig) for sig in _ZIP_MAGICS):
            return SignatureCheckResult(
                ok=False,
                detected_format="ooxml_zip",
                error_message=(
                    "File has OOXML/XLSX ZIP signature disguised with '.xls' extension."
                ),
            )
        if not content.startswith(_OLE_MAGIC):
            return SignatureCheckResult(
                ok=False,
                detected_format="unknown",
                error_message="File content does not match an OLE2 legacy XLS container.",
            )
        try:
            wb = xlrd.open_workbook(file_contents=content, on_demand=True)
            biff = wb.biff_version
            wb.release_resources()
            return SignatureCheckResult(ok=True, detected_format=f"xls_biff{biff}")
        except xlrd.XLRDError as exc:
            return SignatureCheckResult(
                ok=False,
                detected_format="ole2_non_workbook",
                error_message=f"OLE container is not a valid readable XLS workbook: {exc}",
            )
        except Exception as exc:
            return SignatureCheckResult(
                ok=False,
                detected_format="corrupted_ole",
                error_message=f"Corrupted or unreadable XLS workbook: {exc}",
            )

    if ext == ".csv":
        if b"\x00" in content:
            return SignatureCheckResult(
                ok=False,
                detected_format="binary",
                error_message="CSV upload contains binary null bytes and is invalid.",
            )
        return SignatureCheckResult(ok=True, detected_format="csv")

    return SignatureCheckResult(
        ok=False,
        detected_format="unsupported",
        error_message=f"Unsupported document extension '{ext}'.",
    )


def parse_document(
    file_path: Path,
    document_id: str,
    filename: str,
    content_hash: str,
    *,
    ocr_available: bool = False,
    tesseract_cmd: str | None = None,
    max_spreadsheet_rows: int = 50000,
    max_spreadsheet_cells: int = 1000000,
) -> DocumentParseOutcome:
    """Validate signature and dispatch document parsing without importing backend modules."""
    ext = file_path.suffix.lower()
    if ext in {".pdf", ".xlsx", ".xls", ".csv"}:
        try:
            raw_bytes = file_path.read_bytes()
        except Exception as exc:
            return DocumentParseOutcome(
                parsed_document=ParsedDocument(
                    document_id=document_id,
                    content_hash=content_hash,
                    text_segments=[],
                    warnings=[f"Unable to read file '{filename}': {exc}"],
                    parser_version="dispatcher-2.0.0",
                    processing_status="failed",
                ),
                page_count=None,
            )
        sig_check = detect_document_signature(raw_bytes, ext)
        if not sig_check.ok:
            return DocumentParseOutcome(
                parsed_document=ParsedDocument(
                    document_id=document_id,
                    content_hash=content_hash,
                    text_segments=[],
                    warnings=[sig_check.error_message or f"Invalid '{ext}' signature."],
                    parser_version="dispatcher-2.0.0",
                    processing_status="failed",
                    detected_format=sig_check.detected_format,
                ),
                page_count=None,
            )

    if ext == ".pdf":
        pdf_res = parse_pdf(
            file_path=file_path,
            document_id=document_id,
            filename=filename,
            content_hash=content_hash,
            ocr_available=ocr_available,
            tesseract_cmd=tesseract_cmd,
        )
        pdf_res.parsed_document.detected_format = "pdf"
        return DocumentParseOutcome(
            parsed_document=pdf_res.parsed_document,
            page_count=pdf_res.page_count,
        )
    if ext in {".xlsx", ".xls"}:
        parsed = parse_excel(
            file_path=file_path,
            document_id=document_id,
            filename=filename,
            content_hash=content_hash,
            max_rows=max_spreadsheet_rows,
            max_cells=max_spreadsheet_cells,
        )
        return DocumentParseOutcome(parsed_document=parsed, page_count=None)
    if ext == ".csv":
        parsed = parse_csv(
            file_path=file_path,
            document_id=document_id,
            filename=filename,
            content_hash=content_hash,
        )
        parsed.detected_format = "csv"
        return DocumentParseOutcome(parsed_document=parsed, page_count=None)

    return DocumentParseOutcome(
        parsed_document=ParsedDocument(
            document_id=document_id,
            content_hash=content_hash,
            text_segments=[],
            warnings=[f"Unsupported document extension '{ext}'."],
            parser_version="dispatcher-2.0.0",
            processing_status="failed",
        ),
        page_count=None,
    )
