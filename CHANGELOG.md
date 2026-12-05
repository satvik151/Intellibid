# Changelog

All notable development milestones of **IntelliBid** are recorded below based on repository commits and verified builds.

## [Phase 1] — Backend Foundation & Frozen Contracts
- Established `core/contracts.py` frozen V1 Pydantic schemas and centralized configuration (`config.py`, `.env.example`).
- Implemented FastAPI REST endpoints, PostgreSQL 16 + SQLAlchemy ORM persistence, and PyMuPDF + selective Tesseract OCR PDF ingestion.

## [Phase 2 & 2.1A] — AI Evaluation, Hybrid Retrieval & Caching
- Integrated local Ollama inference (`qwen3:4b`) with versioned prompt templates under `prompts/`.
- Added `all-MiniLM-L6-v2` 384-d embeddings with FAISS `IndexFlatIP` + lexical hybrid retrieval and disk caching.
- Benchmarked `qwen3:4b` vs `qwen3:8b` on 6 GB VRAM hardware (`docs/MODEL_BENCHMARK.md`, `docs/PERFORMANCE_REPORT.md`).

## [Phase 2.1B] — Real-World Procurement Rules & BOQ Intelligence
- Added signature-aware `.xlsx` (`openpyxl`), legacy binary `.xls` (`xlrd`, macro-free), and `.csv` BOQ parsing.
- Implemented deterministic financial normalization, blank-vs-zero rate detection, concrete-grade/spec inequalities, safe `ast.parse` Bid Capacity evaluation, and technical-before-financial stage gating.
- Validated document ingestion against real public tender `JSBCCL/65/2026-27` (`65SBD.pdf` & `BOQ_164128.xls`).

## [Phase 3] — React Web Application & Flagship Hospital Demo
- Built the complete React 18 + Vite + Tailwind CSS + Recharts procurement workspace (`frontend/`), including BOQ comparison matrix, risk register, timeline/resource views, evidence inspector, and human review audit trail.
- Added the coherent synthetic `Integrated Multispeciality Hospital & Research Centre, Pune` flagship dataset (`150` BOQ items, `5` contractors) and `live_mini` quick-demo fixtures.

## [Initial Public Repository Preparation]
- Added original SVG logo, hero banner, GitHub social preview, and verified application screenshots under `docs/assets/`.
- Added `CONTRIBUTING.md`, `SECURITY.md`, `docs/ARCHITECTURE.md`, `docs/GETTING_STARTED.md`, `docs/DEMO_GUIDE.md`, `docs/LIMITATIONS.md`, and `.github/` templates.
