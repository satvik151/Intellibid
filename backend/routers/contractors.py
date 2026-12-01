"""V2 contractor endpoints enforcing the 25-contractor per project limit."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.dependencies import get_app_settings
from backend.errors import AppError
from backend.models import Project, V2Contractor
from core.config import Settings
from core.contracts_v2 import ContractorCreate, ContractorRead

router = APIRouter(prefix="/api/v2/projects/{project_id}/contractors", tags=["contractors"])


def _to_contractor_read(contractor: V2Contractor) -> ContractorRead:
    """Map a V2Contractor ORM instance to a ContractorRead contract."""
    return ContractorRead(
        contractor_id=contractor.id,
        project_id=contractor.project_id,
        name=contractor.name,
        created_at=contractor.created_at,
    )


def _require_project(db: Session, project_id: str) -> Project:
    """Return Project or raise structured 404 PROJECT_NOT_FOUND."""
    project = db.get(Project, project_id)
    if project is None:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="PROJECT_NOT_FOUND",
            message=f"Project '{project_id}' was not found.",
        )
    return project


@router.post("", response_model=ContractorRead, status_code=status.HTTP_201_CREATED)
def add_contractor(
    project_id: str,
    payload: ContractorCreate,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ContractorRead:
    """Add a contractor to a project while enforcing the configured maximum limit."""
    _require_project(db, project_id)

    count_stmt = select(func.count(V2Contractor.id)).where(V2Contractor.project_id == project_id)
    current_count = db.scalar(count_stmt) or 0
    if current_count >= settings.max_contractors_per_project:
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="CONTRACTOR_LIMIT_EXCEEDED",
            message=(
                f"Maximum of {settings.max_contractors_per_project} contractors per project "
                "has been reached."
            ),
        )

    contractor = V2Contractor(
        id=f"ctr_{uuid.uuid4().hex[:12]}",
        project_id=project_id,
        name=payload.name,
        created_at=datetime.now(UTC),
    )
    db.add(contractor)
    db.commit()
    db.refresh(contractor)
    return _to_contractor_read(contractor)


@router.get("", response_model=list[ContractorRead])
def list_contractors(project_id: str, db: Session = Depends(get_db)) -> list[ContractorRead]:
    """List all contractors registered under a project."""
    _require_project(db, project_id)
    stmt = (
        select(V2Contractor)
        .where(V2Contractor.project_id == project_id)
        .order_by(V2Contractor.created_at.asc())
    )
    contractors = db.scalars(stmt).all()
    return [_to_contractor_read(c) for c in contractors]
