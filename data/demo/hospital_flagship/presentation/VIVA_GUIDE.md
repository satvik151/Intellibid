# IntelliBid Faculty & Technical Viva Guide

> **SYNTHETIC DATA — ACADEMIC DEMONSTRATION ONLY**  
> This guide covers the system architecture, engineering tradeoffs, algorithmic guarantees, and anticipated faculty/panel Q&A for IntelliBid.

---

## 1. Core Architectural Pillars

1. **Zero-Hallucination Deterministic Grounding (`core/financial/`, `core/evaluation/`):**
   - All monetary calculations use Python `Decimal` (`ROUND_HALF_UP`) rather than IEEE-754 floating point (`float`), eliminating rounding drift across 150-item BOQs totaling INR 120.00 Crores.
   - Indian numbering normalization (`Crore`, `Lakh`, `Rs.`, `INR`) parses numeric spans and enforces evidence grounding against extracted source segments before persisting values.
   - Safe AST formula evaluation (`core/evaluation/formulas.py`) parses arithmetic formulas such as `Available Bid Capacity = A * N * 2 - B` without Python `eval()`, returning `Unknown` cleanly whenever any required variable (e.g., Contractor E's `B`) is missing.

2. **Strict Three-Valued & Precedence Logic (`core/evaluation/`):**
   - Conditional eligibility trees (`AND` / `OR` / `alternative`) follow strict **Kleene three-valued logic** (`Supported`, `Not Supported`, `Unknown`) so missing evidence never collapses silently to false `Not Supported` or false `Supported`.
   - Scope coverage resolves strictly by **`Excluded > Partial > Unclear > Included`**, and never assigns `Not Found` when relevant text exists in the bid.

3. **Local-First Hybrid AI Stack (Zero Paid Cloud APIs):**
   - **LLM Inference:** Local Ollama (`qwen3:4b`) running with temperature `0.0`, structured JSON Schema enforcement, and SHA-256 disk caching (`storage/cache/llm/`) keyed by model digest + prompt version + schema version + content hash.
   - **Semantic Retrieval:** Local ONNX Runtime `all-MiniLM-L6-v2` (384-dimensional L2-normalized vectors) indexed in `FAISS IndexFlatIP`, combined with lexical/BM25-style keyword matching for hybrid candidate retrieval.

4. **Real-World Government Procurement Readiness:**
   - Supports PDF (PyMuPDF + Tesseract OCR fallback), legacy binary `.xls` (`xlrd 2.0.1` without macros), `.xlsx` (`openpyxl`), and `.csv`.
   - Two-stage evaluation lock (`V2StageLock`): financial BOQ content returns `403 FINANCIAL_STAGE_LOCKED` until an evaluator explicitly confirms technical responsiveness and unlocks the financial stage.
   - Human-in-the-loop governance: conflict resolution, criteria/formula approval, and finding review overrides are logged in PostgreSQL (`v2_review_events`) with no automatic contract award.

---

## 2. Anticipated Faculty / Examiner Questions & Grounded Answers

### Q1: Why not pass all 150 BOQ items to the LLM for comparison?
**Answer:** LLMs are probabilistic token predictors—passing 150 numeric rows per contractor (`750+` items) into LLM context causes arithmetic hallucinations, context overflow, and 10x slower inference. IntelliBid separates concerns: `core/extraction/boq_extractor.py` extracts all 150 spreadsheet rows deterministically with exact cell coordinates, `core/financial/calculations.py` verifies `qty * rate == amount` in `Decimal`, and `core/matching/boq_matcher.py` matches items via specification-aware hybrid retrieval. Only narrative clauses (bid letters, commercial terms, technical proposals) go to `qwen3:4b`.

### Q2: How do you prevent the LLM from hallucinating page citations or numbers?
**Answer:** Every LLM-extracted monetary value passes through `ground_monetary_field()` (`core/financial/normalization.py`), and every source citation passes through `validate_source_references()` (`core/extraction/evidence.py`), which verifies that cited `document_id`, `page_no`, and `row_start` exist in the parsed documents. Ungrounded references are stripped and flagged for human review.

### Q3: Why did Contractor B quote the lowest price (INR 104.80 Cr) yet fail evaluation?
**Answer:** Contractor B is a classic **low-price trap**:
1. It explicitly excluded two major hospital MEP subsystems (Section 7 MGPS and Section 10 120 KLD STP = 12 zero-rated BOQ items).
2. It has 3 line-item arithmetic mismatches (`1.2`, `5.8`, `8.4`) totaling `-INR 55 Lakhs`.
3. It substituted non-compliant specifications (`M25` instead of `M30`, `Fe500` instead of `Fe500D`, `60-min` fire doors instead of `120-min`, `HEPA H13` instead of `H14`).
4. It fails `Available Bid Capacity` (`95 Cr < 104.80 Cr`), peak turnover, and similar-work thresholds, and omits ISO certificates.

### Q4: How does tax leveling affect Contractor D (TerraSpan Projects)?
**Answer:** Contractor D's base BOQ sums to INR 114.20 Cr (4.8% below the INR 120 Cr estimate), making it look cheaper than Contractor A (INR 118.40 Cr). However, Contractor D's commercial terms state rates are **exclusive of 18% GST**, whereas the tender baseline is GST-inclusive. Applying 18% GST levels Contractor D to **INR 134.76 Cr (+12.30% above budget)**, flipping the ranking cleanly to Contractor A as the true responsive L1.

### Q5: How does IntelliBid handle missing vs explicit zero BOQ rates (Contractor E)?
**Answer:** `boq_extractor.py` distinguishes `is_blank_rate=True` (empty cell, e.g., items `1.18`, `4.11`, `6.12`) from `is_zero_rate=True` (explicit `0.00`, e.g., items `2.16`, `9.8`), preserving both for the tender's approved `deemed_included_blank_rate` pricing rule instead of silently treating missing cells as zero.

### Q6: Does IntelliBid automatically award the contract to the L1 bidder?
**Answer:** **No.** IntelliBid is strictly a procurement **decision-support** platform. Human evaluators must resolve tender conflicts, approve extracted criteria/formulas/pricing rules, unlock the financial stage, and review flagged findings before making any award recommendation.

### Q7: How does the stage-gate lock work?
**Answer:** `V2StageLock` persists a project-level `financial_stage_unlocked` flag in PostgreSQL. Stage-restricted financial documents return `HTTP 403 (FINANCIAL_STAGE_LOCKED)` on `/content` and `/boq` until an authorized reviewer calls `POST /api/v2/projects/{pid}/stages/unlock-financial` with `technical_responsiveness_confirmed=true`.
