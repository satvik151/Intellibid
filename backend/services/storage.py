"""Secure file storage, validation, hashing, and parse-cache helpers."""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

from backend.errors import AppError
from core.config import Settings
from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference
from core.parsing.document_parser import detect_document_signature

_SAFE_CHAR_RE = re.compile(r"[^A-Za-z0-9._ -]+")

MEDIA_TYPES_BY_EXT: dict[str, str] = {
    ".pdf": "application/pdf",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".xls": "application/vnd.ms-excel",
    ".csv": "text/csv",
}


def sanitize_filename(raw_filename: str | None) -> str:
    """Strip directory paths and unsafe characters to prevent path traversal."""
    if not raw_filename:
        return "document"
    # Normalize both POSIX and Windows separators before taking basename.
    basename = os.path.basename(raw_filename.replace("\\", "/")).strip()
    basename = basename.replace("\x00", "")
    cleaned = _SAFE_CHAR_RE.sub("_", basename).strip(" .")
    if not cleaned or cleaned in {".", ".."}:
        return "document"
    return cleaned[:200]


def compute_sha256(content: bytes) -> str:
    """Compute SHA-256 hex digest for uploaded file bytes."""
    return hashlib.sha256(content).hexdigest()


def validate_upload_bytes(
    filename: str,
    content: bytes,
    settings: Settings,
    existing_project_bytes: int = 0,
) -> tuple[str, str, str]:
    """Validate filename extension, size limits, and file magic bytes.

    Returns (sanitized_filename, extension, media_type).
    """
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in settings.allowed_extensions:
        allowed = ", ".join(settings.allowed_extensions)
        raise AppError(
            status_code=400,
            code="UNSUPPORTED_FILE_TYPE",
            message=f"Unsupported file extension '{ext or 'none'}'. Allowed: {allowed}.",
        )

    size_bytes = len(content)
    if size_bytes == 0:
        raise AppError(
            status_code=400,
            code="EMPTY_FILE",
            message="Uploaded file is empty.",
        )

    if size_bytes > settings.max_file_size_bytes:
        raise AppError(
            status_code=413,
            code="FILE_TOO_LARGE",
            message=(
                f"File exceeds maximum individual file size of "
                f"{settings.max_file_size_bytes} bytes."
            ),
        )

    if existing_project_bytes + size_bytes > settings.max_project_upload_bytes:
        raise AppError(
            status_code=413,
            code="PROJECT_UPLOAD_LIMIT_EXCEEDED",
            message=(
                f"Upload exceeds maximum total project size of "
                f"{settings.max_project_upload_bytes} bytes."
            ),
        )

    _validate_content_signature(ext, content)
    media_type = MEDIA_TYPES_BY_EXT.get(ext, "application/octet-stream")
    return safe_name, ext, media_type


def _validate_content_signature(ext: str, content: bytes) -> None:
    """Verify binary signatures or text decodability match the declared extension."""
    check = detect_document_signature(content, ext)
    if not check.ok:
        raise AppError(
            status_code=400,
            code="INVALID_DOCUMENT",
            message=check.error_message or f"File content does not match declared '{ext}' format.",
        )


def resolve_safe_storage_path(storage_root: Path, relative_path: str) -> Path:
    """Resolve a relative storage path and verify it stays strictly inside storage_root."""
    root = storage_root.resolve()
    target = (root / relative_path).resolve()
    if root != target and root not in target.parents:
        raise AppError(
            status_code=400,
            code="INVALID_STORAGE_PATH",
            message="Invalid document storage path.",
        )
    return target


def save_uploaded_bytes(
    storage_root: Path,
    project_id: str,
    document_id: str,
    extension: str,
    content: bytes,
) -> tuple[str, Path]:
    """Persist uploaded document bytes unchanged under projects/{project_id}/documents/."""
    rel_path = f"projects/{project_id}/documents/{document_id}{extension}"
    abs_path = resolve_safe_storage_path(storage_root, rel_path)
    abs_path.parent.mkdir(parents=True, exist_ok=True)
    abs_path.write_bytes(content)
    return rel_path, abs_path


def save_parsed_artifact(
    storage_root: Path,
    project_id: str,
    document_id: str,
    parsed_document: ParsedDocument,
) -> Path:
    """Persist serialized ParsedDocument JSON under projects/{project_id}/parsed/."""
    rel_path = f"projects/{project_id}/parsed/{document_id}.json"
    abs_path = resolve_safe_storage_path(storage_root, rel_path)
    abs_path.parent.mkdir(parents=True, exist_ok=True)
    abs_path.write_text(parsed_document.model_dump_json(indent=2), encoding="utf-8")
    return abs_path


def adapt_cached_parsed_document(
    cached: ParsedDocument,
    document_id: str,
    filename: str,
) -> ParsedDocument:
    """Clone a cached ParsedDocument with updated document_id and filename references."""
    adapted_segments = [
        ParsedSegment(
            segment_id=f"{document_id}_cached_{idx}",
            text=seg.text,
            kind=seg.kind,
            source=SourceReference(
                document_id=document_id,
                filename=filename,
                page_no=seg.source.page_no,
                sheet_name=seg.source.sheet_name,
                row_start=seg.source.row_start,
                row_end=seg.source.row_end,
                source_text=seg.source.source_text,
            ),
        )
        for idx, seg in enumerate(cached.text_segments, start=1)
    ]
    return ParsedDocument(
        document_id=document_id,
        content_hash=cached.content_hash,
        text_segments=adapted_segments,
        warnings=list(cached.warnings),
        parser_version=cached.parser_version,
        processing_status=cached.processing_status,
    )
