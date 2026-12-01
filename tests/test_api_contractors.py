"""API tests for IntelliBid V2 contractor management and 25-contractor limit."""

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
    db_path = tmp_path / "test_contractors.db"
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


def _create_project(client: TestClient, name: str = "Water Treatment Plant") -> str:
    """Create a project and return its project_id."""
    resp = client.post(
        "/api/v2/projects",
        json={
            "name": name,
            "category": "Water infrastructure",
            "procurement_type": "government",
        },
    )
    assert resp.status_code == 201
    return resp.json()["project_id"]


def test_add_and_retrieve_contractors(client: TestClient) -> None:
    """Verify adding and listing contractors within a project."""
    project_id = _create_project(client)

    add_resp = client.post(
        f"/api/v2/projects/{project_id}/contractors",
        json={"name": "Larsen Civil Builders"},
    )
    assert add_resp.status_code == 201
    assert add_resp.json()["name"] == "Larsen Civil Builders"
    assert add_resp.json()["project_id"] == project_id

    list_resp = client.get(f"/api/v2/projects/{project_id}/contractors")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1


def test_enforce_25_contractor_limit_and_reject_26th(client: TestClient) -> None:
    """Verify 25 contractors are accepted and the 26th is rejected."""
    project_id = _create_project(client)

    for idx in range(1, 26):
        resp = client.post(
            f"/api/v2/projects/{project_id}/contractors",
            json={"name": f"Contractor {idx}"},
        )
        assert resp.status_code == 201, f"Failed on contractor {idx}: {resp.text}"

    list_resp = client.get(f"/api/v2/projects/{project_id}/contractors")
    assert len(list_resp.json()) == 25

    resp_26 = client.post(
        f"/api/v2/projects/{project_id}/contractors",
        json={"name": "Contractor 26"},
    )
    assert resp_26.status_code in (400, 409, 422)
    assert resp_26.json()["error"]["code"] == "CONTRACTOR_LIMIT_EXCEEDED"


def test_reject_unknown_project_for_contractor_routes(client: TestClient) -> None:
    """Verify contractor endpoints return 404 for unknown project references."""
    post_resp = client.post(
        "/api/v2/projects/proj_missing/contractors",
        json={"name": "Test Contractor"},
    )
    assert post_resp.status_code == 404
    assert post_resp.json()["error"]["code"] == "PROJECT_NOT_FOUND"

    get_resp = client.get("/api/v2/projects/proj_missing/contractors")
    assert get_resp.status_code == 404
    assert get_resp.json()["error"]["code"] == "PROJECT_NOT_FOUND"
