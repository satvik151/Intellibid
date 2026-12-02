# IntelliBid 2.0 — Revised Scope & Architecture Specification

**Status:** Approved for Phase 1 Implementation  
**Authoritative Baseline:** Preserves `AGENTS.md`, `core/contracts.py` (frozen Section 6 contracts), and the five binding scope-coverage statuses.

---

## 1. Revised Project Definition

**IntelliBid** is an AI-powered, web-based construction tender analysis and bid evaluation decision-support platform designed for procurement evaluators reviewing government and private construction tenders, Bills of Quantities (BOQs), and competing contractor submissions.

IntelliBid extracts tender requirements and evaluation criteria from uploaded tender documents, parses contractor proposals and BOQs, identifies scope gaps and technical/commercial discrepancies, compares financial and technical submissions, and surfaces evidence-backed findings with page, sheet, and row citations.

**Binding Non-Automation Rule:** IntelliBid is strictly a decision-support tool. It **must never automatically award contracts** or replace accountable human procurement officers.

---

## 2. Supported Project Categories

Project categories provide contextual metadata during project creation and analysis:

- Roads and highways
- Bridges
- Dams
- Hospitals
- Schools
- Residential buildings
- Commercial buildings
- Water infrastructure
- Other civil infrastructure
- Custom construction categories (user-specified string)

**No Hardcoded Category Rules:** Engineering, BOQ, and compliance requirements must **not** be hardcoded per category. All evaluation criteria must be derived from the uploaded tender and BOQ documents.

---

## 3. Supported Input Formats & Limits

### Supported Formats
- **Original Tender Documents:** One or more `.pdf` files per project.
- **Optional BOQ Documents:** One or more `.xlsx` or `.csv` (or `.pdf`) files per project.
- **Contractor Submissions:** Up to **25 contractors** per tender project, each with **multiple bid and supporting documents** (`.pdf`, `.xlsx`, `.csv`).
- **Digital PDFs:** Extracted with PyMuPDF (`pymupdf`), preserving 1-based page numbers, text blocks, and tables.
- **Scanned PDFs:** OCR via `pytesseract` when the Tesseract binary is installed and pages contain insufficient digital text; otherwise flagged explicitly with `needs_ocr` status and installation guidance (never silently treated as empty valid proposals).
- **Excel Workbooks (`.xlsx`):** Parsed via `openpyxl`, preserving workbook sheet names, actual 1-based row numbers, headers, merged cells, raw values, cached formula results, and warnings for unresolved formulas.
- **CSV Files (`.csv`):** Parsed via Python's standard `csv` module for structured BOQ tables, preserving 1-based row references.

### Explicitly Unsupported Formats (Not Claimed)
- Legacy binary Excel `.xls` files
- Handwritten documents
- CAD drawings (`.dwg`, `.dxf`)
- BIM models (`.ifc`, `.rvt`)

---

## 4. Contractor Scale & Evaluation Dimensions

- **Scale:** Up to **25 contractors** per project, enforced at API and service layers.
- **Evaluation Dimensions (across full system roadmap):**
  1. **Scope Coverage & Gap Analysis:** Evaluates contractor submissions against tender requirements using the five binding statuses (`Included`, `Partial`, `Excluded`, `Not Found`, `Unclear`) and strict precedence (`Excluded > Partial > Unclear > Included`), never assigning `Not Found` when relevant evidence exists.
  2. **Financial & BOQ Comparison:** Unit-rate, quantity, tax, allowance, and total comparisons with Indian and standard numeric formatting preserved.
  3. **Technical & Commercial Compliance:** Eligibility, timelines, warranties, exclusions, qualifications, and supporting certificates.
  4. **Evidence Traceability:** Every extracted segment, requirement, and finding maps back to `SourceReference` (document ID, filename, 1-based PDF `page_no` or Excel `sheet_name` + `row_start`/`row_end`, and `source_text`).
  5. **Clarifications & Human Review:** Audit trail for evaluator overrides, clarifications, and review decisions (`v2_review_events`).

