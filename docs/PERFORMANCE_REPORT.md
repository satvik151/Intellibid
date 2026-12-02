# IntelliBid Phase 2.1A — Performance & Latency Engineering Report

## 1. Instrumented Telemetry Breakdown

`OllamaClient` (`core/llm/ollama_client.py`) extracts exact Ollama runtime timings (`load_duration`, `prompt_eval_duration`, `eval_duration`, `prompt_eval_count`, `eval_count`) from each `/api/chat` response into `InferenceMetrics` (`core/llm/base.py`).

Across the 13 live uncached requests in `eval/local_model_benchmark.py`:

| Runtime Component | `qwen3:4b` | `qwen3:8b` | Share of `qwen3:4b` LLM Time |
| :--- | :---: | :---: | :---: |
| Model load (`total_load_seconds`) | 0.07 s | 8.98 s | 0.04% |
| Prompt prefill (`total_prompt_eval_seconds`) | 11.68 s (6,457 tok) | 38.42 s (6,535 tok) | 7.05% |
| Token generation (`total_eval_seconds`) | 153.99 s (2,514 tok) | 179.14 s (1,675 tok) | **92.91%** |
| **Total Ollama time across 13 calls** | **165.74 s** | **226.54 s** | 100% |
| Median per-task latency | **19.48 s** | 27.31 s | — |
| P95 per-task latency | **34.36 s** | 39.97 s | — |

**Key bottleneck observation:** On CPU/6 GB laptop GPU inference, ~93% of `qwen3:4b` request time is autoregressive output token generation (`total_eval_seconds`), not prompt prefill or model loading. Keeping outputs concise (`think=false`), resolving deterministic criteria without LLM calls, and batching multiple semantic criteria into fewer LLM round-trips directly target this bottleneck.

## 2. Retrieval & Embedding Performance (`storage/benchmarks/retrieval_eval.json`)

Measured locally on CPU (`sentence-transformers/all-MiniLM-L6-v2`, 384-dim `float32`, `faiss.IndexFlatIP`, 4 dev retrieval cases):

- `lexical_baseline`: **0.0001 s** total across 4 queries
- `semantic_faiss` (including FAISS index construction on first load): **0.0610 s** total across 4 queries
- `hybrid_retrieval` (reusing warm cached FAISS index + exact/lexical/exclusion + RRF fusion): **0.0079 s** total across 4 queries

Because Windows Smart App Control (`WinError 4551`) blocked unsigned binary modules inside `scipy`/`torch` when imported via `sentence_transformers` on this host, `SentenceTransformerEmbedder` automatically falls back to `_OnnxSentenceTransformerAdapter` (`onnxruntime==1.32.0`, `tokenizers==0.23.3`, `numpy==2.5.5`), avoiding broken runtime loads and keeping CPU embedding inference fast and deterministic.

## 3. Implemented Performance Optimizations & Test Scope

| Optimization | Module | Verified Behavior |
| :--- | :--- | :--- |
| Deterministic rules before LLM | `core/evaluation/engine.py` | `test_deterministic_criteria_resolve_without_llm_calls` verified **0 LLM calls** when evaluating numeric, duration, and document-presence criteria. |
| Batched technical evaluation | `core/evaluation/engine.py` | Multiple non-scope technical criteria are grouped into `_BatchedTechnicalJudgeOutput` when estimated prompt size fits within 55% of `context_size`, with automatic per-criterion fallback on batch validation error. |
| SHA-256 disk embedding cache | `core/matching/embeddings.py` | Verified via `FakeEmbedder` (`encode_calls` stays `1` across identical repeated calls) and `_DiskEmbeddingCache`. |
| Persistent per-contractor FAISS index | `core/matching/vector_store.py` | Verified reload without re-embedding (`test_faiss_save_reload_stale_corruption_and_cross_contractor_isolation`), automatically invalidating only when `content_hash` changes. |
| Incremental `ContractorProfile` reuse | `backend/services/analysis_service.py` | Reuses cached contractor extractions when `doc_hashes` + `model` match across re-evaluations. |
| Non-blocking DB sessions & 25-contractor orchestration | `backend/services/analysis_service.py` | Verified across 25 contractors sequentially with `FakeLLMClient` (`test_25_contractor_controlled_orchestration_incremental_cache_and_recovery`), releasing DB sessions during inference, rejecting concurrent runs with `409`, and recovering interrupted `running` runs. |

## 4. Honest Performance Caveats
- All 25-contractor orchestration timing and state tests (`tests/test_checkpoint_g_j_k_l.py`) ran with `FakeLLMClient` to isolate orchestration, caching, and SQL persistence cleanly.
- End-to-end 25-contractor wall-clock time under live Ollama inference has not been executed and will scale proportionally to the ~19.5–27.3s per-task single-contractor baseline measured in `eval/local_model_benchmark.py`.
