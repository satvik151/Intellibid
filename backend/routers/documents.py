"""V2 document upload, inspection, download, and parsing endpoints."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.dependencies import get_app_settings
from backend.errors import AppError
from backend.models import Project, V2Contractor, V2ParsedDocument, V2UploadedDocument
from backend.services.storage import (
    adapt_cached_parsed_document,
    compute_sha256,
    resolve_safe_storage_path,
    save_parsed_artifact,
    save_uploaded_bytes,
    validate_upload_bytes,
)
from core.config import Settings
from core.contracts_v2 import DocumentMetadata, DocumentType, ParsedDocument
from core.parsing.document_parser import parse_document

router = APIRouter(tags=["documents"])


def _to_document_metadata(doc: V2UploadedDocument) -> DocumentMetadata:
    """Map V2UploadedDocument ORM record to DocumentMetadata contract."""
    return DocumentMetadata(
        document_id=doc.id,
        project_id=doc.project_id,
        contractor_id=doc.contractor_id,
        original_filename=doc.original_filename,
        document_type=doc.document_type,  # type: ignore[arg-type]
        media_type=doc.media_type,
        size_bytes=doc.size_bytes,
        processing_status=doc.processing_status,  # type: ignore[arg-type]
        content_hash=doc.content_hash,
        page_count=doc.page_count,
        error_message=doc.error_message,
        created_at=doc.created_at,
    )


def _require_project(db: Session, project_id: str) -> Project:
    """Return Project or raise 404 PROJECT_NOT_FOUND."""
    project = db.get(Project, project_id)
    if project is None:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="PROJECT_NOT_FOUND",
            message=f"Project '{project_id}' was not found.",
        )
    return project


def _require_document(db: Session, document_id: str) -> V2UploadedDocument:
    """Return V2UploadedDocument or raise 404 DOCUMENT_NOT_FOUND."""
    doc = db.get(V2UploadedDocument, document_id)
    if doc is None:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="DOCUMENT_NOT_FOUND",
            message=f"Document '{document_id}' was not found.",
        )
    return doc


def _process_and_persist_document(
    db: Session,
    doc: V2UploadedDocument,
    settings: Settings,
    *,
    use_cache: bool = True,
) -> DocumentMetadata:
    """Parse (or reuse cached parse for) a stored document and persist results."""
    abs_path = resolve_safe_storage_path(settings.storage_root, doc.storage_path)
    if not abs_path.is_file():
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="DOCUMENT_FILE_MISSING",
            message="Stored document file is missing on disk.",
        )

    doc.processing_status = "processing"
    db.flush()

    cached_parsed: ParsedDocument | None = None
    cached_page_count: int | None = None

    if use_cache:
        cached_stmt = (
            select(V2ParsedDocument, V2UploadedDocument.page_count)
            .join(V2UploadedDocument, V2ParsedDocument.document_id == V2UploadedDocument.id)
            .where(
                V2ParsedDocument.content_hash == doc.content_hash,
                V2ParsedDocument.processing_status == "completed",
                V2ParsedDocument.document_id != doc.id,
            )
            .limit(1)
        )
        cached_row = db.execute(cached_stmt).first()
        if cached_row is not None:
            cached_record, cached_page_count = cached_row
            cached_model = ParsedDocument.model_validate(cached_record.parsed_payload)
            cached_parsed = adapt_cached_parsed_document(
                cached_model,
                document_id=doc.id,
                filename=doc.original_filename,
            )

    if cached_parsed is not None:
        parsed_doc = cached_parsed
        page_count = cached_page_count
    else:
        outcome = parse_document(
            file_path=abs_path,
            document_id=doc.id,
            filename=doc.original_filename,
            content_hash=doc.content_hash,
            ocr_available=settings.ocr_available,
            tesseract_cmd=settings.tesseract_cmd,
            max_spreadsheet_rows=settings.max_spreadsheet_rows,
            max_spreadsheet_cells=settings.max_spreadsheet_cells,
        )
        parsed_doc = outcome.parsed_document
        page_count = outcome.page_count

    save_parsed_artifact(settings.storage_root, doc.project_id, doc.id, parsed_doc)

    now = datetime.now(UTC)
    existing_parsed = db.scalar(
        select(V2ParsedDocument).where(V2ParsedDocument.document_id == doc.id)
    )
    payload_dict = parsed_doc.model_dump(mode="json")

    if existing_parsed is None:
        existing_parsed = V2ParsedDocument(
            id=f"prs_{uuid.uuid4().hex[:12]}",
            document_id=doc.id,
            content_hash=doc.content_hash,
            parser_version=parsed_doc.parser_version,
            processing_status=parsed_doc.processing_status,
            parsed_payload=payload_dict,
            warnings=list(parsed_doc.warnings),
            created_at=now,
            updated_at=now,
        )
        db.add(existing_parsed)
    else:
        existing_parsed.content_hash = doc.content_hash
        existing_parsed.parser_version = parsed_doc.parser_version
        existing_parsed.processing_status = parsed_doc.processing_status
        existing_parsed.parsed_payload = payload_dict
        existing_parsed.warnings = list(parsed_doc.warnings)
        existing_parsed.updated_at = now

    doc.processing_status = parsed_doc.processing_status
    doc.page_count = page_count
    doc.error_message = (
        "; ".join(parsed_doc.warnings)
        if parsed_doc.processing_status in {"failed", "needs_ocr"} and parsed_doc.warnings
        else None
    )
    doc.updated_at = now

    db.commit()
    db.refresh(doc)
    return _to_document_metadata(doc)


@router.post(
    "/api/v2/projects/{project_id}/documents",
    response_model=DocumentMetadata,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    project_id: str,
    file: UploadFile = File(...),
    document_type: DocumentType = Form(...),
    contractor_id: str | None = Form(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DocumentMetadata:
    """Upload, validate, hash, persist, and parse a project or contractor document."""
    _require_project(db, project_id)

    normalized_contractor_id = contractor_id.strip() if contractor_id else None
    if normalized_contractor_id:
        contractor = db.get(V2Contractor, normalized_contractor_id)
        if contractor is None or contractor.project_id != project_id:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="INVALID_CONTRACTOR_ASSOCIATION",
                message="Contractor does not exist in the specified project.",
            )

    content = await file.read()
    existing_bytes = (
        db.scalar(
            select(func.coalesce(func.sum(V2UploadedDocument.size_bytes), 0)).where(
                V2UploadedDocument.project_id == project_id
            )
        )
        or 0
    )

    safe_name, ext, media_type = validate_upload_bytes(
        filename=file.filename or "document",
        content=content,
        settings=settings,
        existing_project_bytes=int(existing_bytes),
    )
    content_hash = compute_sha256(content)
    doc_id = f"doc_{uuid.uuid4().hex[:12]}"

    rel_path, _ = save_uploaded_bytes(
        storage_root=settings.storage_root,
        project_id=project_id,
        document_id=doc_id,
        extension=ext,
        content=content,
    )

    now = datetime.now(UTC)
    doc_record = V2UploadedDocument(
        id=doc_id,
        project_id=project_id,
        contractor_id=normalized_contractor_id,
        original_filename=safe_name,
        storage_path=rel_path,
        document_type=document_type,
        media_type=media_type,
        size_bytes=len(content),
        processing_status="pending",
        content_hash=content_hash,
        page_count=None,
        error_message=None,
        created_at=now,
        updated_at=now,
    )
    db.add(doc_record)
    db.commit()
    db.refresh(doc_record)

    return _process_and_persist_document(db, doc_record, settings, use_cache=True)


@router.get("/api/v2/projects/{project_id}/documents", response_model=list[DocumentMetadata])
def list_project_documents(
    project_id: str,
    db: Session = Depends(get_db),
) -> list[DocumentMetadata]:
    """List all documents uploaded for a tender project."""
    _require_project(db, project_id)
    stmt = (
        select(V2UploadedDocument)
        .where(V2UploadedDocument.project_id == project_id)
        .order_by(V2UploadedDocument.created_at.asc())
    )
    docs = db.scalars(stmt).all()
    return [_to_document_metadata(doc) for doc in docs]


@router.get("/api/v2/documents/{document_id}", response_model=DocumentMetadata)
def get_document_metadata(
    document_id: str,
    db: Session = Depends(get_db),
) -> DocumentMetadata:
    """Retrieve metadata and processing status for an uploaded document."""
    doc = _require_document(db, document_id)
    return _to_document_metadata(doc)


@router.get("/api/v2/documents/{document_id}/content")
def download_document_content(
    document_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> FileResponse:
    """Serve the original uploaded document bytes for a valid stored record."""
    doc = _require_document(db, document_id)
    abs_path = resolve_safe_storage_path(settings.storage_root, doc.storage_path)
    if not abs_path.is_file():
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="DOCUMENT_FILE_MISSING",
            message="Stored document file could not be found.",
        )
    return FileResponse(
        path=abs_path,
        media_type=doc.media_type,
        filename=doc.original_filename,
    )


@router.get("/api/v2/documents/{document_id}/parsed", response_model=ParsedDocument)
def get_parsed_document(
    document_id: str,
    db: Session = Depends(get_db),
) -> ParsedDocument:
    """Return the persisted ParsedDocument JSON for an uploaded document."""
    _require_document(db, document_id)
    parsed = db.scalar(select(V2ParsedDocument).where(V2ParsedDocument.document_id == document_id))
    if parsed is None:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="PARSED_DOCUMENT_NOT_FOUND",
            message=f"No parsed output exists yet for document '{document_id}'.",
        )
    return ParsedDocument.model_validate(parsed.parsed_payload)


@router.post("/api/v2/documents/{document_id}/process", response_model=DocumentMetadata)
def reprocess_document(
    document_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DocumentMetadata:
    """Re-run document parsing (e.g., to retry a failed or needs_ocr document)."""
    doc = _require_document(db, document_id)
    return _process_and_persist_document(db, doc, settings, use_cache=False)
