"""API tests for IntelliBid V2 document upload, security validation, and parsing."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path

import fitz
import openpyxl
import pytest
from fastapi.testclient import TestClient

from backend.database import create_db_engine, create_session_factory, get_db, init_db
from backend.main import create_app
from core.config import Settings


def _make_pdf_bytes(text: str = "Tender Scope: Supply and lay M30 concrete.") -> bytes:
    """Create valid synthetic PDF bytes in memory."""
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def _make_xlsx_bytes() -> bytes:
    """Create valid synthetic XLSX bytes in memory."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "BOQ"
    ws.append(["Item No", "Description", "Quantity", "Unit", "Rate"])
    ws.append(["1", "PCC 1:4:8", 100, "cum", 4200])
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


@pytest.fixture()
def test_env(tmp_path: Path):
    """Create TestClient and settings with small max file size for limit testing."""
    db_path = tmp_path / "test_uploads.db"
    settings = Settings(
        database_url=f"sqlite:///{db_path}",
        storage_root=tmp_path / "storage",
        cache_dir=tmp_path / "storage" / "cache",
        max_file_size_bytes=512 * 1024,
        max_project_upload_bytes=2 * 1024 * 1024,
    )
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    session_factory = create_session_factory(engine)

    def _override_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app = create_app(settings_override=settings, init_database_on_startup=False)
    app.dependency_overrides[get_db] = _override_db

    with TestClient(app) as client:
        yield client, settings

    engine.dispose()


def _create_project(client: TestClient, name: str) -> str:
    resp = client.post(
        "/api/v2/projects",
        json={
            "name": name,
            "category": "Roads and highways",
            "procurement_type": "government",
        },
    )
    assert resp.status_code == 201
    return resp.json()["project_id"]


def _create_contractor(client: TestClient, project_id: str, name: str) -> str:
    resp = client.post(
        f"/api/v2/projects/{project_id}/contractors",
        json={"name": name},
    )
    assert resp.status_code == 201
    return resp.json()["contractor_id"]


