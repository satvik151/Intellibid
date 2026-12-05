<div align="center">
  <img src="docs/assets/intellibid-banner.svg" alt="IntelliBid — AI-Powered Construction Procurement Intelligence" width="100%"/>

  <br/><br/>

  <h1>IntelliBid</h1>
  <p><strong>AI-Powered Construction Tender Analysis and Bid Evaluation System</strong></p>
  <p><em>Smarter tender analysis. Clearer contractor comparisons. Evidence-backed decisions.</em></p>

  <p>
    <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python"/>
    <img src="https://img.shields.io/badge/FastAPI-0.115-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI"/>
    <img src="https://img.shields.io/badge/React-18.3-61DAFB?style=for-the-badge&logo=react&logoColor=black" alt="React"/>
    <img src="https://img.shields.io/badge/Vite-7.3-646CFF?style=for-the-badge&logo=vite&logoColor=white" alt="Vite"/>
    <img src="https://img.shields.io/badge/Tailwind_CSS-4.0-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white" alt="Tailwind CSS"/>
    <img src="https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white" alt="PostgreSQL"/>
    <img src="https://img.shields.io/badge/Ollama-Qwen3%3A4b-1E293B?style=for-the-badge" alt="Ollama Qwen3"/>
    <img src="https://img.shields.io/badge/FAISS-Vector_Search-0D9488?style=for-the-badge" alt="FAISS"/>
    <img src="https://img.shields.io/badge/Status-Local_Academic_Prototype-B45309?style=for-the-badge" alt="Project Status"/>
  </p>

  <p>
    <a href="#key-features">Explore Features</a> •
    <a href="#application-screenshots">Screenshots</a> •
    <a href="#intellibid-in-action">IntelliBid in Action</a> •
    <a href="#system-architecture">Architecture</a> •
    <a href="#getting-started">Getting Started</a> •
    <a href="#testing">Testing</a> •
    <a href="#future-scope--roadmap">Roadmap</a> •
    <a href="#contributors">Contributors</a>
  </p>
</div>

---

## About IntelliBid

**IntelliBid** is an AI-powered construction tender analysis and contractor bid evaluation platform that transforms complex procurement documents into structured, comparable, and evidence-backed findings.

It combines intelligent document processing, locally hosted language models (`Qwen3` via `Ollama`), hybrid semantic retrieval (`MiniLM` + `FAISS`), and deterministic Python evaluation rules to help teams understand financial, technical, eligibility, and contractual differences across competing contractor submissions.

- **Human-in-the-Loop Decision Support:** IntelliBid supports human procurement evaluation rather than automatically awarding contracts.
- **Target Users:** Procurement evaluators, construction project managers, engineering consultants, tender evaluation committees, and infrastructure procurement teams.
- **Project Status:** Academic capstone decision-support prototype (MIT World Peace University, Pune — B.Tech CSE, 2026–2027), currently running locally.

---

## Motivation & Problem Statement

Construction tenders distribute critical obligations across 100+ page Standard Bidding Documents (SBDs), technical specifications, addenda, and multi-hundred-row Bills of Quantities (BOQs). Manual spreadsheet review across multiple bidders struggles with:

- Large PDFs (including scanned annexures) and legacy `.xls` BOQs with hidden columns.
- Hidden scope exclusions, concrete-grade substitutions (`M25` vs `M30`), and arithmetic discrepancies.
- Blank-rate vs. explicit `₹0.00` pricing traps and inconsistent GST tax treatments.
- Weak auditability linking review conclusions back to exact source pages and spreadsheet cells.

> **Why Lowest Price Alone Is Misleading:** Contractor A submits a cheaper total quotation (`₹104.25 Cr`) while Contractor B quotes higher (`₹118.40 Cr`). However, Contractor A prices specialist Medical Gas and STP items at `₹0.00`, carries arithmetic discrepancies, and lacks required Bid Capacity. Comparing only the headline price risks costly mid-project disputes.

