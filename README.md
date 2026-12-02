# IntelliBid 2.0

**AI-Powered Construction Tender Analysis & Bid Evaluation System (B.Tech CSE Capstone Project)**

> **Current Status:** **Phase 1, Phase 2 (2.1A + 2.1B), & Phase 3 Complete (Full-Stack Web Application Ready)** — FastAPI + PostgreSQL backend, PDF/OCR + `.xlsx` + legacy BIFF8 `.xls` + `.csv` parsing, deterministic monetary/spec/formula/rule engines, hybrid `all-MiniLM-L6-v2` + FAISS retrieval, local **Ollama (`qwen3:4b`)** evaluation, and the complete **React + Vite + Tailwind CSS** procurement web application are implemented and verified (**192 backend pytest tests + 15 frontend Vitest tests**). Binary PDF/XLSX export remains a Phase 4 deliverable alongside final evaluation/documentation.

---

## 1. Problem Statement & Solution Overview

Construction tenders frequently distribute complex SBD rules, cross-clauses, equipment/personnel annexures, and legacy `.xls` Bill of Quantities (BOQs) alongside competing contractor bid submissions. Manual comparison across up to 25 bidders easily misses hidden exclusions, modified item dimensions (`10 mm` vs `12 mm`), grade substitutions (`M25` vs `M30`), blank-rate pricing traps, arithmetic mismatches, and Indian-formatted monetary discrepancies (`Rs. 851,74,29,356.00`).

IntelliBid 2.0 provides an auditable decision-support backend that:

- Ingests `.pdf` (digital + Tesseract OCR), `.xlsx` (`openpyxl`), legacy binary `.xls` (`xlrd`, macro-free), and `.csv` documents with strict magic-byte signature validation.
- Extracts tender eligibility, financial formulas (`A * N * 2 - B`), equipment/personnel requirements, conflicts, pricing rules, and technical-before-financial stage gates.
- Keeps human reviewers in control: extracted criteria require human review/approval before contractor evaluation, findings support overrides, and IntelliBid never issues automatic contract awards.
- Evaluates contractor submissions with deterministic `Decimal` calculations, hybrid FAISS (`IndexFlatIP`) + lexical retrieval, and bounded local Ollama inference (`qwen3:4b`, zero API keys or external quotas).
- Preserves page, sheet, cell (`A14`), and verbatim source-text provenance while enforcing the binding `AGENTS.md` scope status precedence (`Excluded > Partial > Unclear > Included`).

---

## 2. Implemented Capabilities & Documentation Map

- **Core Architecture & V2 Scope:** [docs/INTELLIBID_V2_SCOPE.md](docs/INTELLIBID_V2_SCOPE.md), [docs/AI_ARCHITECTURE.md](docs/AI_ARCHITECTURE.md)
- **Model Benchmarks & Performance:** [docs/MODEL_BENCHMARK.md](docs/MODEL_BENCHMARK.md), [docs/PERFORMANCE_REPORT.md](docs/PERFORMANCE_REPORT.md), [docs/EVALUATION_REPORT.md](docs/EVALUATION_REPORT.md)
- **Phase 2.1B Real-World & Procurement Guides:**
  - [docs/REAL_WORLD_VALIDATION.md](docs/REAL_WORLD_VALIDATION.md) — audit & benchmark metrics on real government tender `JSBCCL/65/2026-27` (`65SBD.pdf` + `BOQ_164128.xls`)
  - [docs/BOQ_ARCHITECTURE.md](docs/BOQ_ARCHITECTURE.md) — signature checks, legacy BIFF8 `.xls` parsing, header discovery, blank-vs-zero rates, and spec matching
  - [docs/TENDER_EVALUATION_RULES.md](docs/TENDER_EVALUATION_RULES.md) — conflicts, safe AST formulas, 3-valued condition trees, spec inequalities, and financial stage gating
  - [docs/API_REFERENCE.md](docs/API_REFERENCE.md) — complete `/api/v2` FastAPI endpoint catalog

---

## 3. Approved Technology Stack

