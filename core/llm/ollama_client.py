"""Thin local Ollama HTTP client implementing LLMClient via /api/tags and /api/chat."""

from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from core.llm.base import (
    DiskLLMCache,
    InferenceMetrics,
    LLMClient,
    LLMError,
    LLMModelMissingError,
    LLMTimeoutError,
    LLMUnavailableError,
    LLMValidationError,
)

T = TypeVar("T", bound=BaseModel)

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def _strip_json_fences(raw_text: str) -> str:
    """Remove accidental markdown code fences surrounding JSON output."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = _CODE_FENCE_RE.sub("", cleaned).strip()
    return cleaned


def _model_matches(installed_name: str, target_model: str) -> bool:
    """Match exact Ollama model tags or implicit :latest tag."""
    if installed_name == target_model:
        return True
    if ":" not in target_model and installed_name == f"{target_model}:latest":
        return True
    return False


class OllamaClient(LLMClient):
    """Sequential local Ollama client using POST /api/chat and GET /api/tags."""

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:11434",
        model: str = "qwen3:4b",
        timeout_seconds: int = 300,
        max_retries: int = 2,
        temperature: float = 0.0,
        context_size: int = 8192,
        cache_dir: Path = Path("storage/cache"),
        cache_enabled: bool = True,
        disable_thinking: bool = True,
        backoff_base_seconds: float = 0.5,
        http_client: httpx.Client | None = None,
    ) -> None:
        """Configure Ollama connection, sequential lock, retries, and content cache."""
        self.base_url = base_url.rstrip("/")
        self.default_model = model
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.temperature = temperature
        self.context_size = context_size
        self.disable_thinking = disable_thinking
        self.backoff_base_seconds = backoff_base_seconds
        self._lock = threading.Lock()
        self._model_digests: dict[str, str] = {}
        self._http_client = http_client or httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout_seconds),
        )
        self.cache = DiskLLMCache(cache_dir=cache_dir, enabled=cache_enabled)
        self.metrics = InferenceMetrics()

    def check_availability(self, model: str | None = None) -> dict[str, Any]:
        """Verify Ollama server reachability and confirm the requested model is installed."""
        target_model = model or self.default_model
        try:
            response = self._http_client.get("/api/tags", timeout=min(self.timeout_seconds, 10))
            response.raise_for_status()
            data = response.json()
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError(
                f"Timed out checking local Ollama service at {self.base_url}."
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise LLMUnavailableError(
                "Local AI service is unavailable. Start Ollama and verify that the "
                "configured model is installed."
            ) from exc

        models = data.get("models", [])
        installed_names: list[str] = []
        matched_digest = "unknown"
        found = False
        for item in models:
            name = str(item.get("name") or item.get("model") or "")
            if not name:
                continue
            installed_names.append(name)
            if _model_matches(name, target_model):
                found = True
                matched_digest = str(item.get("digest") or "unknown")[:16]

        if not found:
            raise LLMModelMissingError(
                f"Configured model '{target_model}' is not installed in Ollama. "
                f"Run: ollama pull {target_model}"
            )

        self._model_digests[target_model] = matched_digest
        return {
            "available": True,
            "provider": "ollama",
            "base_url": self.base_url,
            "model": target_model,
            "model_digest": matched_digest,
            "installed_models": installed_names,
        }

    def _get_model_version(self, model_name: str) -> str:
        """Return cached Ollama model digest or query /api/tags best-effort."""
        if model_name in self._model_digests:
            return self._model_digests[model_name]
        try:
            info = self.check_availability(model_name)
            return str(info.get("model_digest", "unknown"))
        except LLMModelMissingError:
            raise
        except LLMError:
            return "unknown"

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
        """Execute sequential structured JSON completion against Ollama POST /api/chat."""
        target_model = model or self.default_model
        effective_temp = temperature if temperature is not None else self.temperature

        model_version = "unknown"
        if self.cache.enabled:
            try:
                model_version = self._get_model_version(target_model)
            except LLMModelMissingError:
                raise

        cache_key = self.cache.build_key(
            model=target_model,
            model_version=model_version,
            prompt_version=prompt_version,
            schema_version=schema_version,
            schema=schema,
            system=system,
            user=user,
            temperature=effective_temp,
            context_size=self.context_size,
            content_hash=content_hash,
            extra_cache_key=extra_cache_key,
        )
        cached = self.cache.get(cache_key, schema)
        if cached is not None:
            self.metrics.cache_hits += 1
            return cached

        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        schema_json = schema.model_json_schema()

        with self._lock:
            start_time = time.perf_counter()
            include_think = self.disable_thinking
            last_error: Exception | None = None

            for attempt in range(self.max_retries + 1):
                payload: dict[str, Any] = {
                    "model": target_model,
                    "messages": messages,
                    "stream": False,
                    "format": schema_json,
                    "options": {
                        "temperature": effective_temp,
                        "num_ctx": self.context_size,
                    },
                }
                if include_think:
                    payload["think"] = False

                self.metrics.inference_requests += 1
                try:
                    response = self._http_client.post(
                        "/api/chat",
                        json=payload,
                        timeout=httpx.Timeout(self.timeout_seconds),
                    )
                except httpx.TimeoutException as exc:
                    last_error = exc
                    if attempt < self.max_retries:
                        time.sleep(min(self.backoff_base_seconds * (2**attempt), 4.0))
                        continue
                    self.metrics.failed_requests += 1
                    self.metrics.total_duration_seconds += time.perf_counter() - start_time
                    raise LLMTimeoutError(
                        f"Ollama inference timed out after {self.timeout_seconds}s for model "
                        f"'{target_model}'."
                    ) from exc
                except httpx.HTTPError as exc:
                    self.metrics.failed_requests += 1
                    self.metrics.total_duration_seconds += time.perf_counter() - start_time
                    raise LLMUnavailableError(
                        "Local AI service is unavailable. Start Ollama and verify that the "
                        "configured model is installed."
                    ) from exc

                if response.status_code == 404:
                    self.metrics.failed_requests += 1
                    self.metrics.total_duration_seconds += time.perf_counter() - start_time
                    raise LLMModelMissingError(
                        f"Configured model '{target_model}' is not installed in Ollama. "
                        f"Run: ollama pull {target_model}"
                    )

                if (
                    response.status_code == 400
                    and include_think
                    and "think" in response.text.lower()
                ):
                    include_think = False
                    payload.pop("think", None)
                    response = self._http_client.post(
                        "/api/chat",
                        json=payload,
                        timeout=httpx.Timeout(self.timeout_seconds),
                    )

                if response.status_code in {429, 500, 502, 503, 504}:
                    last_error = LLMUnavailableError(
                        f"Ollama returned HTTP {response.status_code}: {response.text[:200]}"
                    )
                    if attempt < self.max_retries:
                        time.sleep(min(self.backoff_base_seconds * (2**attempt), 4.0))
                        continue
                    self.metrics.failed_requests += 1
                    self.metrics.total_duration_seconds += time.perf_counter() - start_time
                    raise last_error

                if response.status_code >= 400:
                    self.metrics.failed_requests += 1
                    self.metrics.total_duration_seconds += time.perf_counter() - start_time
                    raise LLMValidationError(
                        f"Ollama rejected request (HTTP {response.status_code}): "
                        f"{response.text[:200]}"
                    )

                try:
                    body = response.json()
                    content = _strip_json_fences(str(body["message"]["content"]))
                    validated = schema.model_validate_json(content)
                except (
                    KeyError,
                    TypeError,
                    ValueError,
                    json.JSONDecodeError,
                    ValidationError,
                ) as exc:
                    last_error = exc
                    if attempt < self.max_retries:
                        messages = [
                            *messages,
                            {
                                "role": "user",
                                "content": (
                                    "Previous output did not match the required JSON schema. "
                                    f"Validation error: {exc}. Return ONLY valid JSON matching "
                                    "the schema."
                                ),
                            },
                        ]
                        continue
                    self.metrics.failed_requests += 1
                    self.metrics.total_duration_seconds += time.perf_counter() - start_time
                    raise LLMValidationError(
                        f"Ollama output failed schema validation after {self.max_retries + 1} "
                        f"attempts: {exc}"
                    ) from exc

                wall_s = time.perf_counter() - start_time
                self.metrics.total_duration_seconds += wall_s
                load_s = float(body.get("load_duration", 0) or 0) / 1e9
                prompt_eval_s = float(body.get("prompt_eval_duration", 0) or 0) / 1e9
                eval_s = float(body.get("eval_duration", 0) or 0) / 1e9
                prompt_toks = int(body.get("prompt_eval_count", 0) or 0)
                eval_toks = int(body.get("eval_count", 0) or 0)
                self.metrics.total_load_duration_seconds += load_s
                self.metrics.total_prompt_eval_seconds += prompt_eval_s
                self.metrics.total_eval_seconds += eval_s
                self.metrics.total_prompt_tokens += prompt_toks
                self.metrics.total_completion_tokens += eval_toks
                self.metrics.last_call_telemetry = {
                    "model": target_model,
                    "wall_seconds": round(wall_s, 4),
                    "load_seconds": round(load_s, 4),
                    "prompt_eval_seconds": round(prompt_eval_s, 4),
                    "eval_seconds": round(eval_s, 4),
                    "prompt_tokens": prompt_toks,
                    "completion_tokens": eval_toks,
                }
                self.cache.set(
                    cache_key,
                    validated,
                    model=target_model,
                    model_version=model_version,
                    prompt_version=prompt_version,
                    schema_version=schema_version,
                )
                return validated

            self.metrics.failed_requests += 1
            self.metrics.total_duration_seconds += time.perf_counter() - start_time
            raise LLMValidationError(f"Ollama inference failed: {last_error}")
