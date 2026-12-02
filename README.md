# IntelliBid

**Automated Construction Bid Leveling & Scope-Gap Detection System (B.Tech CSE Capstone Project)**

> **Current Status:** Milestone **M1 (In Progress — P02-A Frozen Data Contracts)** — M0 environment setup and the frozen Pydantic v2 data contracts (`core/contracts.py`) are implemented. SQLAlchemy database models, centralized configuration, PDF parsing, extraction, semantic matching, scope-gap detection, API endpoints, and frontend UI logic are not implemented yet.

---

## 1. Problem Statement

General contractors and estimators frequently receive subcontractor bids in inconsistent, unstructured PDF formats (including scanned documents). Comparing 2–3 competing bids line-by-line against a master trade scope checklist is manual, error-prone, and time-consuming—making it easy to miss exclusions, allowances, reduced quantities, or unquoted scope gaps before awarding a contract.

## 2. Proposed Solution

IntelliBid is a planned NLP-based system that will ingest 2–3 subcontractor bid PDFs alongside a master electrical scope checklist, extract structured scope and pricing evidence, semantically match bid line items to master scope items, detect scope gaps with explicit coverage classifications (`Included`, `Partial`, `Excluded`, `Not Found`, `Unclear`), and present evidence-backed comparisons in a web dashboard.

## 3. MVP Scope

- **Trade & Division:** Electrical trade — **CSI Division 26**
- **Document Formats:** English-language digital and scanned PDFs
- **Comparison Size:** 2–3 subcontractor bids per analysis against a master electrical scope checklist

## 4. Implementation Status: Implemented vs. Planned

### Implemented (M0 & M1 Partial: P02-A)
- Repository skeleton (`backend/`, `core/`, `frontend/`, `data/`, `eval/`, `prompts/`, `tests/`)
- Environment configuration (`pyproject.toml`, `requirements.txt`, `.env.example`, `.gitignore`)
- PostgreSQL 16 Docker Compose configuration (`docker-compose.yml`)
- Binding development rules and status taxonomy (`AGENTS.md`)
- Environment verification test suite (`tests/test_environment.py`)
- Frozen Pydantic v2 data contracts (`core/contracts.py`: `Page`, `Chunk`, `BidItem`, `Requirement`, `Status`, `Finding`) and contract tests (`tests/test_contracts.py`)

### Planned (Remaining M1 & Milestones M2–M10 — Not Yet Implemented)
- **M1 (remaining):** Database schema (SQLAlchemy + PostgreSQL) and centralized configuration (`config.py`)
- **M2:** PDF parsing and OCR pipeline (`PyMuPDF` + `pytesseract`)
- **M3:** Structured bid and master scope extraction
- **M4:** Semantic matching (`sentence-transformers` `all-MiniLM-L6-v2` + `FAISS IndexFlatIP`)
- **M5:** Scope-gap classification and precedence logic
- **M6:** Versioned LLM prompt integration and evidence verification
- **M7:** FastAPI backend API endpoints
- **M8:** React + Vite + Tailwind CSS comparison dashboard
- **M9:** End-to-end integration and evaluation harness (`eval/`)
- **M10:** Final validation, benchmarking, and capstone demo polish

## 5. Approved Technology Stack

- **Language & Runtime:** Python 3.11+
- **Backend & Validation:** FastAPI, Pydantic v2
- **Database & ORM:** PostgreSQL 16 (via Docker Compose), SQLAlchemy
- **PDF & OCR (planned M2):** PyMuPDF, Tesseract via `pytesseract`
- **Embeddings & Vector Search (planned M4):** `sentence-transformers` (`all-MiniLM-L6-v2`), `FAISS IndexFlatIP`
- **LLM Integration:** Locally hosted **Ollama** (`http://127.0.0.1:11434`, default `qwen3:4b`, no API key required) via `httpx`
- **Frontend (planned Phase 3):** React, Vite, Tailwind CSS
- **Testing & Code Quality:** `pytest`, `Ruff`

### Local AI Setup (Ollama)

Install Ollama locally and pull the default model before running AI extraction/evaluation:

```powershell
ollama pull qwen3:4b
```

Verify Ollama is serving locally on `http://127.0.0.1:11434`:

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:11434/api/tags
```

## 6. Repository Structure

```text
Intellibid/
├── backend/                # FastAPI application package (placeholder)
├── core/                   # Core NLP & domain logic (must not import backend/)
│   ├── contracts.py        # Frozen Pydantic v2 data contracts (P02-A)
│   ├── parsing/            # PDF & OCR parsing (planned M2)
│   ├── extraction/         # Structured extraction (planned M3)
│   ├── matching/           # Semantic matching (planned M4)
│   ├── gaps/               # Scope-gap detection (planned M5)
│   └── llm/                # Hosted LLM client & helpers (planned M6)
├── frontend/               # React + Vite + Tailwind UI (planned M8)
├── data/
│   ├── master_scopes/      # Master electrical scope checklists
│   └── bids/               # Sample/input subcontractor bids
├── eval/                   # Evaluation scripts & metrics (planned M9)
├── prompts/                # Versioned LLM prompt templates (planned M6)
├── tests/
│   ├── test_contracts.py   # Pydantic data contract tests
│   └── test_environment.py # M0 environment verification tests
├── .env.example            # Template environment variables for local PostgreSQL
├── .gitignore
├── pyproject.toml          # Project metadata, pytest, and Ruff configuration
├── requirements.txt        # Pinned Python dependencies (pydantic, pytest, ruff)
├── docker-compose.yml      # Local PostgreSQL 16 service
├── AGENTS.md               # Binding rules and status definitions
└── README.md
```

> Note: `data/gold/` and `data/splits.json` are protected dataset resources added separately and must never be edited or regenerated by coding agents.

---

## 7. Windows Setup & Usage Instructions

### Prerequisites

Ensure the following are installed and available in PowerShell:
- **Python 3.11+** (standard Windows installer with `pip` and `venv`)
- **Git**
- **Docker Desktop** (running) with **Docker Compose**
- **Node.js & npm** (for upcoming frontend milestones)

Check versions:

```powershell
python --version
git --version
docker --version
docker compose version
node --version
npm --version
```

### Virtual Environment Setup

From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

*(Optional activation in PowerShell: `.\.venv\Scripts\Activate.ps1`)*

### Environment Variables

Create a local `.env` file if it does not already exist:

```powershell
Copy-Item .env.example .env
```

Never commit `.env` to Git.

### PostgreSQL Startup & Shutdown (Docker Compose)

Validate configuration:

```powershell
docker compose config --quiet
```

Start PostgreSQL in the background:

```powershell
docker compose up -d
docker compose ps
```

Verify readiness and database connectivity:

```powershell
docker compose exec -T postgres pg_isready -U intellibid -d intellibid
docker compose exec -T postgres psql -U intellibid -d intellibid -c "SELECT 1;"
```

Stop PostgreSQL (preserving data in the named volume):

```powershell
docker compose down
```

### Tests and Linting

Run environment tests:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Run Ruff linting and formatting checks:

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
```
