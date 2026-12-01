"""Database persistence tests for IntelliBid 2.0 against PostgreSQL."""

from __future__ import annotations

import uuid

from backend.database import check_db_connection, create_db_engine, create_session_factory, init_db
from backend.models import (
    Project,
    V2Contractor,
    V2ParsedDocument,
    V2UploadedDocument,
)
from core.config import get_settings


def test_database_connectivity_and_non_destructive_init() -> None:
    """Verify PostgreSQL connectivity and idempotent table initialization."""
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    try:
        init_db(engine)
        assert check_db_connection(engine) is True
    finally:
        engine.dispose()


def test_persist_and_retrieve_across_sessions() -> None:
    """Verify project, contractor, document, and parsed payload survive new DB sessions."""
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    session_factory = create_session_factory(engine)

    proj_id = f"proj_{uuid.uuid4().hex[:12]}"
    contractor_id = f"ctr_{uuid.uuid4().hex[:12]}"
    doc_id = f"doc_{uuid.uuid4().hex[:12]}"
    parsed_id = f"prs_{uuid.uuid4().hex[:12]}"

    try:
        with session_factory() as session:
            project = Project(
                id=proj_id,
                name="Persistence Smoke Dam",
                category="Dams",
                procurement_type="government",
                description="Test persistence across sessions",
                currency="INR",
            )
            contractor = V2Contractor(
                id=contractor_id,
                project_id=proj_id,
                name="Bharat Civil Works",
            )
            uploaded_doc = V2UploadedDocument(
                id=doc_id,
                project_id=proj_id,
                contractor_id=contractor_id,
                original_filename="bid_doc.pdf",
                storage_path=f"projects/{proj_id}/documents/{doc_id}.pdf",
                document_type="bid",
                media_type="application/pdf",
                size_bytes=2048,
                processing_status="completed",
                content_hash="sha256_test_hash",
                page_count=2,
            )
            parsed_doc = V2ParsedDocument(
                id=parsed_id,
                document_id=doc_id,
                content_hash="sha256_test_hash",
                parser_version="1.0.0",
                processing_status="completed",
                parsed_payload={
                    "document_id": doc_id,
                    "content_hash": "sha256_test_hash",
                    "text_segments": [
                        {
                            "segment_id": "seg_1",
                            "text": "Spillway excavation included",
                            "kind": "paragraph",
                            "source": {
                                "document_id": doc_id,
                                "filename": "bid_doc.pdf",
                                "page_no": 1,
                                "source_text": "Spillway excavation included",
                            },
                        }
                    ],
                    "warnings": [],
                    "parser_version": "1.0.0",
                    "processing_status": "completed",
                },
                warnings=[],
            )
            session.add_all([project, contractor, uploaded_doc, parsed_doc])
            session.commit()

        with session_factory() as read_session:
            loaded_project = read_session.get(Project, proj_id)
            loaded_doc = read_session.get(V2UploadedDocument, doc_id)
            loaded_parsed = read_session.get(V2ParsedDocument, parsed_id)

            assert loaded_project is not None
            assert loaded_project.name == "Persistence Smoke Dam"
            assert loaded_doc is not None
            assert loaded_doc.content_hash == "sha256_test_hash"
            assert loaded_parsed is not None
            assert loaded_parsed.parsed_payload["text_segments"][0]["source"]["page_no"] == 1
    finally:
        with session_factory() as cleanup_session:
            parsed_obj = cleanup_session.get(V2ParsedDocument, parsed_id)
            if parsed_obj is not None:
                cleanup_session.delete(parsed_obj)
            doc_obj = cleanup_session.get(V2UploadedDocument, doc_id)
            if doc_obj is not None:
                cleanup_session.delete(doc_obj)
            ctr_obj = cleanup_session.get(V2Contractor, contractor_id)
            if ctr_obj is not None:
                cleanup_session.delete(ctr_obj)
            proj_obj = cleanup_session.get(Project, proj_id)
            if proj_obj is not None:
                cleanup_session.delete(proj_obj)
            cleanup_session.commit()
        engine.dispose()
