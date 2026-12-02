# IntelliBid Local Ollama Model Benchmark Report

## 1. Test Hardware & Software Environment

- **CPU:** AMD Ryzen 7 7840HS w/ Radeon 780M Graphics (8 cores / 16 logical processors)
- **System RAM:** 15.29 GB total (3.86 GB free at baseline audit)
- **GPU:** NVIDIA GeForce RTX 3050 6GB Laptop GPU + AMD Radeon(TM) Graphics
- **Python Environment:** Python 3.13.14 (`.venv`)
- **Inference Server:** Local Ollama `0.40.19` at `http://127.0.0.1:11434`
- **Inference Settings:** `temperature=0.0`, `stream=false`, `num_ctx=8192`, `think=false`, Pydantic JSON schema constrained output via `format`

## 2. Candidate Models Evaluated

| Model | Tag / Digest | Disk Size | Evaluation Status | Reason |
| :--- | :--- | :--- | :--- | :--- |
| `qwen3:4b` | `359d7dd4bcdab3d8` | 2.5 GB | Benchmarked | Approved default model from Phase 2 Amendment |
| `qwen3:8b` | `500a1f067a9f7826` | 5.2 GB | Benchmarked | Larger Qwen3 candidate for accuracy vs latency comparison |
| `qwen3:14b` | — | ~9+ GB | Not pulled / skipped | Exceeds practical 6 GB laptop VRAM / 15.29 GB RAM envelope (approved skip) |

## 3. Observed Comparative Benchmark (`eval/local_model_benchmark.py`)

Results recorded verbatim from `storage/benchmarks/model_benchmark.json` across the 8 standardized development benchmark tasks (13 live Ollama `/api/chat` requests per model, cache disabled):

| Metric | `qwen3:4b` (`359d7dd4bcdab3d8`) | `qwen3:8b` (`500a1f067a9f7826`) |
| :--- | :---: | :---: |
| Raw monetary accuracy (dev cases) | **3 / 3** | 2 / 3 |
| Grounded monetary accuracy (dev cases) | **3 / 3** | 2 / 3 |
| Tender extraction check | `true` | `true` |
| Technical deviation check (`M25` vs `M30`) | `false` | **`true`** |
| Timeline extraction check (`24 months`) | `true` | `true` |
| Scope status accuracy (`Included`/`Partial`/`Excluded`/`Not Found`) | **4 / 4** | **4 / 4** |
| Valid structured JSON rate | **1.0** (13/13) | **1.0** (13/13) |
| Unsupported / fabricated evidence rate | **0.0** | **0.0** |
| Failed / timed-out requests | **0** | **0** |
| Median task latency | **19.48 s** | 27.31 s |
| P95 task latency | **34.36 s** | 39.97 s |
| Total model load duration | **0.07 s** | 8.98 s |
| Total prompt eval duration | **11.68 s** (6,457 tokens) | 38.42 s (6,535 tokens) |
| Total token generation duration | **153.99 s** (2,514 tokens) | 179.14 s (1,675 tokens) |

### 3.1 Impact of Prompt Clarifications & Grounding on `qwen3:4b`
During live benchmarking on `qwen3:4b`, an initial run before updating `prompts/tender_extract_v2.md` (`v2.2`), `prompts/contractor_extract_v2.md` (`v2.2`), label-only evidence widening, and anchored omission recovery scored `1/3` on monetary extraction because top-level `estimated_budget` and `annual_turnover` fields were left `null` by the model. After applying those fixes (`commit 3a6719c`), `qwen3:4b` improved from **`1/3` to `3/3`** on both raw and grounded financial dev cases.

## 4. Model Selection & Configuration Guidance

- **Active Default (`LLM_MODEL=qwen3:4b`):** Retained in `.env.example` / `core/config.py` per the Phase 2 Local AI Amendment because it delivers ~28% lower median task latency (`19.48s` vs `27.31s`), near-zero warm load overhead (`0.07s` vs `8.98s`), and 100% JSON schema compliance inside the 6 GB laptop GPU budget.
- **When to Configure `LLM_MODEL=qwen3:8b` in `.env`:** On the technical concrete-grade deviation task (`M25` proposed vs `M30` required), `qwen3:8b` accurately detected the technical deviation whereas `qwen3:4b` did not. Users running high-stakes technical evaluations who can accept ~27–40s per task and higher memory pressure can switch via `.env` without code changes.
- **Scope Caveat:** These figures come from the 8 controlled synthetic benchmark tasks in `eval/dev_fixtures.py` and do not represent calibrated accuracy across unseen real-world procurement tenders.
