# IntelliBid Phase 2.1A — AI Reliability & Semantic Retrieval Architecture

## 1. Architectural Overview

IntelliBid Phase 2.1A pairs local Ollama structured JSON inference with deterministic verification layers so small local models do not introduce arithmetic errors, scope-status inversions, or hallucinated citations.

```text
Uploaded PDF / XLSX / CSV
  └─► Parsing + Provenance (1-based PDF page / Excel sheet + row)
        ├─► Tender Summary & Criteria Extraction (`tender_extract_v2.md`)
        │     └─► Monetary Grounding + Omission Recovery (`core/financial/normalization.py`)
        ├─► Contractor Extraction (`contractor_extract_v2.md`)
        │     ├─► Monetary Grounding (`quoted_amount`, `annual_turnover`, `tax_amount`, ...)
        │     └─► Deterministic BOQ Extraction + Spec-Aware BOQ Matching (`core/matching/boq_matcher.py`)
        └─► Vector Indexing + Hybrid Retrieval
              ├─► CPU Embeddings (`sentence-transformers/all-MiniLM-L6-v2`, 384-dim, L2-normalized)
              ├─► Isolated Per-Contractor FAISS `IndexFlatIP` (`core/matching/vector_store.py`)
              └─► Hybrid RRF Fusion (`core/matching/retrieval.py`)
                    └─► Contractor Evaluation (`core/evaluation/engine.py`)
                          ├─► Deterministic Rules First (numeric, duration, document presence)
                          ├─► Semantic Technical Judge (single or batched per context budget)
                          ├─► Scope Judge + Strict Precedence (`Excluded > Partial > Unclear > Included`)
                          └─► Evidence Quality Flags & Uncalibrated Confidence (`core/evaluation/evidence_confidence.py`)
```

## 2. Core Reliability Modules

### 2.1 Monetary Normalization & Grounding (`core/financial/normalization.py`)
- **`parse_grouped_number` & `normalize_monetary_text`**: Parses exact `Decimal` amounts for Indian lakh/crore comma groupings (`₹1,00,00,000` -> `10000000`, `₹12,50,000` -> `1250000`, `75 lakh` -> `7500000`, `2.5 crore` -> `25000000`, `1.25 Cr` -> `12500000`, `Rs 25 lac` -> `2500000`) and international formats (`INR 1,250,000.50`, `2 million`, `1.5 billion`, `450 thousand`), while rejecting malformed groupings (`1,23,45`, `1,2345,000`, `12,34,5678`) and non-monetary designations (`M30`).
- **Concept proximity & conflict detection**: `_score_candidate_for_concept` anchors numbers against nearby concept labels (`estimated_budget`, `quoted_total`, `annual_turnover`, `earnest_money_deposit`, `taxes`, etc.) and suppresses candidates closer to competing labels (e.g., preventing EMD from overwriting estimated budget).
- **`ground_monetary_field`**:
  - Rejects unverified LLM numbers that lack valid source references (`needs_review=True`).
  - Corrects wrong LLM digits when the cited source page contains a single unambiguous matching concept value (`was_corrected=True`).
  - Flags conflicting values across citations for human review rather than picking arbitrarily.
  - Widens label-only `field_evidence.source_text` excerpts (when the LLM quotes a label without its adjacent number) to verified segments on the cited page/row.
  - Supports `allow_omission_recovery=True` on explicitly anchored statements when the LLM leaves `estimated_budget`, `quoted_amount`, or `annual_turnover` as `None`.

### 2.2 Scope Precedence (`core/evaluation/scope_precedence.py`)
- **`resolve_scope_precedence`**: Deterministically resolves multiple scope signals using the binding rule:
  ```text
  Excluded > Partial > Unclear > Included
  ```
- Ignores unrelated exclusion statements (`is_relevant=False`), preserves auditability via `rule_flags`, and never returns `Not Found` when relevant evidence exists or submission processing was incomplete (`failed` / `needs_ocr`).

