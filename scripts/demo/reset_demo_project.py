"""Safely reset ONLY synthetic DEMO projects without touching any real procurement data."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.database import create_db_engine, create_session_factory
from backend.models import Project
from core.config import get_settings

DEMO_PREFIXES = ("DEMO — ", "DEMO - ")


def reset_demo_projects() -> dict[str, object]:
    """Delete only DEMO synthetic projects from DB and storage, preserving all other projects."""
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    removed: list[dict[str, str]] = []
    preserved: list[str] = []

    with session_factory() as db:
        projects = db.query(Project).all()
        for proj in projects:
            if proj.name.startswith(DEMO_PREFIXES):
                removed.append({"project_id": proj.id, "name": proj.name})
                db.delete(proj)
                storage_dir = Path(settings.storage_root) / proj.id
                if storage_dir.exists():
                    shutil.rmtree(storage_dir, ignore_errors=True)
            else:
                preserved.append(f"{proj.id} ({proj.name})")
        db.commit()

    return {
        "removed_demo_projects": removed,
        "preserved_existing_projects": preserved,
    }


if __name__ == "__main__":
    print(json.dumps(reset_demo_projects(), indent=2))
