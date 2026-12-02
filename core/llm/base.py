"""Shared LLM client interface, disk cache, metrics, prompt loader, and test fake."""

from __future__ import annotations

import hashlib
import json
import re
from abc import ABC, abstractmethod
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, Field

from core.config import REPO_ROOT, Settings

T = TypeVar("T", bound=BaseModel)

_PROMPT_VERSION_RE = re.compile(r"<!--\s*prompt_version:\s*([^\s>]+)\s*-->")


class LLMError(Exception):
    """Base exception for LLM provider failures."""


class LLMUnavailableError(LLMError):
    """Raised when the configured LLM service cannot be reached."""


class LLMModelMissingError(LLMError):
    """Raised when the configured model is not available locally or remotely."""


class LLMTimeoutError(LLMError):
    """Raised when an inference request exceeds the configured timeout."""


class LLMValidationError(LLMError):
    """Raised when model output fails JSON parsing or Pydantic schema validation."""


class LLMQuotaError(LLMError):
    """Raised when a hosted provider rejects a request due to quota or rate limits."""


class LLMAuthError(LLMError):
    """Raised when credentials for a configured hosted provider are invalid or missing."""


class InferenceMetrics(BaseModel):
    """Operational telemetry recorded across an evaluation or extraction run."""

    inference_requests: int = 0
    total_duration_seconds: float = 0.0
    total_load_duration_seconds: float = 0.0
    total_prompt_eval_seconds: float = 0.0
    total_eval_seconds: float = 0.0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    cache_hits: int = 0
    failed_requests: int = 0
    parsed_document_count: int = 0
    evaluated_contractor_count: int = 0
    last_call_telemetry: dict[str, Any] = Field(default_factory=dict)


def load_prompt(filename: str, prompts_dir: Path | None = None) -> tuple[str, str]:
    """Load a versioned prompt file from prompts/ and return (prompt_text, prompt_version)."""
    base_dir = prompts_dir or (REPO_ROOT / "prompts")
    path = base_dir / filename
    if not path.is_file():
        raise FileNotFoundError(f"Versioned prompt file not found: {path}")
    text = path.read_text(encoding="utf-8").strip()
    match = _PROMPT_VERSION_RE.search(text)
    version = match.group(1) if match else filename
    return text, version