| Conventional Manual Evaluation | IntelliBid-Assisted Evaluation |
| :--- | :--- |
| Days of manual PDF reading across bulky submissions | Automated PDF + selective Tesseract OCR + `.xls`/`.xlsx`/`.csv` extraction |
| Easy to overlook hidden exclusions or `M25` vs `M30` grade swaps | Hybrid `MiniLM + FAISS` retrieval + deterministic spec & precedence checks |
| Manual spreadsheet checks miss blank vs `₹0.00` or math drift | `Decimal` BOQ normalization, arithmetic audit & safe AST Bid Capacity |
| Scattered notes with weak page-level traceability | Verbatim quoted evidence spans with page numbers, sheet & cell coordinates |
| Headline L1 price dominates early shortlisting | Side-by-side financial, technical, schedule, resource & risk dashboards |

---

## Key Features

### Intelligent Document Processing
- Digital `.pdf` extraction (`PyMuPDF`) with automatic selective **Tesseract OCR** on scanned pages.
- Dual-engine Excel parsing supporting modern `.xlsx` (`openpyxl`), macro-free legacy binary `.xls` (`xlrd`), and `.csv` with magic-byte validation.
- Structured BOQ hierarchy extraction separating section headings from priceable work items and recording exact page, sheet, and cell (`A14`) provenance.

### Local AI & Semantic Search
- Locally hosted **Qwen3 (`qwen3:4b`)** via **Ollama** — zero external LLM API keys or cloud data transmission.
- Dynamic tender requirement extraction with human criteria review/approval gates.
- `all-MiniLM-L6-v2` (384-d) embeddings indexed in **FAISS (`IndexFlatIP`)** combined with lexical matching for evidence-grounded clause interpretation.

### Procurement Evaluation
- Financial normalization, BOQ unit-rate & quantity comparison, blank-vs-zero detection, and GST basis tracking.
- Technical specification evaluation (`Included`, `Partial`, `Excluded`, `Not Found`, `Unclear`) enforcing strict precedence (`Excluded > Partial > Unclear > Included`).
- Experience, mandatory documentation, equipment/personnel schedules, completion-period checks, commercial terms, and tender conflict detection.
- Conditional eligibility and safe `ast.parse` Bid Capacity calculation (`(A * N * 2) - B`), preserving `Unknown` when inputs like `B` are missing.

### Analytics Dashboard & Explainability
- Interactive **React + Recharts** workspace: Project Overview, Financial Analysis, Technical Compliance, BOQ Comparison Matrix, Risk Register, Eligibility/Resources, Timeline, Printable Report, and Human Review Audit Trail.
- Deterministic financial calculations, SHA-256 LLM response caching, stage-gated financial unlock, and duplicate-run locking (`HTTP 409`).

---

## Application Screenshots

> Captured from the running IntelliBid application on the synthetic **Integrated Multispeciality Hospital & Research Centre, Pune** demonstration project.

<div align="center">
  <img src="docs/assets/screenshots/01-dashboard.png" alt="IntelliBid Project Overview Dashboard" width="92%"/>
  <p><em>Project Overview Dashboard — 8-stage procurement workflow bar, 76 parsed documents, 11 approved criteria, and completed evaluation run telemetry.</em></p>
</div>

