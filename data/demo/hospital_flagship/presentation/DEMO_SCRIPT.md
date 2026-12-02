# IntelliBid Live Product Demonstration Script

> **SYNTHETIC DATA — ACADEMIC DEMONSTRATION ONLY**  
> **Primary Flagship Project:** `DEMO — Integrated Multispeciality Hospital` (`proj_ac8871967e92`, Analysis Run `run_f68d98a47209`)  
> **Live Quick Demo Project:** `DEMO — Live Mini Construction Tender` (`proj_f50922ffd5e3`, Analysis Run `run_ef28a19e82ec`)  
> **UI URL:** `http://127.0.0.1:5173/` | **API Base:** `http://127.0.0.1:8000/api/v2`

---

## 1. Opening Framing (1 Minute)

- **Problem Statement:** Public and institutional construction tenders bundle 25+ page SBDs, 150-line item-rate BOQs, technical specifications, and multi-folder contractor bids. Evaluators struggle with hidden exclusions, GST-exclusive low-price traps, arithmetic discrepancies, and unverified eligibility claims.
- **IntelliBid Value Proposition:** Deterministic `Decimal` financial normalization + safe AST formula evaluation + Kleene three-valued conditional eligibility + local Ollama (`qwen3:4b`) + `all-MiniLM-L6-v2` / FAISS hybrid evidence retrieval—running **100% locally** with **zero automatic award**.

---

## 2. Step-by-Step Live UI Walkthrough (8–10 Minutes)

### Step 1: Workspace Overview (`/projects` -> `/projects/proj_ac8871967e92`)
- **Action:** From the Projects workspace (`/projects`), select **`DEMO — Integrated Multispeciality Hospital`** (`proj_ac8871967e92`).
- **Point Out:**
  - Estimated budget KPI: **INR 120.00 Crores (`1,200,000,000.00`)** across **5 contractors** and **150 BOQ items**.
  - Risk summary cards: **4 High**, **4 Medium**, **0 Low** across the 5 bidders.
  - Persistent **Decision-Support Advisory Notice** confirming human committee sign-off is required.

### Step 2: Documents & Two-Stage Security Gate (`/documents`)
- **Action:** Open **Documents**, inspect the **9 Tender files** (`01_notice_inviting_tender.pdf` through `09_corrigendum_01.pdf`) including the **29-page SBD** (`02_standard_bidding_document.pdf`) and **150-item Employer BOQ** (`04_employer_boq.xlsx`).
- **Point Out:**
  - Note that `V2StageLock` is a **project-wide** financial gate: before unlocking technical responsiveness, stage-restricted financial documents (`ApexBuild`'s `02_priced_boq.xlsx`) returned **`HTTP 403 FINANCIAL_STAGE_LOCKED`**.
  - Click **BOQ Explorer** to inspect all **150 distinct hospital civil + MEP items** across 10 engineering sections.

### Step 3: Tender Intelligence & Conflict Resolution (`/tender-intelligence`)
- **Action:** Inspect `ta_4cefdfb349e5`.
- **Point Out:**
  - **2 Tender Conflicts Detected** between NIT/SBD and `09_corrigendum_01.pdf` (monetary estimate `Rs. 120,00,00,000/-` vs `Rs. 122,50,00,000/-` and deadline extension `15-07-2026` vs `29-07-2026`), explicitly resolved by human committee decision without silently overwriting source records.
  - **Approved Evaluation Rules:** `Available Bid Capacity = (A * N * 2 - B)` (`N = 2.0`), `deemed_included_blank_rate`, `words_govern`, `unit_rate_governs`.
  - **Extracted Resource Schedules:** **12 Equipment Requirements (Annexure-I)** and **10 Personnel Roles (Annexure-II)** with `OR` qualification alternatives.

### Step 4: Financial Analysis & Charts (`/financial-analysis`)
- **Action:** Open **Financial Analysis**.
- **Point Out:**
  - **Quoted vs Leveled BarChart** + **Budget Deviation Percentage Chart**.
  - **Low-Price Trap (`ApexBuild Engineering`, INR 104.25 Cr quoted / 104.80 Cr computed):** Flags **`3` line-item arithmetic discrepancies** (`1.2`, `5.8`, `8.4`) totaling `-INR 55.00 Lakhs` AND `tax_inclusion = excluded` (`has_unresolved_adjustments = true`).
  - **Hidden GST Trap (`TerraSpan Projects`, INR 114.20 Cr):** Flags `tax_inclusion = excluded` with explicit warning refusing to silently guess a grand total without verified tax amount.
  - **True Responsive Benchmark (`Vertex InfraWorks`, INR 118.40 Cr):** `-1.33%` vs budget, `0` arithmetic errors, `included` GST, `0` missing BOQ items.
  - **Premium Compliant Option (`Meridian Construction`, INR 127.60 Cr):** `+6.33%` vs budget, `0` arithmetic errors, requests 15% advance vs 10% tender cap.

### Step 5: BOQ Comparison Matrix (`/boq-comparison`)
- **Action:** Open **BOQ Comparison** (`150` rows aligned across all 5 bidders).
- **Point Out:**
  - Filter to **Section 7 (MGPS)** and **Section 10 (120 KLD STP)** to show ApexBuild's **12 explicit `0.00` excluded items**.
  - Filter to **Crestline Infrastructure** (`1.18`, `4.11`, `6.12` blank cells vs `2.16`, `9.8` explicit `0.00` cells) to show how IntelliBid separates blank cells (`deemed_included` review) from explicit zero cells.

### Step 6: Technical Compliance & Evidence Drawer (`/technical-compliance`)
- **Action:** View **Contractor Compliance Outcomes** stacked bar chart and click any finding row to open the **Evidence Drawer**.
- **Point Out:**
  - Exact source provenance (`filename`, `page_no`, `source_text`) verified against parsed documents.
  - Human review log on ApexBuild finding `find_bd5bd69cb3` (`Committee verified non-compliance against SBD requirements`).

### Step 7: Eligibility, AST Formulas, Equipment & Personnel (`/eligibility`)
- **Action:** View **Resource & Documentation Readiness** chart and **Assessed Available Bid Capacity (`A * N * 2 - B`)** results:
  - **Vertex InfraWorks:** `INR 795.00 Cr` -> **`Supported`**
  - **ApexBuild Engineering:** `INR 95.00 Cr < INR 104.80 Cr` -> **`Not Supported`**
  - **Meridian Construction:** `INR 980.00 Cr` -> **`Supported`**
  - **TerraSpan Projects:** `INR 380.00 Cr` -> **`Supported`**
  - **Crestline Infrastructure:** `None` (missing `B`) -> **`Unknown`** (never guessed as zero!)

### Step 8: Risk Register, Printable Report & System Status (`/risks`, `/report`, `/system-status`)
- **Action:** Inspect the **Contractor Risk Priority Distribution** stacked chart (`4 High`, `4 Medium`), open **Printable Report** (highlighting decision-support notice), and show **System Status** (`qwen3:4b` via Ollama, PostgreSQL connected, Tesseract OCR active, local embeddings).

---

## 3. Optional Live Mini Execution (If Audience Requests Live AI Run)

Switch Workspace to **`DEMO — Live Mini Construction Tender`** (`proj_f50922ffd5e3`) — 6-page tender, 12 BOQ items (`INR 10.00 Cr`), 2 contractors (`PrimeBuild` vs `ValueCraft`), showing the complete workflow on a rapid dataset (`~22 min` full cold CPU run, or instant cached replay via `DiskLLMCache`).