def test_upload_valid_pdf_and_xlsx_preserves_hash_metadata_and_parsed_output(test_env) -> None:
    """Verify valid PDF and XLSX uploads store hashes, metadata, content, and parsed segments."""
    client, settings = test_env
    project_id = _create_project(client, "Highway Phase 1")
    contractor_id = _create_contractor(client, project_id, "Alpha Infra")

    pdf_bytes = _make_pdf_bytes("Bid Offer: M30 concrete included at Rs. 7,500/cum.")
    expected_pdf_hash = hashlib.sha256(pdf_bytes).hexdigest()

    pdf_resp = client.post(
        f"/api/v2/projects/{project_id}/documents",
        data={"document_type": "bid", "contractor_id": contractor_id},
        files={"file": ("alpha_bid.pdf", pdf_bytes, "application/pdf")},
    )
    assert pdf_resp.status_code == 201
    pdf_meta = pdf_resp.json()
    assert pdf_meta["content_hash"] == expected_pdf_hash
    assert pdf_meta["processing_status"] == "completed"
    assert pdf_meta["page_count"] == 1
    assert pdf_meta["contractor_id"] == contractor_id

    doc_id = pdf_meta["document_id"]
    content_resp = client.get(f"/api/v2/documents/{doc_id}/content")
    assert content_resp.status_code == 200
    assert content_resp.content == pdf_bytes

    parsed_resp = client.get(f"/api/v2/documents/{doc_id}/parsed")
    assert parsed_resp.status_code == 200
    parsed = parsed_resp.json()
    assert parsed["text_segments"][0]["source"]["page_no"] == 1

    xlsx_bytes = _make_xlsx_bytes()
    xlsx_resp = client.post(
        f"/api/v2/projects/{project_id}/documents",
        data={"document_type": "boq"},
        files={
            "file": (
                "master_boq.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert xlsx_resp.status_code == 201
    xlsx_meta = xlsx_resp.json()
    assert xlsx_meta["processing_status"] == "completed"

    xlsx_parsed = client.get(f"/api/v2/documents/{xlsx_meta['document_id']}/parsed").json()
    assert xlsx_parsed["text_segments"][0]["source"]["sheet_name"] == "BOQ"
    assert xlsx_parsed["text_segments"][0]["source"]["page_no"] is None

    list_resp = client.get(f"/api/v2/projects/{project_id}/documents")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 2
    assert (settings.storage_root / "projects" / project_id / "parsed" / f"{doc_id}.json").is_file()


def test_upload_rejects_unsupported_empty_oversized_and_traversal_filenames(test_env) -> None:
    """Verify security and validation checks on uploaded documents."""
    client, settings = test_env
    project_id = _create_project(client, "School Building")

    # Unsupported extension
    bad_ext = client.post(
        f"/api/v2/projects/{project_id}/documents",
        data={"document_type": "tender"},
        files={"file": ("script.exe", b"MZbinary", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400
    assert bad_ext.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"

    # Empty file
    empty_resp = client.post(
        f"/api/v2/projects/{project_id}/documents",
        data={"document_type": "tender"},
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert empty_resp.status_code == 400
    assert empty_resp.json()["error"]["code"] == "EMPTY_FILE"

    # Oversized file
    oversized = b"%PDF-1.4\n" + (b"0" * (settings.max_file_size_bytes + 100))
    big_resp = client.post(
        f"/api/v2/projects/{project_id}/documents",
        data={"document_type": "tender"},
        files={"file": ("huge.pdf", oversized, "application/pdf")},
    )
    assert big_resp.status_code == 413
    assert big_resp.json()["error"]["code"] == "FILE_TOO_LARGE"

    # Spoofed extension (non-PDF bytes claiming .pdf)
    spoof_resp = client.post(
        f"/api/v2/projects/{project_id}/documents",
        data={"document_type": "tender"},
        files={"file": ("fake.pdf", b"not actually a pdf", "application/pdf")},
    )
    assert spoof_resp.status_code == 400
    assert spoof_resp.json()["error"]["code"] == "INVALID_DOCUMENT"

    # Path traversal attempt in filename is sanitized and stored inside storage_root
    pdf_bytes = _make_pdf_bytes("Traversal safe check")
    trav_resp = client.post(
        f"/api/v2/projects/{project_id}/documents",
        data={"document_type": "tender"},
        files={"file": ("../../etc/passwd/../../../tender.pdf", pdf_bytes, "application/pdf")},
    )
    assert trav_resp.status_code == 201
    meta = trav_resp.json()
    assert ".." not in meta["original_filename"]
    assert "/" not in meta["original_filename"]
    assert "\\" not in meta["original_filename"]
    assert meta["original_filename"] == "tender.pdf"


def test_upload_rejects_cross_project_contractor_and_supports_reprocess(test_env) -> None:
    """Verify cross-project contractor assignment fails and reprocess endpoint works."""
    client, _ = test_env
    project_a = _create_project(client, "Project A")
    project_b = _create_project(client, "Project B")
    contractor_b = _create_contractor(client, project_b, "Contractor B")

    pdf_bytes = _make_pdf_bytes("Cross project bid submission with concrete works.")
    cross_resp = client.post(
        f"/api/v2/projects/{project_a}/documents",
        data={"document_type": "bid", "contractor_id": contractor_b},
        files={"file": ("bid.pdf", pdf_bytes, "application/pdf")},
    )
    assert cross_resp.status_code in (400, 403, 404)
    assert cross_resp.json()["error"]["code"] == "INVALID_CONTRACTOR_ASSOCIATION"

    # Valid upload then explicit reprocess
    ok_resp = client.post(
        f"/api/v2/projects/{project_b}/documents",
        data={"document_type": "bid", "contractor_id": contractor_b},
        files={"file": ("bid.pdf", pdf_bytes, "application/pdf")},
    )
    assert ok_resp.status_code == 201
    doc_id = ok_resp.json()["document_id"]

    reprocess_resp = client.post(f"/api/v2/documents/{doc_id}/process")
    assert reprocess_resp.status_code == 200
    assert reprocess_resp.json()["processing_status"] == "completed"


def test_upload_csv_and_cache_reuse_preserves_distinct_document_references(test_env) -> None:
    """Verify CSV upload works and identical file uploads reuse cache with distinct metadata."""
    client, _ = test_env
    project_id = _create_project(client, "Canal Lining")

    csv_bytes = b"Item No,Description,Quantity,Unit,Rate\n1,M20 Canal Lining,200,cum,4800\n"
    csv_resp = client.post(
        f"/api/v2/projects/{project_id}/documents",
        data={"document_type": "boq"},
        files={"file": ("canal_boq.csv", csv_bytes, "text/csv")},
    )
    assert csv_resp.status_code == 201
    assert csv_resp.json()["processing_status"] == "completed"

    pdf_bytes = _make_pdf_bytes("Identical tender specification document text.")
    first_resp = client.post(
        f"/api/v2/projects/{project_id}/documents",
        data={"document_type": "tender"},
        files={"file": ("tender_v1.pdf", pdf_bytes, "application/pdf")},
    )
    second_resp = client.post(
        f"/api/v2/projects/{project_id}/documents",
        data={"document_type": "tender"},
        files={"file": ("tender_v2.pdf", pdf_bytes, "application/pdf")},
    )
    assert first_resp.status_code == 201
    assert second_resp.status_code == 201
    doc2_id = second_resp.json()["document_id"]
    parsed2 = client.get(f"/api/v2/documents/{doc2_id}/parsed").json()
    assert parsed2["document_id"] == doc2_id
    assert parsed2["text_segments"][0]["source"]["document_id"] == doc2_id
    assert parsed2["text_segments"][0]["source"]["filename"] == "tender_v2.pdf"
