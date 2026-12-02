# Expected vs Actual Live Demo Evaluation Results

> **SYNTHETIC DATA — ACADEMIC DEMONSTRATION ONLY**  
> All actual results below were produced by running the real FastAPI + PostgreSQL + local Ollama (`qwen3:4b`) + `sentence-transformers` pipeline end-to-end without fabrication or post-hoc editing.

---

## 1. Execution Summary

| Dataset | Project ID | Analysis Run ID | Status | LLM Requests | Failed Requests | Total Duration |
|---|---|---|---|---:|---:|---:|
| **Live Mini** (`DEMO — Live Mini Construction Tender`) | `proj_f50922ffd5e3` | `run_ef28a19e82ec` | `completed` | 30 | 0 | 1,356.09 s (~22.6 min) |
| **Flagship Hospital** (`DEMO — Integrated Multispeciality Hospital`) | `proj_ac8871967e92` | `run_f68d98a47209` | `completed` | 51 | 0 | 2,050.52 s eval (~34.2 min) |

---

## 2. Flagship Hospital: Expected Ground Truth vs Actual System Output

### 2.1 Tender Ingestion & Deterministic Rules

| Metric / Capability | Expected (`expected/tender_expected.json`) | Actual (`ta_4cefdfb349e5`) | Match Status |
|---|---|---|---|
| SBD Document Pages | 28–32 pages | **29 pages** | Exact Match |
| Employer BOQ Line Items | 150 items | **150 items** | Exact Match |
| Estimated Budget Baseline | `1200000000.00` (INR 120.00 Cr) | **`1200000000.00`** | Exact Match |
| Tender Conflicts Detected | 2 (Estimate + Deadline) | **2 conflicts detected** | Exact Match |
| Equipment Requirements (Annexure-I) | 12 items | **12 items** | Exact Match |
| Personnel Requirements (Annexure-II) | 10 roles | **10 roles** | Exact Match |
| Assessed Bid Capacity Formula | `A * N * 2 - B` | **`A * N * 2 - B` (approved)** | Exact Match |
| Financial Stage Gate (`403` before unlock) | `HTTP 403 FINANCIAL_STAGE_LOCKED` | **Verified `403` prior to unlock** | Exact Match |

### 2.2 Financial Comparison & Arithmetic Grounding (`run_f68d98a47209`)

| Contractor | Expected Quoted / True BOQ | Actual `quoted_amount` | Actual `computed_boq_total` | Expected vs Actual Arithmetic Errors | Tax Regime & Actual Leveled Handling |
|---|---:|---:|---:|---|---|
| **Vertex InfraWorks (A)** | 118.40 Cr / 118.40 Cr | `1184000000.00` | `1184000000.00` | 0 / **0** | `included` -> `leveled_cost: 1184000000.00` (`-1.33%`) |
| **ApexBuild Engineering (B)** | 104.25 Cr stated / 104.80 Cr true | `1042500000.00` | `1048000000.00` | 3 / **3** (`1.2`, `5.8`, `8.4`) | `excluded` -> `has_unresolved_adjustments: true` (`-13.12%`) |
| **Meridian Construction (C)** | 127.60 Cr / 127.60 Cr | `1276000000.00` | `1276000000.00` | 0 / **0** | `included` -> `leveled_cost: 1276000000.00` (`+6.33%`) |
| **TerraSpan Projects (D)** | 114.20 Cr excl. GST | `1142000000.00` | `1142000000.00` | 0 / **0** | `excluded` -> `leveled_cost: null`, explicit warning refusing to assume GST rate |
| **Crestline Infrastructure (E)** | 121.50 Cr unclear tax | `1215000000.00` | `1215000000.00` | 0 / **0** | `unclear` -> `leveled_cost: null`, tax ambiguity warning |

### 2.3 AST Formula (`A * N * 2 - B`) Verification

| Contractor | Inputs (`A`, `N`, `B`) | Threshold | Actual Computed Value | Actual Status | Expected Status |
|---|---|---:|---:|---|---|
| **Vertex InfraWorks (A)** | `A=210 Cr, N=2.0, B=45 Cr` | `118.40 Cr` | `7950000000.000` (795 Cr) | **`Supported`** | `Supported` |
| **ApexBuild Engineering (B)** | `A=75 Cr, N=2.0, B=205 Cr` | `104.80 Cr` | `950000000.000` (95 Cr) | **`Not Supported`** | `Not Supported` |
| **Meridian Construction (C)** | `A=260 Cr, N=2.0, B=60 Cr` | `127.60 Cr` | `9800000000.000` (980 Cr) | **`Supported`** | `Supported` |
| **TerraSpan Projects (D)** | `A=115 Cr, N=2.0, B=80 Cr` | `114.20 Cr` | `3800000000.000` (380 Cr) | **`Supported`** | `Supported` |
| **Crestline Infrastructure (E)** | `A=180 Cr, N=2.0, B=missing` | `121.50 Cr` | `null` | **`Unknown` (`missing: ['B']`)** | `Unknown` |

---

## 3. Transparent Observations & Non-Trivial Differences

In accordance with IntelliBid's non-fabrication policy, the following real pipeline behaviors are reported transparently without altering ground-truth files:

1. **Conservative Tax-Leveling Behavior on Excluded Bids (`TerraSpan`, `ApexBuild`):**  
   While `financial_ground_truth.json` computes an illustrative `18%` GST-leveled total (`INR 134.76 Cr`) for TerraSpan, the production engine (`core/financial/calculations.py`) intentionally sets `grand_total = None` and raises `has_unresolved_adjustments = True` whenever `tax_inclusion == "excluded"` and no explicit numeric `tax_amount` is stated in the contractor's schedule—preventing unverified tax-rate assumptions.
2. **LLM Criterion Categorization (`criteria_count: 11`, `scope_count: 0`):**  
   `qwen3:4b` consolidated the top tender chunks into 11 structured criteria classified under `eligibility`, `technical`, `financial`, and `commercial` rather than tagging a separate `scope` criterion; BOQ-level exclusions (`12` zero-rated items in ApexBuild's MGPS/STP sections) are still preserved deterministically in the 150-row `boq_comparison` matrix.
3. **Equipment & Personnel Findings (`12` and `10` per contractor):**  
   All 12 equipment requirements and 10 personnel requirements were instantiated and evaluated across all 5 contractors (`60` equipment findings + `50` personnel findings total).
4. **CPU Inference Latency:**  
   Running `qwen3:4b` on CPU (`size_vram: 0`) took ~22.6 minutes for Live Mini (`30` requests) and ~34.2 minutes for Flagship (`51` requests). Subsequent identical re-runs hit `DiskLLMCache` (`storage/cache/llm/`) in seconds.