<br/>

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/assets/screenshots/02-financial-analysis.png" alt="Financial Analysis Dashboard" width="100%"/><br/>
      <strong>Financial Analysis</strong> — Quoted vs. comparable totals against the ₹120 Cr baseline with tax-basis &amp; arithmetic warnings.
    </td>
    <td width="50%" align="center">
      <img src="docs/assets/screenshots/03-technical-compliance.png" alt="Technical Compliance and Scope Coverage" width="100%"/><br/>
      <strong>Technical Compliance</strong> — Contractor outcomes under strict <code>Excluded &gt; Partial &gt; Unclear &gt; Included</code> precedence.
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/assets/screenshots/04-boq-comparison.png" alt="Multi-Contractor BOQ Comparison Matrix" width="100%"/><br/>
      <strong>BOQ Comparison Matrix</strong> — Line-by-line comparison across 150 items highlighting <code>ARITHMETIC_DISCREPANCY</code> flags.
    </td>
    <td width="50%" align="center">
      <img src="docs/assets/screenshots/05-risk-analysis.png" alt="Risk Register and Clarifications" width="100%"/><br/>
      <strong>Risk Register</strong> — Tender-level inconsistencies and contractor risk priority distribution.
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/assets/screenshots/06-evidence-inspection.png" alt="Bid Capacity AST and Evidence Inspection" width="100%"/><br/>
      <strong>Bid Capacity &amp; Evidence</strong> — Safe AST formula inputs <code>A * N * 2 - B</code> linked to source documents.
    </td>
    <td width="50%" align="center">
      <img src="docs/assets/screenshots/08-timeline-comparison.png" alt="Eligibility and Resource Readiness" width="100%"/><br/>
      <strong>Eligibility &amp; Resources</strong> — Equipment, personnel, and documentation readiness across all five bidders.
    </td>
  </tr>
</table>

---

## IntelliBid in Action

To demonstrate end-to-end capabilities without exposing confidential real-world bids, IntelliBid includes a coherent **synthetic** flagship hospital tender (`Integrated Multispeciality Hospital & Research Centre, Pune` — `₹120.00 Crore` estimate, `24 months` limit, `150` BOQ items across `10` disciplines).

A procurement manager reviewing the five **synthetic** contractor submissions walks through:
1. **Budget Screening:** `ApexBuild` appears lowest (`₹104.25 Cr` stated), while `Vertex InfraWorks` (`₹118.40 Cr`) sits cleanly below the `₹120 Cr` estimate.
2. **BOQ & Technical Audit:** IntelliBid flags `3` arithmetic errors in `ApexBuild` (true computed total `₹104.80 Cr`), `12` zero-rated (`₹0.00`) Medical Gas & STP items, and insufficient Bid Capacity (`₹95 Cr < ₹120 Cr`).
3. **Schedule, Tax & Missing Data:** `TerraSpan` (`₹114.20 Cr`) excludes GST and proposes `28 months` (exceeding `24 months`); `Crestline` (`₹121.50 Cr`) leaves `3` blank cells, `2` explicit `₹0.00` cells, and omits `B` (`Unknown` Bid Capacity).
4. **Evidence-Backed Human Review:** Inspecting source quotes confirms `Vertex InfraWorks` (`₹118.40 Cr`, `₹795 Cr` Bid Capacity) and `Meridian` (`₹127.60 Cr`, `₹980 Cr` Bid Capacity) satisfy mandatory criteria — enabling an informed committee decision without automated award.

| Synthetic Contractor | Stated / Computed Total | Bid Capacity (`≥ ₹120 Cr`) | Key IntelliBid Findings |
| :--- | :--- | :--- | :--- |
| **Vertex InfraWorks Ltd** | ₹118.40 Cr / ₹118.40 Cr | ₹795 Cr (**Supported**) | Compliant across budget, schedule (`24m`), and technical scope |
| **ApexBuild Engineering** | ₹104.25 Cr / ₹104.80 Cr | ₹95 Cr (**Not Supported**) | `3` arithmetic errors, `12` ₹0.00 MGPS/STP items, M25/scope flags |
| **Meridian Construction** | ₹127.60 Cr / ₹127.60 Cr | ₹980 Cr (**Supported**) | Compliant full scope; above ₹120 Cr estimate (`+6.3%`) |
| **TerraSpan Projects** | ₹114.20 Cr (excl. GST) | ₹380 Cr (**Supported**) | Excludes GST; `28-month` schedule exceeds `24-month` limit |
| **Crestline Infrastructure** | ₹121.50 Cr / ₹121.50 Cr | **Unknown** (missing `B`) | `3` blank BOQ cells + `2` explicit `₹0.00` entries requiring clarification |

