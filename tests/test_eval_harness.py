"""Tests for development evaluation harness and Ollama telemetry capture."""

from __future__ import annotations

import json
from pathlib import Path

import httpx

from core.llm.ollama_client import OllamaClient
from core.matching.embeddings import FakeEmbedder
from eval.pipeline_eval import evaluate_retrieval_pipelines


def test_eval_retrieval_pipelines_compares_lexical_semantic_and_hybrid(tmp_path: Path) -> None:
    """Verify evaluation harness computes Recall@1/3/5 and MRR across all 3 methods."""
    embedder = FakeEmbedder(dim=32, cache_dir=tmp_path / "emb")
    report = evaluate_retrieval_pipelines(
        storage_root=tmp_path / "storage",
        embedder=embedder,
    )
    assert report["sample_count"] == 4
    for key in ("lexical_baseline", "semantic_faiss", "hybrid_retrieval"):
        section = report[key]
        assert 0.0 <= section["recall_at_1"] <= 1.0
        assert 0.0 <= section["recall_at_5"] <= 1.0
        assert 0.0 <= section["mrr"] <= 1.0
    assert report["hybrid_retrieval"]["recall_at_5"] == 1.0


def test_ollama_client_records_timing_and_token_telemetry(tmp_path: Path) -> None:
    """Verify OllamaClient records load, prompt_eval, eval durations and token counts."""
    from pydantic import BaseModel

    class _Out(BaseModel):
        value: str

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen3:4b", "digest": "d1"}]})
        return httpx.Response(
            200,
            json={
                "message": {"content": json.dumps({"value": "ok"})},
                "load_duration": 500_000_000,
                "prompt_eval_duration": 1_200_000_000,
                "eval_duration": 800_000_000,
                "prompt_eval_count": 120,
                "eval_count": 25,
            },
        )

    client = OllamaClient(
        model="qwen3:4b",
        cache_dir=tmp_path / "cache",
        http_client=httpx.Client(
            transport=httpx.MockTransport(handler), base_url="http://127.0.0.1:11434"
        ),
    )
    res = client.complete_json("Sys", "User", _Out, "qwen3:4b")
    assert res.value == "ok"
    assert client.metrics.total_load_duration_seconds == 0.5
    assert client.metrics.total_prompt_eval_seconds == 1.2
    assert client.metrics.total_eval_seconds == 0.8
    assert client.metrics.total_prompt_tokens == 120
    assert client.metrics.total_completion_tokens == 25
    assert client.metrics.last_call_telemetry["prompt_tokens"] == 120
