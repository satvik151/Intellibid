# IntelliBid Phase 2.1A — Evaluation & Verification Report

## 1. Scope & Evaluation Hygiene

- **Protected Assets Untouched:** In compliance with `AGENTS.md` Rules 9–11, `data/gold/`, `data/splits.json`, and `data/real_world/` were neither modified nor used to tune prompts, thresholds, or retrieval parameters during Phase 2.1A.
- **Controlled Dev Harness Only:** All quantitative retrieval and LLM benchmark metrics in this report come strictly from the controlled development fixtures in `eval/dev_fixtures.py` and the unit/integration pytest suite. Real-world tender evaluation (`Phase 2.1B`) remains deferred.

## 2. Verified Retrieval Comparison (`eval/pipeline_eval.py`)

Measured on `eval/dev_fixtures.py::build_retrieval_dev_cases` (`n=4` cases spanning paraphrase warranty language, exact concrete grade `M30`, exclusion signage, and project duration) using real `sentence-transformers/all-MiniLM-L6-v2` embeddings and `faiss.IndexFlatIP`:

| Retrieval Mode | Recall@1 | Recall@3 | Recall@5 | MRR | Duration (4 cases) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `lexical_baseline` (`select_relevant_segments`) | 0.75 | 0.75 | 0.75 | 0.75 | 0.0001 s |
| `semantic_faiss` (`ContractorVectorStore`) | **1.00** | **1.00** | **1.00** | **1.00** | 0.0610 s |
| `hybrid_retrieval` (`HybridRetriever` RRF) | **1.00** | **1.00** | **1.00** | **1.00** | 0.0079 s |

**Observed takeaway:** Lexical token matching missed the paraphrase case (`"twenty-four months warranty / defect liability"` vs `"maintenance liability after completion"`), achieving `0.75` Recall@5 / MRR, whereas both real `all-MiniLM-L6-v2` FAISS search and `HybridRetriever` ranked every relevant segment at rank 1 (`1.00` MRR).

## 3. Verified Live Model Comparison (`eval/local_model_benchmark.py`)

Measured against local Ollama `0.40.19` (`num_ctx=8192`, `temperature=0.0`):

- **`qwen3:4b`**: Raw money `3/3`, Grounded money `3/3`, Scope accuracy `4/4`, Tender extraction `true`, Timeline extraction `true`, Technical deviation (`M25` vs `M30`) `false`, Valid structured output rate `1.0` (`13/13`), Unsupported evidence rate `0.0`, Median task latency `19.48s` (P95 `34.36s`).
- **`qwen3:8b`**: Raw money `2/3`, Grounded money `2/3`, Scope accuracy `4/4`, Tender extraction `true`, Timeline extraction `true`, Technical deviation (`M25` vs `M30`) `true`, Valid structured output rate `1.0` (`13/13`), Unsupported evidence rate `0.0`, Median task latency `27.31s` (P95 `39.97s`).

## 4. Automated Test & Live Integration Verification

- **Pytest Suite:** `167 passed` in `tests/` (zero skipped or relaxed assertions), including:
  - Monetary normalization & grounding (`tests/test_financial_normalization.py` — 24 tests covering `₹1,00,00,000`, `2.5 crore`, `75 lakh`, `1.25 Cr`, malformed comma rejections, conflict detection, label-only widening, and concept-anchored omission recovery).
  - Scope status precedence (`tests/test_scope_precedence.py` — 10 tests verifying `Excluded > Partial > Unclear > Included`, unrelated exclusion filtering, and incomplete-processing guards).
  - Real `all-MiniLM-L6-v2` + `faiss.IndexFlatIP` paraphrase integration (`tests/test_embeddings_and_faiss.py` — 3 tests).
  - Hybrid RRF retrieval & spec-aware BOQ matching (`tests/test_hybrid_retrieval_and_spec_matching.py` — 3 tests).
  - Deterministic zero-LLM criteria evaluation, uncalibrated rule flags, and 25-contractor sequential orchestration/cache reuse/duplicate-run `409`/recovery (`tests/test_checkpoint_g_j_k_l.py` — 2 tests).
  - Evaluation harness & Ollama telemetry metrics (`tests/test_eval_harness.py` — 2 tests).
- **Live PostgreSQL + FastAPI + PDF + Ollama + ONNX/FAISS Smoke Check:** Verified against live Docker PostgreSQL (`intellibid-postgres-1`, `database_connected: true`), `/api/v2/health` (`200`), project/contractor creation (`201`), PyMuPDF tender & bid PDF upload (`201`), live `qwen3:4b` tender extraction (`201`), criteria approval (`200`), contractor evaluation (`202` -> `completed`, exact `quoted_amount=11000000`, `UNCALIBRATED_CONFIDENCE` rule flags).

## 5. Known Limitations & Phase 2.1B Handoff

1. **Small development sample size:** `n=4` retrieval cases and `n=8` benchmark tasks prove functional behavior and regressions cleanly, not statistically calibrated real-world accuracy.
2. **Uncalibrated confidence:** Numeric probability calibration is intentionally omitted (`confidence=None`, `UNCALIBRATED_CONFIDENCE` flag) until labeled multi-tender calibration data is available.
3. **4B vs 8B accuracy tradeoff:** `qwen3:4b` remains faster and fits comfortably inside 6 GB VRAM, but missed `M25` vs `M30` technical deviation detection in the benchmark where `qwen3:8b` succeeded.
4. **Windows Smart App Control:** Unsigned binary modules in `scipy`/`torch` inside `sentence_transformers` triggered `WinError 4551` on this host, mitigated permanently via CPU ONNX Runtime inference (`_OnnxSentenceTransformerAdapter`) in `core/matching/embeddings.py`.
5. **Deferred to Phase 2.1B:** Legacy `.xls` ingestion, complex multi-sheet real-world government tender layouts (`data/real_world/`), and frontend UI remain outside Phase 2.1A scope.
