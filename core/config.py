"""Centralized configuration for IntelliBid 2.0."""

from __future__ import annotations

import os
import shutil
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus, urlsplit, urlunsplit

from dotenv import load_dotenv
from pydantic import BaseModel, Field, SecretStr

REPO_ROOT = Path(__file__).resolve().parent.parent


def _parse_extensions(raw: str | None) -> tuple[str, ...]:
    """Parse comma-separated allowed file extensions into normalized lowercase tuple."""
    if not raw:
        return (".pdf", ".xlsx", ".xls", ".csv")
    items = []
    for part in raw.split(","):
        cleaned = part.strip().lower()
        if not cleaned:
            continue
        if not cleaned.startswith("."):
            cleaned = f".{cleaned}"
        items.append(cleaned)
    return tuple(items) if items else (".pdf", ".xlsx", ".xls", ".csv")


def _parse_bool(raw: str | None, *, default: bool) -> bool:
    """Parse boolean environment flags cleanly."""
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _build_database_url() -> str:
    """Build SQLAlchemy PostgreSQL connection URL from environment variables."""
    explicit = os.getenv("DATABASE_URL")
    if explicit and explicit.strip():
        return explicit.strip()

    user = quote_plus(os.getenv("POSTGRES_USER", "intellibid"))
    password = quote_plus(os.getenv("POSTGRES_PASSWORD", "change_me_local"))
    host = os.getenv("POSTGRES_HOST", "127.0.0.1")
    port = os.getenv("POSTGRES_PORT", "5432")
    db_name = os.getenv("POSTGRES_DB", "intellibid")
    return f"postgresql+psycopg://{user}:{password}@{host}:{port}/{db_name}"


def _detect_ocr_available(tesseract_cmd: str | None) -> bool:
    """Return True if a Tesseract binary is configured and executable."""
    if tesseract_cmd:
        candidate = Path(tesseract_cmd)
        return candidate.is_file() or shutil.which(tesseract_cmd) is not None
    return shutil.which("tesseract") is not None


def _redact_database_url(url: str) -> str:
    """Return database URL with password replaced by asterisks for safe diagnostics."""
    parsed = urlsplit(url)
    if parsed.password is None:
        return url
    user = parsed.username or ""
    host = parsed.hostname or ""
    port = f":{parsed.port}" if parsed.port else ""
    netloc = f"{user}:***@{host}{port}" if user else f"***@{host}{port}"
    return urlunsplit((parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment))


