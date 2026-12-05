# IntelliBid System Architecture

IntelliBid is structured as a **four-layer modular architecture** designed for local-first execution, deterministic financial accuracy, and strict separation of domain logic from web transport.

```mermaid
flowchart TD
    U[Procurement Evaluator] --> FE[React 18 + Vite + Tailwind Frontend]
    FE -->|REST JSON| BE[FastAPI Backend & Orchestration]
    BE --> ING[Document Processing: PyMuPDF, Tesseract OCR, xlrd, openpyxl]
    ING --> CORE[Core Intelligence Engine]
    CORE --> AI[Local LLM: Ollama + Qwen3 4B]
    CORE --> RET[Hybrid Search: MiniLM + FAISS IndexFlatIP + BM25]
    CORE --> DET[Deterministic Rules: BOQ Audit, AST Bid Capacity, Precedence]
    AI --> EV[Evidence Grounding & Citations]
    RET --> EV
    DET --> EV
    EV --> DB[(PostgreSQL 16 + Persisted FAISS Index)]
    DB --> BE
```

## 1. Layer Breakdown

1. **Presentation Layer (`frontend/`):** React 18 + TypeScript SPA with Recharts analytics, BOQ Comparison Matrix, Risk Register, Evidence Inspector, and human review workflows. All UI metrics are loaded dynamically from FastAPI endpoints.
2. **API & Job Control Layer (`backend/`):** FastAPI routers (`/api/v2`), SQLAlchemy ORM models, local file storage, and duplicate-run locking (`HTTP 409` on concurrent project runs).
3. **Domain & Intelligence Core (`core/`):** Strictly decoupled from `backend/` (`core/` never imports `backend/`). Includes:
   - `core/parsing/`: Digital PDF + selective Tesseract OCR, `.xlsx`, macro-free legacy `.xls`, and `.csv` ingestion.
   - `core/extraction/`: Tender rule, BOQ hierarchy, equipment/personnel, and conflict extractors.
   - `core/matching/`: `all-MiniLM-L6-v2` (384-d) + FAISS `IndexFlatIP` + lexical hybrid retrieval.
   - `core/financial/` & `core/evaluation/`: `Decimal` BOQ arithmetic audit, blank-vs-zero detection, safe `ast.parse` Bid Capacity, concrete-grade inequalities, and strict status precedence (`Excluded > Partial > Unclear > Included`).
   - `core/llm/`: Local Ollama client (`qwen3:4b`) with SHA-256 disk caching and versioned prompts (`prompts/`).
4. **Persistence Layer:** PostgreSQL 16 (via Docker Compose) for relational project/BOQ/finding/evidence state, plus local FAISS index and cache directories (`storage/`).

## 2. Deep-Dive References

- [AI Architecture](AI_ARCHITECTURE.md)
- [BOQ Architecture](BOQ_ARCHITECTURE.md)
- [Tender Evaluation Rules](TENDER_EVALUATION_RULES.md)
- [API Reference](API_REFERENCE.md)
- [V2 Scope & Frozen Contracts](INTELLIBID_V2_SCOPE.md)