class DiskLLMCache:
    """Content-addressed disk cache storing only validated structured LLM outputs."""

    def __init__(self, cache_dir: Path, enabled: bool = True) -> None:
        """Initialize disk cache under cache_dir/llm."""
        self.cache_dir = cache_dir / "llm"
        self.enabled = enabled

    def build_key(
        self,
        *,
        model: str,
        model_version: str,
        prompt_version: str,
        schema_version: str,
        schema: type[BaseModel],
        system: str,
        user: str,
        temperature: float,
        context_size: int,
        content_hash: str | None = None,
        extra_cache_key: str | None = None,
    ) -> str:
        """Compute deterministic SHA-256 cache key across inputs, model, prompt, and schema."""
        payload = {
            "content_hash": content_hash or hashlib.sha256(user.encode("utf-8")).hexdigest(),
            "system_hash": hashlib.sha256(system.encode("utf-8")).hexdigest(),
            "model": model,
            "model_version": model_version,
            "prompt_version": prompt_version,
            "schema_name": schema.__name__,
            "schema_version": schema_version,
            "schema_json": schema.model_json_schema(),
            "temperature": temperature,
            "context_size": context_size,
            "extra": extra_cache_key or "",
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def get(self, key: str, schema: type[T]) -> T | None:
        """Return cached validated Pydantic object if present and valid, else None."""
        if not self.enabled:
            return None
        path = self.cache_dir / f"{key}.json"
        if not path.is_file():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            return schema.model_validate(raw["output"])
        except Exception:
            return None

    def set(
        self,
        key: str,
        value: BaseModel,
        *,
        model: str,
        model_version: str,
        prompt_version: str,
        schema_version: str,
    ) -> None:
        """Persist a validated Pydantic output and provenance metadata to disk."""
        if not self.enabled:
            return
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        path = self.cache_dir / f"{key}.json"
        record = {
            "model": model,
            "model_version": model_version,
            "prompt_version": prompt_version,
            "schema_version": schema_version,
            "cached_at": datetime.now(UTC).isoformat(),
            "output": value.model_dump(mode="json"),
        }
        path.write_text(json.dumps(record, indent=2), encoding="utf-8")


class LLMClient(ABC):
    """Abstract interface for structured JSON completions backed by Pydantic schemas."""

    metrics: InferenceMetrics

    @abstractmethod
    def complete_json(
        self,
        system: str,
        user: str,
        schema: type[T],
        model: str,
        temperature: float = 0.0,
        *,
        prompt_version: str = "v2",
        schema_version: str = "v2",
        content_hash: str | None = None,
        extra_cache_key: str | None = None,
    ) -> T:
        """Run a completion and return a validated instance of schema."""

    @abstractmethod
    def check_availability(self, model: str | None = None) -> dict[str, Any]:
        """Verify provider connectivity and model readiness."""


class FakeLLMClient(LLMClient):
    """Deterministic fake LLM client for automated pytest suites without live inference."""

    def __init__(
        self,
        *,
        responses: list[Any] | None = None,
        responder: Callable[[str, str, type[BaseModel]], Any] | None = None,
        cache_dir: Path | None = None,
        cache_enabled: bool = False,
        available: bool = True,
    ) -> None:
        """Initialize fake client with queued responses or a deterministic callback."""
        self.responses = list(responses or [])
        self.responder = responder
        self.calls: list[dict[str, Any]] = []
        self.metrics = InferenceMetrics()
        self.available = available
        self.cache = DiskLLMCache(cache_dir or Path("storage/cache"), enabled=cache_enabled)

    def check_availability(self, model: str | None = None) -> dict[str, Any]:
        """Simulate provider availability check."""
        if not self.available:
            raise LLMUnavailableError(
                "Local AI service is unavailable. Start Ollama and verify that the "
                "configured model is installed."
            )
        return {"available": True, "provider": "fake", "model": model or "fake-model"}

    def complete_json(
        self,
        system: str,
        user: str,
        schema: type[T],
        model: str,
        temperature: float = 0.0,
        *,
        prompt_version: str = "v2",
        schema_version: str = "v2",
        content_hash: str | None = None,
        extra_cache_key: str | None = None,
    ) -> T:
        """Return queued/computed structured response or raise configured exception."""
        cache_key = self.cache.build_key(
            model=model,
            model_version="fake-1",
            prompt_version=prompt_version,
            schema_version=schema_version,
            schema=schema,
            system=system,
            user=user,
            temperature=temperature,
            context_size=8192,
            content_hash=content_hash,
            extra_cache_key=extra_cache_key,
        )
        cached = self.cache.get(cache_key, schema)
        if cached is not None:
            self.metrics.cache_hits += 1
            return cached

        self.calls.append(
            {
                "system": system,
                "user": user,
                "schema": schema.__name__,
                "model": model,
                "temperature": temperature,
                "prompt_version": prompt_version,
            }
        )
        self.metrics.inference_requests += 1

        try:
            if self.responder is not None:
                raw = self.responder(system, user, schema)
            elif self.responses:
                raw = self.responses.pop(0)
            else:
                raise LLMValidationError("FakeLLMClient has no remaining responses configured.")

            if isinstance(raw, Exception):
                raise raw
            if isinstance(raw, schema):
                validated = raw
            elif isinstance(raw, str):
                validated = schema.model_validate_json(raw)
            else:
                validated = schema.model_validate(raw)
        except Exception as exc:
            self.metrics.failed_requests += 1
            if isinstance(exc, LLMError):
                raise
            raise LLMValidationError(f"FakeLLMClient validation failed: {exc}") from exc

        self.cache.set(
            cache_key,
            validated,
            model=model,
            model_version="fake-1",
            prompt_version=prompt_version,
            schema_version=schema_version,
        )
        return validated


def create_llm_client(settings: Settings) -> LLMClient:
    """Instantiate the configured LLMClient without silently switching providers."""
    provider = settings.llm_provider.strip().lower()
    if provider == "ollama":
        from core.llm.ollama_client import OllamaClient

        return OllamaClient(
            base_url=settings.llm_base_url,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
            temperature=settings.llm_temperature,
            context_size=settings.llm_context_size,
            cache_dir=settings.cache_dir,
            cache_enabled=settings.llm_cache_enabled,
        )
    raise LLMAuthError(
        f"Unsupported or unconfigured LLM_PROVIDER '{settings.llm_provider}'. "
        "Configure LLM_PROVIDER=ollama in .env for local inference."
    )
