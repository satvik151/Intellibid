"""Environment verification tests for IntelliBid milestone M0."""

import importlib
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_python_version() -> None:
    """Verify that the active Python interpreter is version 3.11 or newer."""
    assert sys.version_info >= (
        3,
        11,
    ), f"Python 3.11+ is required, found {sys.version_info.major}.{sys.version_info.minor}"


def test_required_directories_exist() -> None:
    """Verify that all required non-protected project directories exist."""
    required_dirs = [
        "backend",
        "core",
        "core/parsing",
        "core/extraction",
        "core/matching",
        "core/gaps",
        "core/llm",
        "frontend",
        "data",
        "data/master_scopes",
        "data/bids",
        "eval",
        "prompts",
        "tests",
    ]
    missing = [rel for rel in required_dirs if not (REPO_ROOT / rel).is_dir()]
    assert not missing, f"Missing required directories: {missing}"


def test_core_packages_importable() -> None:
    """Verify that core and all five of its subpackages can be imported."""
    packages = [
        "core",
        "core.parsing",
        "core.extraction",
        "core.matching",
        "core.gaps",
        "core.llm",
    ]
    for package_name in packages:
        module = importlib.import_module(package_name)
        assert module.__name__ == package_name
        assert hasattr(module, "__path__")


def test_backend_package_importable() -> None:
    """Verify that the backend package can be imported."""
    module = importlib.import_module("backend")
    assert module.__name__ == "backend"
    assert hasattr(module, "__path__")


def test_required_config_files_exist() -> None:
    """Verify that all required root configuration and documentation files exist."""
    required_files = [
        ".env.example",
        ".gitignore",
        "pyproject.toml",
        "requirements.txt",
        "docker-compose.yml",
        "AGENTS.md",
        "README.md",
    ]
    missing = [rel for rel in required_files if not (REPO_ROOT / rel).is_file()]
    assert not missing, f"Missing required configuration files: {missing}"


def test_core_never_imports_backend() -> None:
    """Enforce binding package boundary: core/ must never import from backend/."""
    core_dir = REPO_ROOT / "core"
    offenders: list[str] = []
    for py_file in core_dir.rglob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        for line_no, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("from backend") or stripped.startswith("import backend"):
                offenders.append(f"{py_file.relative_to(REPO_ROOT)}:{line_no}")
    assert not offenders, f"Forbidden core -> backend imports found: {offenders}"
