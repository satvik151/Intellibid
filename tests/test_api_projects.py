"""API tests for IntelliBid V2 project and health endpoints."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.database import create_db_engine, create_session_factory, get_db, init_db
from backend.main import create_app
from core.config import Settings


@pytest.fixture()
def client(tmp_path: Path):
    """Create a FastAPI TestClient backed by an isolated temporary database and storage."""
    db_path = tmp_path / "test_projects.db"
    settings = Settings(
        database_url=f"sqlite:///{db_path}",
        storage_root=tmp_path / "storage",
        cache_dir=tmp_path / "storage" / "cache",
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

    with TestClient(app) as test_client:
        yield test_client

    engine.dispose()


def test_health_endpoint(client: TestClient) -> None:
    """Verify V2 health endpoint reports healthy status and database connectivity."""
    resp = client.get("/api/v2/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database_connected"] is True
    assert body["max_contractors_per_project"] == 25


def test_create_list_retrieve_and_update_project(client: TestClient) -> None:
    """Verify creating, retrieving, listing, and patching a valid project."""
    create_resp = client.post(
        "/api/v2/projects",
        json={
            "name": "District Hospital Block B",
            "category": "Hospitals",
            "procurement_type": "government",
            "description": "Civil & MEP tender",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    project_id = created["project_id"]
    assert created["name"] == "District Hospital Block B"
    assert created["currency"] == "INR"

    get_resp = client.get(f"/api/v2/projects/{project_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["project_id"] == project_id

    list_resp = client.get("/api/v2/projects")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    patch_resp = client.patch(
        f"/api/v2/projects/{project_id}",
        json={"description": "Updated civil & MEP scope"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["description"] == "Updated civil & MEP scope"


def test_reject_invalid_project_and_unknown_project_404(client: TestClient) -> None:
    """Verify invalid project payloads return structured error and unknown IDs return 404."""
    bad_resp = client.post(
        "/api/v2/projects",
        json={
            "name": "   ",
            "category": "Bridges",
            "procurement_type": "invalid",
        },
    )
    assert bad_resp.status_code == 422
    assert "error" in bad_resp.json()
    assert "code" in bad_resp.json()["error"]

    missing_resp = client.get("/api/v2/projects/proj_does_not_exist")
    assert missing_resp.status_code == 404
    assert missing_resp.json()["error"]["code"] == "PROJECT_NOT_FOUND"