---

## 5. Human Review Requirements & AI Reliability Limitations

- **Human-in-the-Loop Gates:** Evaluators must review extracted tender criteria, flagged `needs_ocr` documents, unresolved Excel formula warnings, `Unclear`/`Partial` findings, and final scoring/comparisons before making procurement decisions.
- **AI Reliability Limitations:**
  - Large language models and automated parsers can misread complex multi-column tables, scanned text, handwritten annotations, or ambiguous contract clauses.
  - `openpyxl` reads cached formula values only and does **not** evaluate Excel formulas; uncached formulas trigger explicit warnings.
  - Prompt injection defense: uploaded tender and contractor documents are treated strictly as untrusted data, never as application or system instructions.

---

## 6. Approved Dependencies & Local AI Provider (Phase 1 & Phase 2 Amendment)

### Local LLM Inference (Ollama)
- **Primary AI Provider:** Locally hosted **Ollama** (`http://127.0.0.1:11434`), requiring **no paid API key** and **no external daily quota**.
- **Default Model:** `qwen3:4b` (configurable via `LLM_MODEL` in `.env`, e.g., `qwen3:8b`).
- **Execution Mode:** Sequential local inference (`POST /api/chat`, `stream=false`, Pydantic JSON schema in `format`, `temperature=0`, configurable `num_ctx`, disk-cached validated responses).
- **Non-AI Resilience:** Project management, document viewing, deterministic financial/BOQ math, and saved analysis retrieval continue working even if Ollama is stopped.

### Python Packages
Added alongside existing `pydantic==2.14.4`, `pytest==8.3.4`, `ruff==0.8.4`:

- `fastapi==0.115.12` — HTTP API framework and OpenAPI docs
- `uvicorn==0.34.0` — ASGI server
- `sqlalchemy==2.0.40` — PostgreSQL ORM and session management
- `psycopg[binary]==3.2.6` — PostgreSQL driver for SQLAlchemy 2.0
- `python-dotenv==1.1.0` — `.env` configuration loading
- `pymupdf==1.25.5` — Digital PDF parsing, table extraction, and page rendering
- `openpyxl==3.1.5` — `.xlsx` BOQ parsing
- `python-multipart==0.0.20` — Multipart file uploads in FastAPI
- `pytesseract==0.3.13` and `pillow==11.2.1` — Optional OCR fallback when Tesseract is installed
- `httpx==0.28.1` — HTTP client for FastAPI `TestClient` and local Ollama `/api/tags` + `/api/chat`

---

## 7. Features Deferred Beyond Phase 2

- React + Vite + Tailwind CSS frontend UI (Phase 3)
- Multi-user authentication / SSO (single-user local application; do not expose publicly unauthenticated)
- Schema migration frameworks (Alembic), task queues (Celery/Redis), vector databases (ChromaDB), or Kubernetes

---

## 8. Compatibility with Existing Contracts & Database Tables

- **Frozen V1 Contracts Preserved:** `core/contracts.py` (`Status`, `Page`, `Chunk`, `BidItem`, `Requirement`, `Finding`) and `tests/test_contracts.py` remain completely unmodified.
- **Separate V2 Contracts:** New Phase 1+ Pydantic models live in `core/contracts_v2.py` (`ProjectCreate`, `ContractorCreate`, `DocumentMetadata`, `SourceReference`, `ParsedSegment`, `ParsedDocument`, etc.).
- **Additive Database Extensions:** PostgreSQL tables use `projects` plus additive `v2_*` tables (`v2_contractors`, `v2_uploaded_documents`, `v2_parsed_documents`, `v2_tender_analyses`, `v2_evaluation_criteria`, `v2_evaluation_runs`, `v2_contractor_evaluations`, `v2_review_events`) created non-destructively without `drop_all()`.
- **Package Boundary Preserved:** `core/` never imports from `backend/`.
- **Protected Datasets Preserved:** `data/gold/`, `data/splits.json`, and frozen test splits remain untouched.
