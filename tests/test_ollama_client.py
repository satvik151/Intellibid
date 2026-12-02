"""Tests for OllamaClient, LLMClient, availability checks, retries, and disk cache."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from pydantic import BaseModel

from core.config import Settings
from core.llm.base import (
    LLMModelMissingError,
    LLMTimeoutError,
    LLMUnavailableError,
    LLMValidationError,
    create_llm_client,
)
from core.llm.ollama_client import OllamaClient


class _SampleExtraction(BaseModel):
    tender_ref: str | None
    concrete_grade: str | None


def test_ollama_provider_does_not_require_api_key(tmp_path: Path) -> None:
    """Verify Ollama settings and client creation work with an empty API key."""
    settings = Settings(
        database_url="sqlite:///:memory:",
        storage_root=tmp_path / "storage",
        cache_dir=tmp_path / "cache",
        llm_provider="ollama",
        llm_api_key=None,
        llm_model="qwen3:4b",
    )
    assert settings.llm_requires_api_key is False
    client = create_llm_client(settings)
    assert isinstance(client, OllamaClient)


def test_ollama_request_construction_schema_and_valid_response(tmp_path: Path) -> None:
    """Verify POST /api/chat payload includes schema, think=False, temperature=0, and num_ctx."""
    captured_requests: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(
                200,
                json={"models": [{"name": "qwen3:4b", "digest": "abc123"}]},
            )
        assert request.url.path == "/api/chat"
        body = json.loads(request.content.decode("utf-8"))
        captured_requests.append(body)
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": json.dumps({"tender_ref": "NHAI-2026-01", "concrete_grade": "M30"}),
                }
            },
        )

    transport = httpx.MockTransport(handler)
    http_client = httpx.Client(transport=transport, base_url="http://127.0.0.1:11434")
    client = OllamaClient(
        base_url="http://127.0.0.1:11434",
        model="qwen3:4b",
        cache_dir=tmp_path / "cache",
        context_size=8192,
        http_client=http_client,
    )

    result = client.complete_json(
        system="Extract tender fields.",
        user="Tender Ref: NHAI-2026-01. Concrete Grade: M30.",
        schema=_SampleExtraction,
        model="qwen3:4b",
        temperature=0.0,
    )

    assert isinstance(result, _SampleExtraction)
    assert result.tender_ref == "NHAI-2026-01"
    assert result.concrete_grade == "M30"

    assert len(captured_requests) == 1
    sent = captured_requests[0]
    assert sent["model"] == "qwen3:4b"
    assert sent["stream"] is False
    assert sent["think"] is False
    assert sent["format"] == _SampleExtraction.model_json_schema()
    assert sent["options"]["temperature"] == 0.0
    assert sent["options"]["num_ctx"] == 8192
    assert sent["messages"][0]["role"] == "system"
    assert sent["messages"][1]["role"] == "user"


def test_ollama_invalid_response_retried_then_succeeds(tmp_path: Path) -> None:
    """Verify invalid JSON/schema output triggers bounded retry and accepts valid retry."""
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen3:4b", "digest": "d1"}]})
        attempts += 1
        if attempts == 1:
            return httpx.Response(200, json={"message": {"content": "{not valid json"}})
        return httpx.Response(
            200,
            json={
                "message": {"content": json.dumps({"tender_ref": "PW-09", "concrete_grade": None})}
            },
        )

    client = OllamaClient(
        base_url="http://127.0.0.1:11434",
        model="qwen3:4b",
        max_retries=2,
        cache_dir=tmp_path / "cache",
        http_client=httpx.Client(
            transport=httpx.MockTransport(handler), base_url="http://127.0.0.1:11434"
        ),
    )

    result = client.complete_json(
        system="Extract.",
        user="Tender PW-09",
        schema=_SampleExtraction,
        model="qwen3:4b",
    )
    assert attempts == 2
    assert result.tender_ref == "PW-09"
    assert result.concrete_grade is None


def test_ollama_invalid_response_after_retries_raises_validation_error(tmp_path: Path) -> None:
    """Verify persistent invalid output fails cleanly without fabricating or caching."""
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen3:4b", "digest": "d1"}]})
        attempts += 1
        return httpx.Response(200, json={"message": {"content": "invalid json payload"}})

    cache_dir = tmp_path / "cache"
    client = OllamaClient(
        base_url="http://127.0.0.1:11434",
        model="qwen3:4b",
        max_retries=2,
        cache_dir=cache_dir,
        http_client=httpx.Client(
            transport=httpx.MockTransport(handler), base_url="http://127.0.0.1:11434"
        ),
    )

    with pytest.raises(LLMValidationError):
        client.complete_json("Sys", "User", _SampleExtraction, "qwen3:4b")

    assert attempts == 3
    assert client.metrics.failed_requests == 1
    assert not list(cache_dir.glob("*.json"))


def test_ollama_availability_checks_missing_model_and_unreachable_server(tmp_path: Path) -> None:
    """Verify GET /api/tags detects missing models with pull hint and unreachable server."""

    def missing_model_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": [{"name": "llama3:8b", "digest": "d1"}]})

    client_missing = OllamaClient(
        base_url="http://127.0.0.1:11434",
        model="qwen3:4b",
        cache_dir=tmp_path / "cache1",
        http_client=httpx.Client(
            transport=httpx.MockTransport(missing_model_handler),
            base_url="http://127.0.0.1:11434",
        ),
    )
    with pytest.raises(LLMModelMissingError) as exc_info:
        client_missing.check_availability()
    assert "ollama pull qwen3:4b" in str(exc_info.value)

    def unreachable_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    client_down = OllamaClient(
        base_url="http://127.0.0.1:11434",
        model="qwen3:4b",
        cache_dir=tmp_path / "cache2",
        http_client=httpx.Client(
            transport=httpx.MockTransport(unreachable_handler),
            base_url="http://127.0.0.1:11434",
        ),
    )
    with pytest.raises(LLMUnavailableError) as down_exc:
        client_down.check_availability()
    assert "unavailable" in str(down_exc.value).lower()


def test_ollama_timeout_handled_cleanly(tmp_path: Path) -> None:
    """Verify timeouts raise LLMTimeoutError without fabricating results."""

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Timed out waiting for Ollama", request=request)

    client = OllamaClient(
        base_url="http://127.0.0.1:11434",
        model="qwen3:4b",
        max_retries=0,
        cache_dir=tmp_path / "cache",
        http_client=httpx.Client(
            transport=httpx.MockTransport(timeout_handler),
            base_url="http://127.0.0.1:11434",
        ),
    )
    with pytest.raises(LLMTimeoutError):
        client.complete_json("Sys", "User", _SampleExtraction, "qwen3:4b")
    assert client.metrics.failed_requests == 1


def test_ollama_cache_reuse_prevents_duplicate_inference(tmp_path: Path) -> None:
    """Verify repeated identical calls hit disk cache instead of invoking Ollama again."""
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen3:4b", "digest": "dig1"}]})
        calls += 1
        return httpx.Response(
            200,
            json={
                "message": {"content": json.dumps({"tender_ref": "T-100", "concrete_grade": "M25"})}
            },
        )

    cache_dir = tmp_path / "cache"
    client = OllamaClient(
        base_url="http://127.0.0.1:11434",
        model="qwen3:4b",
        cache_dir=cache_dir,
        cache_enabled=True,
        http_client=httpx.Client(
            transport=httpx.MockTransport(handler),
            base_url="http://127.0.0.1:11434",
        ),
    )

    first = client.complete_json("Sys", "Tender T-100", _SampleExtraction, "qwen3:4b")
    second = client.complete_json("Sys", "Tender T-100", _SampleExtraction, "qwen3:4b")

    assert first == second
    assert calls == 1
    assert client.metrics.inference_requests == 1
    assert client.metrics.cache_hits == 1
