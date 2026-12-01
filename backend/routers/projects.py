"""V2 project endpoints for IntelliBid."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.errors import AppError
from backend.models import Project
from core.contracts_v2 import ProjectCreate, ProjectRead, ProjectUpdate

router = APIRouter(prefix="/api/v2/projects", tags=["projects"])


def _to_project_read(project: Project) -> ProjectRead:
    """Map a Project ORM instance to a ProjectRead contract."""
    return ProjectRead(
        project_id=project.id,
        name=project.name,
        category=project.category,
        procurement_type=project.procurement_type,  # type: ignore[arg-type]
        description=project.description,
        currency=project.currency,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)) -> ProjectRead:
    """Create a new tender analysis project."""
    now = datetime.now(UTC)
    project = Project(
        id=f"proj_{uuid.uuid4().hex[:12]}",
        name=payload.name,
        category=payload.category,
        procurement_type=payload.procurement_type,
        description=payload.description,
        currency=payload.currency,
        created_at=now,
        updated_at=now,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return _to_project_read(project)


@router.get("", response_model=list[ProjectRead])
def list_projects(db: Session = Depends(get_db)) -> list[ProjectRead]:
    """List all tender analysis projects ordered by creation time descending."""
    stmt = select(Project).order_by(Project.created_at.desc())
    projects = db.scalars(stmt).all()
    return [_to_project_read(proj) for proj in projects]


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(project_id: str, db: Session = Depends(get_db)) -> ProjectRead:
    """Retrieve a single tender analysis project by ID."""
    project = db.get(Project, project_id)
    if project is None:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="PROJECT_NOT_FOUND",
            message=f"Project '{project_id}' was not found.",
        )
    return _to_project_read(project)


@router.patch("/{project_id}", response_model=ProjectRead)
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    db: Session = Depends(get_db),
) -> ProjectRead:
    """Partially update an existing tender analysis project."""
    project = db.get(Project, project_id)
    if project is None:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="PROJECT_NOT_FOUND",
            message=f"Project '{project_id}' was not found.",
        )

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(project, field, value)
    project.updated_at = datetime.now(UTC)

    db.commit()
    db.refresh(project)
    return _to_project_read(project)