### 2.3 Local Embeddings & FAISS Isolation (`core/matching/embeddings.py`, `core/matching/vector_store.py`)
- **`SentenceTransformerEmbedder`**:
  - Configured for `sentence-transformers/all-MiniLM-L6-v2` (`dimension=384`) on CPU (`device="cpu"`), singleton model cache per `(model_name, device)`, whitespace-only normalization preserving negation tokens (`not`, `excluded`, `unless`, `without`), token-aware sliding window splitting (`split_segments`) so long paragraphs are never silently truncated, and atomic `.npy` disk caching (`_DiskEmbeddingCache`) keyed by SHA-256 of `(model_name, model_revision, text)`.
  - **Windows 11 Application Control resilience**: On hosts where Windows Smart App Control blocks `scipy`/`torch` unsigned binary modules (`WinError 4551`), `_load_or_get_model` cleanly falls back to `_OnnxSentenceTransformerAdapter`, running official HuggingFace `onnx/model.onnx` + `tokenizer.json` weights via Microsoft-signed `onnxruntime==1.32.0` + `tokenizers==0.23.3` with attention-masked mean pooling and L2 normalization.
- **`ContractorVectorStore`**:
  - Stores one isolated `faiss.IndexFlatIP` index per `(project_id, contractor_id)` under `storage/vector_indexes/<project_id>/<contractor_id>/` using atomic file replacement (`os.replace`).
  - Records `IndexMetadata` with document content hashes, embedder identity, segment map, and SHA-256 file checksum (`index_sha256`). Automatically invalidates and rebuilds indexes when documents change or on-disk bytes fail verification.

### 2.4 Hybrid Retrieval & Spec-Aware BOQ Matching (`core/matching/retrieval.py`, `core/matching/boq_matcher.py`)
- **`HybridRetriever`**: Combines four complementary signals over Reciprocal Rank Fusion (`rrf_score`), strictly scoped to a single contractor's documents:
  1. Exact identifiers (concrete/material grades like `M30`, `Fe500D`, standards `IS 456` / `IRC 112`, dimensions, clause references).
  2. Normalized lexical keyword overlap.
  3. Dense cosine similarity from per-contractor FAISS `IndexFlatIP`.
  4. Explicit exclusion/qualification scans (`excluded`, `not included`, `N.I.C.`, `by others`, `optional`, `extra`).
- **`match_boq_items`**: Extracts structural specification tokens (`rebar diameter/spacing`, concrete grades, pipe diameters, pressure ratings, standards) and prevents fuzzy lexical merges across near-identical items with conflicting specifications (e.g., `Rebar 10mm x 150mm` vs `Rebar 12mm x 180mm`), flagging incompatible units, duplicate item numbers, and spec mismatches cleanly.

### 2.5 Evidence Quality Flags & Orchestration Hardening (`core/evaluation/evidence_confidence.py`, `backend/services/analysis_service.py`)
- **`assess_finding_evidence` & `summarize_evidence_quality`**: Leaves `confidence=None` instead of emitting uncalibrated probabilities, attaching structured flags (`UNCALIBRATED_CONFIDENCE`, `DETERMINISTIC_RULE_AGREEMENT`, `INCOMPLETE_PROCESSING`, `NO_DIRECT_EVIDENCE`, `SINGLE_EVIDENCE_SOURCE`, `MULTI_SOURCE_EVIDENCE`).
- **PostgreSQL & Ollama Concurrency Safety**:
  - Rejects duplicate concurrent runs on the same project with HTTP `409` (`EVALUATION_ALREADY_RUNNING`) and automatically marks stale/interrupted `running` records failed on recovery.
  - Keeps database transactions short: reads state, releases the DB session while FAISS indexing + Ollama inference execute, then commits per-contractor results atomically.
  - Caches extracted `ContractorProfile` JSON cleanly when uploaded document hashes and configured model remain unchanged.