---

## System Architecture

```mermaid
flowchart TD
    A[Procurement Evaluator] --> B[React Frontend]
    B --> C[FastAPI Backend]
    C --> D[Document Processing]
    D --> E[Structured Document Data]
    E --> F[Local AI - Qwen3 and Ollama]
    E --> G[Semantic Retrieval - MiniLM and FAISS]
    F --> H[Evaluation Engine]
    G --> H
    H --> I[Evidence Validation]
    I --> J[PostgreSQL]
    J --> C
    C --> B
```

**Processing Pipeline:** `Documents` → `Extraction` → `AI Interpretation` → `Evidence Retrieval` → `Deterministic Evaluation` → `Dashboard`

For detailed layer diagrams and contracts, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## How AI & Deterministic Rules Work Together

IntelliBid uses **pretrained** models — no custom LLM training or fine-tuning is performed:

- **Qwen3 (`qwen3:4b`) via Ollama:** Interprets unstructured procurement clauses locally.
- **MiniLM (`all-MiniLM-L6-v2`):** Converts text chunks into 384-d semantic vectors.
- **FAISS (`IndexFlatIP`) + Hybrid Retrieval:** Combines exact/lexical matching with vector similarity to locate relevant contractor clauses.
- **Deterministic Python Evaluation:** Computes all BOQ `Decimal` totals, concrete-grade inequalities, Bid Capacity ASTs, and strict status precedence.
- **Evidence Grounding:** Every AI finding stores verbatim source quotes and page/cell references.

> **Practical Example:** If the tender requires **M30 concrete** and a contractor proposes **M25 concrete**, semantic retrieval locates the clause and deterministic Python comparison (`25 < 30`) flags the specification deviation without relying on LLM arithmetic. AI-generated interpretations are never assumed infallible and always require human review.

---

## Technology Stack

| Layer | Technologies | Purpose |
| :--- | :--- | :--- |
| **Frontend** | React `18.3`, Vite `7.3`, Tailwind CSS `4.0`, React Router `7.2`, Recharts `2.15` | Interactive dashboards, charts, BOQ matrix & evidence inspector |
| **Backend** | Python `3.11+` (tested `3.13`), FastAPI `0.115`, Pydantic `2.14` | REST APIs, stage-gate orchestration & schema validation |
| **Database** | PostgreSQL `16`, SQLAlchemy `2.0` | Relational persistence for projects, BOQs, findings & audit logs |
| **Local AI** | Ollama, Qwen3 (`qwen3:4b`) | Offline unstructured clause interpretation |
| **Semantic Search** | `all-MiniLM-L6-v2`, FAISS `1.16` (`IndexFlatIP`), ONNX Runtime | Hybrid vector + lexical evidence retrieval |
| **Document Processing** | PyMuPDF `1.25`, `pytesseract` / Tesseract, `xlrd` `2.0`, `openpyxl` `3.1` | Digital/scanned PDFs, legacy `.xls`, `.xlsx`, and `.csv` parsing |
| **Testing & Quality** | `pytest` `8.3`, `Ruff` `0.8`, `Vitest` `3.2` | Automated backend/frontend verification & linting |

---

## Engineering Highlights & Validation

- **Real-World Tender Ingestion (`JSBCCL/65/2026-27` — SNMMCH Dhanbad):**
  - `65SBD.pdf`: **108 / 108** pages extracted (`17` OCR-applied pages, `1,692` segments, `352` table rows) in `24.175s`.
  - `BOQ_164128.xls`: **2,182** rows parsed (**1,309** work items, `843` headings, `47` hidden columns filtered, macros skipped) in `0.203s`.
  - `1,732` FAISS vectors built in `10.582s` (reloaded in `0.0231s`); repeat evaluation cache reduced `288.46s` cold inference to `0.2954s`.