- **Language & Runtime:** Python 3.13 (`3.11+` supported)
- **Backend & Validation:** FastAPI `0.115.12`, Pydantic `2.14.4` (V1 contracts frozen in `core/contracts.py`; additive V2 contracts in `core/contracts_v2.py` & `core/contracts_v2_eval.py`)
- **Database & ORM:** PostgreSQL `16` (Docker Compose) + SQLAlchemy `2.0.40`
- **Document Parsing & OCR:** PyMuPDF `1.25.5`, `pytesseract` `0.3.13` + Tesseract OCR, `openpyxl` `3.1.5` (`.xlsx`), `xlrd` `2.0.1` (macro-free `.xls`)
- **Embeddings & Vector Search:** `sentence-transformers/all-MiniLM-L6-v2` (384-d L2-normalized vectors via `sentence-transformers` `6.3.0` / ONNX Runtime `1.32.0`) + `faiss-cpu` `1.16.0` (`IndexFlatIP`)
- **Local LLM Provider:** Ollama (`http://127.0.0.1:11434`, default `qwen3:4b`, no API key required) via `httpx` `0.28.1`
- **Testing & Code Quality:** `pytest` `8.3.4`, `Ruff` `0.8.4`, `Vitest` + React Testing Library
- **Frontend (Phase 3 Complete):** `React` `18.3`, `Vite` `7.3`, `Tailwind CSS` `4.0`, `React Router` `7.2`, `Recharts` `2.15`, `Lucide React`

---

## 4. Repository Structure

```text
Intellibid/
├── backend/                # FastAPI routers, ORM models, storage & orchestration services
├── core/                   # Domain logic (never imports backend/)
│   ├── contracts.py        # Frozen V1 contracts (unchanged)
│   ├── contracts_v2.py     # Additive V2 document, coordinate & workbook contracts
│   ├── contracts_v2_eval.py# Additive V2 criterion, rule, formula, stage & comparison contracts
│   ├── parsing/            # PDF/OCR, dual-engine XLS/XLSX/CSV & chunking
│   ├── extraction/         # Tender rules, specs, BOQ hierarchy & criterion extractors
│   ├── financial/          # Indian/international monetary normalization & arithmetic
│   ├── matching/           # SentenceTransformer/ONNX embeddings, FAISS store & BOQ spec matcher
│   ├── evaluation/         # Spec evaluator, safe AST formulas, 3-valued conditions & engine
│   └── llm/                # Shared LLMClient, disk cache & local Ollama client
├── docs/                   # Architecture, benchmark, real-world validation & API docs
├── eval/                   # Evaluation & real-world benchmark harnesses
├── prompts/                # Versioned prompt markdown templates
├── tests/                  # Pytest unit, API, Postgres & real-world integration suites
├── .env.example            # Template environment configuration (no real secrets)
├── docker-compose.yml      # Local PostgreSQL 16 service
└── AGENTS.md               # Binding rules & status precedence definitions
```

---

## 5. Windows Setup & Verification

### 1. Environment & Dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Default local Ollama configuration in `.env.example` (no API key required):

```env
ALLOWED_EXTENSIONS=.pdf,.xlsx,.xls,.csv
LLM_PROVIDER=ollama
LLM_API_KEY=
LLM_MODEL=qwen3:4b
LLM_BASE_URL=http://127.0.0.1:11434
LLM_TIMEOUT_SECONDS=300
LLM_MAX_RETRIES=2
LLM_TEMPERATURE=0
LLM_CACHE_ENABLED=true
LLM_CONTEXT_SIZE=8192
```

### 2. Start PostgreSQL & Local Ollama

```powershell
docker compose up -d
docker compose exec -T postgres pg_isready -U intellibid -d intellibid

ollama pull qwen3:4b
Invoke-RestMethod -Uri http://127.0.0.1:11434/api/tags
```

### 3. Run API Server & Frontend Web App (Local Development)

Start FastAPI backend (`http://127.0.0.1:8000`):

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

In a second terminal, install frontend dependencies and start Vite (`http://127.0.0.1:5173`):

```powershell
cd frontend
npm ci
npm run dev
```

Interactive OpenAPI schema: `http://127.0.0.1:8000/docs`

### 4. Tests, Linting, Production Build & Real-World Benchmark

```powershell
# Backend tests + lint
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .

# Frontend tests + production bundle
cd frontend
npm ci
npm test
npm run build

# Optional live benchmark against data/real_world/JSBCCL_65_2026_27/
.\.venv\Scripts\python.exe eval/real_world_benchmark.py
```
