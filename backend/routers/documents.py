"""V2 document upload, inspection, download, and parsing endpoints."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.dependencies import get_app_settings
from backend.errors import AppError
from backend.models import (
    Project,
    V2Contractor,
    V2ParsedDocument,
    V2StageLock,
    V2UploadedDocument,
)
from backend.services.storage import (
    adapt_cached_parsed_document,
    compute_sha256,
    resolve_safe_storage_path,
    save_parsed_artifact,
    save_uploaded_bytes,
    validate_upload_bytes,
)
from core.config import Settings
from core.contracts_v2 import DocumentMetadata, DocumentType, ParsedDocument, WorkbookSummary
from core.contracts_v2_eval import BOQItem
from core.extraction.boq_extractor import extract_boq_items_from_documents
from core.parsing.document_parser import parse_document

router = APIRouter(tags=["documents"])


def _is_doc_stage_locked(db: Session, doc: V2UploadedDocument) -> bool:
    """Return True if document is restricted to the financial stage and not yet unlocked."""
    lock = db.get(V2StageLock, doc.project_id)
    if lock is None or lock.financial_stage_unlocked:
        return False
    restricted = set(lock.stage_payload.get("restricted_document_ids", []))
    return doc.id in restricted


def _assert_document_unlocked(db: Session, doc: V2UploadedDocument) -> None:
    """Reject access to restricted financial bids prior to authorized stage unlock."""
    if _is_doc_stage_locked(db, doc):
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="FINANCIAL_STAGE_LOCKED",
            message=(
                "Financial submission is locked pending authorized completion of "
                "technical evaluation stage."
            ),
        )


def _to_document_metadata(
    doc: V2UploadedDocument,
    *,
    parsed_doc: ParsedDocument | None = None,
    stage_restricted: bool = False,
) -> DocumentMetadata:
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
        detected_format=parsed_doc.detected_format if parsed_doc else None,
        document_role=parsed_doc.document_role if parsed_doc else None,
        workbook_summary=parsed_doc.workbook_summary if parsed_doc else None,
        stage_restricted=stage_restricted,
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

    _sync_workbook_counts(parsed_doc)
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
    return _to_document_metadata(doc, parsed_doc=parsed_doc, stage_restricted=False)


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
    stage_restricted: bool = Form(default=False),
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

    if stage_restricted:
        lock = db.get(V2StageLock, project_id)
        if lock is None:
            lock = V2StageLock(
                project_id=project_id,
                current_stage="technical_review",
                financial_stage_unlocked=False,
                stage_payload={"restricted_document_ids": [doc_id]},
            )
            db.add(lock)
        elif not lock.financial_stage_unlocked:
            restricted = list(lock.stage_payload.get("restricted_document_ids", []))
            if doc_id not in restricted:
                restricted.append(doc_id)
            lock.stage_payload = {**lock.stage_payload, "restricted_document_ids": restricted}
        db.commit()
        db.refresh(doc_record)
        return _to_document_metadata(
            doc_record,
            stage_restricted=(lock is None or not lock.financial_stage_unlocked),
        )

    db.commit()
    db.refresh(doc_record)

    return _process_and_persist_document(db, doc_record, settings, use_cache=True)


def _document_metadata_with_context(
    db: Session,
    doc: V2UploadedDocument,
) -> DocumentMetadata:
    """Resolve stage lock and unlocked parsed metadata for a document."""
    restricted = _is_doc_stage_locked(db, doc)
    parsed_doc: ParsedDocument | None = None
    if not restricted:
        parsed_row = db.scalar(
            select(V2ParsedDocument).where(V2ParsedDocument.document_id == doc.id)
        )
        if parsed_row is not None:
            parsed_doc = ParsedDocument.model_validate(parsed_row.parsed_payload)
    return _to_document_metadata(doc, parsed_doc=parsed_doc, stage_restricted=restricted)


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
    return [_document_metadata_with_context(db, doc) for doc in docs]


@router.get("/api/v2/documents/{document_id}", response_model=DocumentMetadata)
def get_document_metadata(
    document_id: str,
    db: Session = Depends(get_db),
) -> DocumentMetadata:
    """Retrieve metadata and processing status for an uploaded document."""
    doc = _require_document(db, document_id)
    return _document_metadata_with_context(db, doc)


@router.get("/api/v2/documents/{document_id}/content")
def download_document_content(
    document_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> FileResponse:
    """Serve the original uploaded document bytes for a valid stored record."""
    doc = _require_document(db, document_id)
    _assert_document_unlocked(db, doc)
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
    doc = _require_document(db, document_id)
    _assert_document_unlocked(db, doc)
    parsed = db.scalar(select(V2ParsedDocument).where(V2ParsedDocument.document_id == document_id))
    if parsed is None:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="PARSED_DOCUMENT_NOT_FOUND",
            message=f"No parsed output exists yet for document '{document_id}'.",
        )
    return ParsedDocument.model_validate(parsed.parsed_payload)


def _sync_workbook_counts(parsed_doc: ParsedDocument) -> None:
    """Populate WorkbookSummary row-classification counts from BOQ extraction."""
    if parsed_doc.workbook_summary is None:
        return
    items, _ = extract_boq_items_from_documents([parsed_doc])
    parsed_doc.workbook_summary.work_item_count = sum(
        1 for i in items if i.row_classification == "work_item"
    )
    parsed_doc.workbook_summary.section_heading_count = sum(
        1 for i in items if i.row_classification == "section_heading"
    )
    parsed_doc.workbook_summary.ambiguous_row_count = sum(
        1 for i in items if i.row_classification == "requires_review"
    )


@router.get("/api/v2/documents/{document_id}/workbook", response_model=WorkbookSummary)
def get_document_workbook_summary(
    document_id: str,
    db: Session = Depends(get_db),
) -> WorkbookSummary:
    """Return structural workbook metadata for an Excel/BOQ upload."""
    doc = _require_document(db, document_id)
    _assert_document_unlocked(db, doc)
    parsed = db.scalar(select(V2ParsedDocument).where(V2ParsedDocument.document_id == document_id))
    if parsed is None:
        raise AppError(404, "PARSED_DOCUMENT_NOT_FOUND", f"No parsed output for '{document_id}'.")
    pd_doc = ParsedDocument.model_validate(parsed.parsed_payload)
    if pd_doc.workbook_summary is None:
        raise AppError(400, "NOT_A_WORKBOOK", f"Document '{document_id}' has no workbook summary.")
    if pd_doc.workbook_summary.work_item_count == 0 and pd_doc.workbook_summary.total_rows > 0:
        _sync_workbook_counts(pd_doc)
    return pd_doc.workbook_summary


@router.get("/api/v2/documents/{document_id}/boq")
def get_document_boq_paginated(
    document_id: str,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    row_class: str | None = Query(default=None),
    search: str | None = Query(default=None),
    section: str | None = Query(default=None),
    missing_rate: bool | None = Query(default=None),
    spec: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict:
    """Return paginated and filtered BOQ items for large workbooks."""
    doc = _require_document(db, document_id)
    _assert_document_unlocked(db, doc)
    parsed = db.scalar(select(V2ParsedDocument).where(V2ParsedDocument.document_id == document_id))
    if parsed is None:
        raise AppError(404, "PARSED_DOCUMENT_NOT_FOUND", f"No parsed output for '{document_id}'.")
    pd_doc = ParsedDocument.model_validate(parsed.parsed_payload)
    items, _ = extract_boq_items_from_documents([pd_doc])
    sections = sorted(
        {i.section_path or i.section_title for i in items if (i.section_path or i.section_title)}
    )
    if row_class:
        items = [i for i in items if i.row_classification == row_class]
    if section:
        sec_l = section.strip().lower()
        items = [i for i in items if sec_l in ((i.section_path or i.section_title or "").lower())]
    if missing_rate is True:
        items = [
            i
            for i in items
            if i.row_classification == "work_item" and (i.is_blank_rate or i.estimated_rate is None)
        ]
    elif missing_rate is False:
        items = [i for i in items if i.estimated_rate is not None and not i.is_blank_rate]
    if spec:
        spec_l = spec.strip().lower()
        items = [
            i
            for i in items
            if spec_l in str(i.extracted_specs).lower() or spec_l in i.description.lower()
        ]
    if search:
        q_l = search.strip().lower()
        items = [
            i
            for i in items
            if q_l in i.description.lower()
            or q_l in (i.item_number or "").lower()
            or q_l in (i.composite_item_id or "").lower()
            or q_l in (i.section_path or "").lower()
        ]
    total = len(items)
    sliced: list[BOQItem] = items[offset : offset + limit]
    return {
        "document_id": document_id,
        "offset": offset,
        "limit": limit,
        "total_items": total,
        "sections": sections[:200],
        "items": [i.model_dump(mode="json") for i in sliced],
    }


@router.post("/api/v2/documents/{document_id}/process", response_model=DocumentMetadata)
def reprocess_document(
    document_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DocumentMetadata:
    """Re-run document parsing (e.g., to retry a failed or needs_ocr document)."""
    doc = _require_document(db, document_id)
    _assert_document_unlocked(db, doc)
    return _process_and_persist_document(db, doc, settings, use_cache=False)


@router.post(
    "/api/v2/projects/{project_id}/import-real-world-sample",
    response_model=list[DocumentMetadata],
    status_code=status.HTTP_201_CREATED,
)
def import_real_world_hospital_sample(
    project_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[DocumentMetadata]:
    """Import unmodified JSBCCL/65/2026-27 source files from the local allowlisted folder."""
    from core.config import REPO_ROOT

    _require_project(db, project_id)
    sample_dir = REPO_ROOT / "data" / "real_world" / "JSBCCL_65_2026_27"
    allowlisted = [
        ("65SBD.pdf", "tender"),
        ("BOQ_164128.xls", "boq"),
    ]
    imported: list[DocumentMetadata] = []
    for filename, doc_type in allowlisted:
        src = sample_dir / filename
        if not src.is_file():
            raise AppError(
                404,
                "REAL_WORLD_SAMPLE_MISSING",
                f"Real-world tender source file '{filename}' is not present locally.",
            )
        content = src.read_bytes()
        file_hash = compute_sha256(content)
        existing_same = db.scalar(
            select(V2UploadedDocument).where(
                V2UploadedDocument.project_id == project_id,
                V2UploadedDocument.content_hash == file_hash,
                V2UploadedDocument.document_type == doc_type,
            )
        )
        if existing_same is not None:
            imported.append(_document_metadata_with_context(db, existing_same))
            continue
        existing_bytes = (
            db.scalar(
                select(func.coalesce(func.sum(V2UploadedDocument.size_bytes), 0)).where(
                    V2UploadedDocument.project_id == project_id
                )
            )
            or 0
        )
        safe_name, ext, media_type = validate_upload_bytes(
            filename=filename,
            content=content,
            settings=settings,
            existing_project_bytes=int(existing_bytes),
        )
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
            contractor_id=None,
            original_filename=safe_name,
            storage_path=rel_path,
            document_type=doc_type,
            media_type=media_type,
            size_bytes=len(content),
            processing_status="pending",
            content_hash=compute_sha256(content),
            page_count=None,
            error_message=None,
            created_at=now,
            updated_at=now,
        )
        db.add(doc_record)
        db.commit()
        db.refresh(doc_record)
        imported.append(_process_and_persist_document(db, doc_record, settings, use_cache=True))
    return imported