- **Local LLM Benchmark (`RTX 3050`, `6 GB VRAM`, `8` synthetic tasks):** `qwen3:4b` achieved `19.48s` median latency vs. `27.31s` for `qwen3:8b`.
- **Important Scope Distinctions:**
  - `JSBCCL/65/2026-27` validated **issuer tender documents and a blank employer BOQ template** — not genuine competing contractor bids.
  - Small development benchmarks (`n=4` retrieval dev queries) and `FakeLLMClient` 25-contractor orchestration tests do not establish universal real-world accuracy or live GPU throughput.

---

## Getting Started

Full setup and troubleshooting details are in [docs/GETTING_STARTED.md](docs/GETTING_STARTED.md).

### Prerequisites
- Python `3.11+` (`3.13` tested), Node.js `18+` / `20+`, Docker & Docker Compose, [Ollama](https://ollama.com), and Tesseract OCR (optional, for scanned PDFs).
- Benchmarked on ~`16 GB RAM` and `NVIDIA RTX 3050 (6 GB VRAM)`.

### Quick Start (Windows PowerShell — Verified)

```powershell
# 1. Clone and enter repository
git clone https://github.com/USERNAME/IntelliBid.git
cd IntelliBid

# 2. Backend virtual environment & packages
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env

# 3. Start PostgreSQL 16 and pull local Ollama model
docker compose up -d
ollama pull qwen3:4b

# 4. Run FastAPI backend (http://127.0.0.1:8000 | Docs: /docs)
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

# 5. In a second terminal, start React frontend (http://127.0.0.1:5173)
cd frontend
npm ci
npm run dev
```

*(Linux/macOS equivalent commands are listed in [docs/GETTING_STARTED.md](docs/GETTING_STARTED.md) and are labeled as unverified outside Windows.)*

---

## Environment Configuration

Copy `.env.example` to `.env` before running locally (`.env` is gitignored and never committed). Key variables include:

- `DATABASE_URL` — PostgreSQL connection string (`postgresql+psycopg://intellibid:change_me_local@127.0.0.1:5432/intellibid`)
- `LLM_PROVIDER=ollama`, `LLM_MODEL=qwen3:4b`, `LLM_BASE_URL=http://127.0.0.1:11434`, `LLM_CACHE_ENABLED=true`
- `API_HOST=127.0.0.1`, `API_PORT=8000`, `FRONTEND_ORIGIN=http://127.0.0.1:5173`
- `STORAGE_ROOT=storage`, `ALLOWED_EXTENSIONS=.pdf,.xlsx,.xls,.csv`

---

## Demo Workflow

Two synthetic datasets are included under `data/demo/`:
- **`data/demo/live_mini/`** — Fast 2-contractor, 12-item BOQ quick demo.
- **`data/demo/hospital_flagship/`** — Complete 5-contractor, 150-item hospital tender scenario.

Follow [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md) to upload tender documents, approve criteria, run evaluation, and inspect findings in the UI.

---

## Project Structure

```text
IntelliBid/
├── backend/                # FastAPI routers, SQLAlchemy ORM models, storage & orchestration
├── core/                   # Decoupled domain engine (parsing, extraction, financial, matching, evaluation, llm)
├── frontend/               # React 18 + TypeScript + Vite + Tailwind + Recharts web app
├── prompts/                # Versioned LLM prompt templates
├── eval/                   # Evaluation & real-world benchmark harnesses
├── tests/                  # Automated pytest unit, API & integration test suites
├── scripts/                # Seeding, validation & benchmark utility scripts
├── docs/                   # Architecture, API, BOQ, benchmark, demo & visual assets
├── data/demo/              # Synthetic demonstration datasets (live_mini, hospital_flagship, scale_25)
├── .github/                # Issue and pull request templates
├── .env.example            # Template environment configuration (no real secrets)
├── docker-compose.yml      # Local PostgreSQL 16 container setup
├── requirements.txt        # Pinned Python dependencies
├── AGENTS.md               # Binding architecture, data-governance & status precedence rules
└── README.md
```

---

## Testing

| Suite | Command | Verified Result |
| :--- | :--- | :--- |
| **Frontend Unit Tests (Vitest)** | `cd frontend && npm test` | **15 / 15 passed** across `4` test files |
| **Frontend Production Build** | `cd frontend && npm run build` | **Built cleanly** (`vite build`) |
| **Python Linter (Ruff)** | `.\.venv\Scripts\python.exe -m ruff check .` | **All checks passed** |
| **Backend Suite (Pytest)** | `.\.venv\Scripts\python.exe -m pytest` | Prior full suite: **197 passed** (`92.20s`); note: in environments with Windows Application Control blocking `_swigfaiss.pyd`, FAISS-importing tests cannot collect (`14` collection errors). |

> Passing automated tests verify software behavior and deterministic rules — they are **not** an AI accuracy percentage.

---

## Documentation

- [System Architecture Overview](docs/ARCHITECTURE.md) | [AI Architecture](docs/AI_ARCHITECTURE.md) | [BOQ Architecture](docs/BOQ_ARCHITECTURE.md)
- [Getting Started](docs/GETTING_STARTED.md) | [Demo Guide](docs/DEMO_GUIDE.md) | [Current Limitations](docs/LIMITATIONS.md)
- [API Reference](docs/API_REFERENCE.md) | [Tender Evaluation Rules](docs/TENDER_EVALUATION_RULES.md)
- [Real-World Validation](docs/REAL_WORLD_VALIDATION.md) | [Model Benchmark](docs/MODEL_BENCHMARK.md) | [Performance Report](docs/PERFORMANCE_REPORT.md)

---

## Current Limitations & Deployment Status

**Deployment Status: Local development application (not yet publicly hosted).**

IntelliBid runs locally using React, FastAPI, PostgreSQL, and Ollama. It does not currently include user authentication/RBAC, server-side binary PDF/XLSX export packages, or public cloud hosting. See [docs/LIMITATIONS.md](docs/LIMITATIONS.md) for full details.

---

## Future Scope & Roadmap

> All items below are **planned enhancements** and are **not currently implemented**.

1. **Advanced Local AI & GPU Acceleration `[Planned]`:** Scaling to dedicated server GPUs (higher VRAM) to benchmark larger local models (`qwen3:14b+`) and concurrent multi-contractor throughput (larger models do not automatically run faster and require empirical benchmarking).
2. **AI-Based Contractor Recommendation System `[Planned]`:** Scenario-aware prioritization supporting approved procurement weights (cost, technical quality, schedule, risk-sensitive, balanced):
   `Evaluation Results → Mandatory Eligibility Checks → Approved Project Priorities → Recommendation Engine → Evidence-Based Explanation → Human Decision`.
3. **Production Hardening `[Planned]`:** Public cloud deployment, authentication & RBAC, server-side signed PDF/Excel exports, broader multi-sector benchmarks, and multilingual tender support.

---

## Contributors

Developed by **Group P72** — B.Tech Computer Science and Engineering, **MIT World Peace University, Pune** (AY 2026–2027):

- **K V Satvik** — *Backend Development, Document Intelligence & Applied AI* (FastAPI, PostgreSQL, PDF/OCR & Excel BOQ extraction, financial/technical rules, Bid Capacity AST).
- **Nayan Garg** — *Artificial Intelligence, NLP & Semantic Retrieval* (Ollama + Qwen3 integration, requirement extraction, MiniLM embeddings, FAISS hybrid retrieval, evidence grounding, model benchmarking).
- **Shlok More** — *Frontend Development, Analytics & System Integration* (React UI/UX, procurement dashboards, visualizations, API integration, synthetic demo data, testing & documentation).

*The team transparently acknowledges the use of AI-assisted software engineering tools (Antigravity) during development alongside team-owned architecture, domain modeling, testing, and verification.*

---

## Contributing & License Status

- See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md) before submitting pull requests.
- **License Status:** No open-source license has been assigned yet pending final team and university confirmation. All rights remain with the authors until a license file is added.
