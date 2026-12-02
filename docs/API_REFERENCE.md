# IntelliBid 2.0 Backend API Reference (Phase 1 + Phase 2.1B)

This reference lists the FastAPI endpoints currently exposed under `/api/v2` (`backend/main.py` and `backend/routers/`). Phase 3 frontend UI routes are not implemented yet.

> **Local Single-User MVP Notice:** The backend binds locally (`127.0.0.1:8000`) and has no external authentication layer. Do not expose it on public networks without adding authentication.

---

## Error Envelope Standard

All structured application, HTTP, and validation errors return JSON matching `ErrorResponse`:

```json
{
  "error": {
    "code": "FINANCIAL_STAGE_LOCKED",
    "message": "Financial stage is locked for this project until technical qualification is completed."
  }
}
```

---

## 1. Health & Observability

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/v2/health` | Verifies PostgreSQL connectivity, OCR status, Ollama availability (`ollama_available`), configured `llm_model`, `embedding_backend`, and `allowed_extensions` (`HealthResponse`, no secrets/paths leaked). |

---

## 2. Projects & Financial Stage Controls

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/v2/projects` | Create a new tender evaluation project (`ProjectCreate`). |
| `GET` | `/api/v2/projects` | List existing projects ordered by update time. |
| `GET` | `/api/v2/projects/{project_id}` | Retrieve project summary (`ProjectResponse`). |
| `PATCH` | `/api/v2/projects/{project_id}` | Update project name, category, procurement type, description, or currency (`ProjectUpdate`). |
| `GET` | `/api/v2/projects/{project_id}/stages` | Inspect current technical/financial stage gating status (`V2StageLock` state). |
| `POST` | `/api/v2/projects/{project_id}/stages/unlock-financial` | Unlock financial stage access after technical evaluation review. |

---

## 3. Contractors

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/v2/projects/{project_id}/contractors` | Register a bidder/contractor (enforces `MAX_CONTRACTORS_PER_PROJECT=25`). |
| `GET` | `/api/v2/projects/{project_id}/contractors` | List all contractors registered under a project. |

---

## 4. Document Ingestion, Workbooks & Paginated BOQs

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/v2/projects/{project_id}/documents` | Upload PDF, XLSX, XLS, or CSV (`multipart/form-data`); validates file signature & size limits and runs parsing. |
| `GET` | `/api/v2/projects/{project_id}/documents` | List project/contractor documents with metadata (`detected_format`, `document_role`, `stage_restricted`). |
| `GET` | `/api/v2/documents/{document_id}` | Retrieve metadata for one document. |
| `GET` | `/api/v2/documents/{document_id}/content` | Download original uploaded file bytes (returns `403 FINANCIAL_STAGE_LOCKED` if stage-restricted and locked). |
| `GET` | `/api/v2/documents/{document_id}/parsed` | Return parsed segments, coverage telemetry, and warnings (respects financial stage lock). |
| `GET` | `/api/v2/documents/{document_id}/workbook` | Return `WorkbookSummary` (sheet names, detected role, hidden row/col counts, header mappings, formula notes; respects financial stage lock). |
| `GET` | `/api/v2/documents/{document_id}/boq` | Return paginated extracted BOQ items (`offset`, `limit`, `row_class`, `search`, `section`, `missing_rate`, `spec` query filters plus `sections` list; respects financial stage lock). |
| `POST` | `/api/v2/documents/{document_id}/process` | Re-parse or reprocess a stored document cleanly (respects financial stage lock). |
| `POST` | `/api/v2/projects/{project_id}/import-real-world-sample` | Import the local allowlisted `data/real_world/JSBCCL_65_2026_27/` hospital corpus (`65SBD.pdf` + `BOQ_164128.xls`) when present cleanly without modifying source files. |

---

## 5. Tender Analysis & Human Criteria Review

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/v2/projects/{project_id}/tender-analysis` | Run tender extraction + deterministic rule/conflict/schedule enrichment. |
| `GET` | `/api/v2/projects/{project_id}/tender-analysis` | List tender analyses for the project. |
| `GET` | `/api/v2/tender-analyses/{analysis_id}` | Fetch detailed `TenderSummary` including conflicts, formulas, equipment/personnel schedules, pricing rules, and stages. |
| `PATCH` | `/api/v2/tender-analyses/{analysis_id}/criteria/{criterion_id}` | Human edit/enable/disable of an extracted criterion prior to contractor evaluation. |
| `POST` | `/api/v2/tender-analyses/{analysis_id}/criteria` | Add a custom human-defined evaluation criterion. |
| `POST` | `/api/v2/tender-analyses/{analysis_id}/approve` | Approve criteria and lock the baseline tender specification for bid comparison. |
| `PATCH` | `/api/v2/tender-analyses/{analysis_id}/conflicts/{conflict_id}` | Persist human conflict review status (`open`/`acknowledged`/`resolved`), optional candidate `selected_value`, notes, and audit event. |

---

## 6. Multi-Contractor Evaluation, Risks & Human Overrides

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/v2/projects/{project_id}/evaluate` | Run isolated per-contractor evaluation pipeline (up to 25 contractors) using hybrid FAISS/BM25 retrieval, deterministic calculations, and bounded local Ollama inference. |
| `GET` | `/api/v2/analyses/{analysis_id}` | Retrieve completed or in-progress multi-contractor analysis run summary including `stage_state`. |
| `GET` | `/api/v2/analyses/{analysis_id}/progress` | Poll live contractor-by-contractor progress and per-contractor status (`pending`, `processing`, `completed`, `failed`). |
| `GET` | `/api/v2/analyses/{analysis_id}/comparison` | Structured comparison matrix across evaluated contractors for frontend rendering. |
| `GET` | `/api/v2/analyses/{analysis_id}/contractors/{contractor_id}` | Full contractor findings, criterion breakdown, BOQ line alignment, and evidence references. |
| `GET` | `/api/v2/analyses/{analysis_id}/risks` | Aggregated tender conflicts, compliance deviations, missing evidence, and BOQ arithmetic/specification risks. |
| `POST` | `/api/v2/analyses/{analysis_id}/retry/{contractor_id}` | Retry a single failed/interrupted contractor without re-running completed contractors. |
| `POST` | `/api/v2/findings/{finding_id}/review` | Record human reviewer override / acceptance / note on any criterion, equipment, or personnel finding. |
| `POST` | `/api/v2/analyses/{analysis_id}/contractors/{contractor_id}/formulas/{formula_id}/evaluate` | Validate and evaluate tender algebraic formula inputs safely via backend Decimal AST (`evaluate_formula_spec`) and persist result + review event. |
| `GET` | `/api/v2/projects/{project_id}/history` | Historical timeline of document processing, criteria approvals, evaluation runs (including active runs), and human overrides. |
