# IntelliBid Pre-Demo Readiness Checklist

> **SYNTHETIC DATA — ACADEMIC DEMONSTRATION ONLY**  
> All demonstration projects (`DEMO — Integrated Multispeciality Hospital` and `DEMO — Live Mini Construction Tender`) use fictional authorities, synthetic financials, and generated PDF/XLSX packages.

---

## 1. Environment & Local Services Verification

- [ ] **PostgreSQL 16 running** (`docker ps` shows `intellibid-postgres-1` healthy on port `5432`).
- [ ] **Ollama running locally** (`http://127.0.0.1:11434/api/tags` responds with `qwen3:4b` installed).
- [ ] **Tesseract OCR & Poppler/PyMuPDF available** (verified via `GET /api/v2/health` -> `"ocr_available": true`).
- [ ] **Local ONNX Embedding Backend ready** (`all-MiniLM-L6-v2`, 384-dimensional normalized vectors, FAISS `IndexFlatIP`).
- [ ] **FastAPI Backend running** on `http://127.0.0.1:8000` (`uvicorn backend.main:app --host 127.0.0.1 --port 8000`).
- [ ] **React Frontend running** on `http://127.0.0.1:5173/` (`cd frontend && npm run dev`).

## 2. Dataset & Database Integrity Checks

- [ ] Run independent dataset validator:
  ```powershell
  .\.venv\Scripts\python.exe scripts\demo\validate_demo_dataset.py
  ```
  Confirm `"status": "PASSED"`, `flagship_sbd_pages >= 28`, `flagship_boq_items == 150`, `flagship_budget_inr == "1200000000.00"`, `mini_boq_items == 12`, `scale_25_rows == 25`.
- [ ] Confirm both seeded projects appear in Workspace Switcher:
  - `DEMO — Integrated Multispeciality Hospital` (5 contractors, 150 BOQ items, INR 120.00 Cr)
  - `DEMO — Live Mini Construction Tender` (2 contractors, 12 BOQ items, INR 10.00 Cr)
- [ ] Confirm protected real-world & gold benchmark assets were NOT altered:
  - `data/gold/`
  - `data/splits.json`
  - `data/real_world/JSBCCL_65_2026_27/`

## 3. UI & Live Feature Walkthrough Check

- [ ] **Executive Overview:** Budget KPI, risk summary cards, latest analysis status, advisory-only notice visible.
- [ ] **Documents & BOQ:** 150 Employer BOQ items across 10 sections (`BOQ` table & pagination), `403 FINANCIAL_STAGE_LOCKED` verified prior to human technical unlock.
- [ ] **Tender Intelligence:** Resolved deadline & estimate conflicts, approved criteria, `Available Bid Capacity = A * N * 2 - B`, `deemed_included_blank_rate` pricing rule, 12 Equipment & 10 Personnel requirements.
- [ ] **Financial Analysis:** Quoted vs Leveled BarChart + Budget Deviation % Chart + Contractor B's 3 arithmetic discrepancies (`1.2`, `5.8`, `8.4`) & Contractor D's GST-exclusive leveling (+18%).
- [ ] **Technical Compliance & Scope:** Contractor Compliance Outcomes Stacked BarChart, `Excluded > Partial > Unclear > Included` precedence, M25 vs M30 / Fe500 vs Fe500D / 60-min vs 120-min / H13 vs H14 deviations.
- [ ] **Eligibility, AST Formulas, Equipment & Personnel:** Resource & Documentation Readiness chart, Option A vs Option B conditional evaluation, AST Bid Capacity (`Unknown` for E when `B` is missing), missing documents (`ISO` for B, `Safety Plan` for D, `Completion Cert` for E).
- [ ] **Risk Register & Evidence Drawer:** Contractor Risk Priority Distribution stacked chart + clickable page/cell provenance citations.
- [ ] **Printable Report:** Export/Print summary view clearly marks all findings as decision-support only (`No automatic contract award`).

## 4. Backup / Safe Reset Command (If Needed Between Sessions)

```powershell
# Removes ONLY "DEMO — ..." projects and their storage folders; real projects are untouched
.\.venv\Scripts\python.exe scripts\demo\reset_demo_project.py
```