class Settings(BaseModel):
    """Application settings loaded from environment variables and .env."""

    database_url: str
    storage_root: Path = Path("storage")
    cache_dir: Path = Path("storage/cache")
    max_file_size_bytes: int = Field(default=25 * 1024 * 1024, gt=0)
    max_project_upload_bytes: int = Field(default=250 * 1024 * 1024, gt=0)
    max_contractors_per_project: int = Field(default=25, gt=0)
    allowed_extensions: tuple[str, ...] = (".pdf", ".xlsx", ".xls", ".csv")
    max_spreadsheet_rows: int = Field(default=50000, gt=0)
    max_spreadsheet_cells: int = Field(default=1000000, gt=0)
    frontend_origin: str = "http://127.0.0.1:5173"
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, gt=0, le=65535)
    llm_provider: str = "ollama"
    llm_api_key: SecretStr | None = None
    llm_model: str = "qwen3:4b"
    llm_base_url: str = "http://127.0.0.1:11434"
    llm_timeout_seconds: int = Field(default=300, gt=0)
    llm_max_retries: int = Field(default=2, ge=0)
    llm_temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    llm_cache_enabled: bool = True
    llm_context_size: int = Field(default=8192, ge=512)
    tesseract_cmd: str | None = None
    ocr_available: bool = False

    @property
    def llm_requires_api_key(self) -> bool:
        """Return False for local Ollama inference and True for hosted providers."""
        return self.llm_provider.strip().lower() != "ollama"

    @classmethod
    def from_env(cls, *, load_dotenv_file: bool = True) -> Settings:
        """Load centralized configuration from environment variables and optional .env file."""
        if load_dotenv_file:
            env_path = REPO_ROOT / ".env"
            if env_path.is_file():
                load_dotenv(env_path, override=False)

        raw_key = os.getenv("LLM_API_KEY")
        llm_api_key = SecretStr(raw_key.strip()) if raw_key and raw_key.strip() else None
        tesseract_cmd = (os.getenv("TESSERACT_CMD") or "").strip() or None
        llm_provider = (os.getenv("LLM_PROVIDER") or "").strip() or "ollama"
        llm_model = (os.getenv("LLM_MODEL") or "").strip() or "qwen3:4b"
        llm_base_url = (os.getenv("LLM_BASE_URL") or "").strip() or "http://127.0.0.1:11434"

        return cls(
            database_url=_build_database_url(),
            storage_root=Path(os.getenv("STORAGE_ROOT", "storage")),
            cache_dir=Path(os.getenv("CACHE_DIR", "storage/cache")),
            max_file_size_bytes=int(os.getenv("MAX_FILE_SIZE_BYTES", str(25 * 1024 * 1024))),
            max_project_upload_bytes=int(
                os.getenv("MAX_PROJECT_UPLOAD_BYTES", str(250 * 1024 * 1024))
            ),
            max_contractors_per_project=int(os.getenv("MAX_CONTRACTORS_PER_PROJECT", "25")),
            allowed_extensions=_parse_extensions(os.getenv("ALLOWED_EXTENSIONS")),
            frontend_origin=os.getenv("FRONTEND_ORIGIN", "http://127.0.0.1:5173"),
            api_host=os.getenv("API_HOST", "127.0.0.1"),
            api_port=int(os.getenv("API_PORT", "8000")),
            llm_provider=llm_provider,
            llm_api_key=llm_api_key,
            llm_model=llm_model,
            llm_base_url=llm_base_url.rstrip("/"),
            llm_timeout_seconds=int(os.getenv("LLM_TIMEOUT_SECONDS", "300")),
            llm_max_retries=int(os.getenv("LLM_MAX_RETRIES", "2")),
            llm_temperature=float(os.getenv("LLM_TEMPERATURE", "0")),
            llm_cache_enabled=_parse_bool(os.getenv("LLM_CACHE_ENABLED"), default=True),
            llm_context_size=int(os.getenv("LLM_CONTEXT_SIZE", "8192")),
            tesseract_cmd=tesseract_cmd,
            ocr_available=_detect_ocr_available(tesseract_cmd),
        )

    def safe_diagnostics(self) -> dict[str, Any]:
        """Return non-secret configuration diagnostics safe for logs or health checks."""
        return {
            "database_url": _redact_database_url(self.database_url),
            "storage_root": str(self.storage_root),
            "cache_dir": str(self.cache_dir),
            "max_file_size_bytes": self.max_file_size_bytes,
            "max_project_upload_bytes": self.max_project_upload_bytes,
            "max_contractors_per_project": self.max_contractors_per_project,
            "allowed_extensions": list(self.allowed_extensions),
            "frontend_origin": self.frontend_origin,
            "api_host": self.api_host,
            "api_port": self.api_port,
            "ocr_available": self.ocr_available,
            "llm_provider": self.llm_provider,
            "llm_model": self.llm_model,
            "llm_base_url": self.llm_base_url,
            "llm_api_key_configured": self.llm_api_key is not None,
            "llm_requires_api_key": self.llm_requires_api_key,
            "llm_timeout_seconds": self.llm_timeout_seconds,
            "llm_max_retries": self.llm_max_retries,
            "llm_temperature": self.llm_temperature,
            "llm_cache_enabled": self.llm_cache_enabled,
            "llm_context_size": self.llm_context_size,
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings.from_env()
