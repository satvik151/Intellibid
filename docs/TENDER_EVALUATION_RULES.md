# Tender Evaluation Rules, Safe Formula AST & Stage Gating (Phase 2.1B)

This document describes the deterministic procurement rule engine introduced in Phase 2.1B to ensure IntelliBid follows actual tender clauses rather than simplifying or guessing requirements.

---

## 1. Plain-Language Overview (Viva Summary)

Large government tenders contain cross-references, multi-branch eligibility conditions, conflicting dates or budgets across chapters, algebraic bid-capacity equations, equipment/personnel schedules, pricing clauses (words vs. figures, blank-rate deemed-included), and strict two-stage bid opening rules where financial bids cannot be revealed before technical qualification.

Rather than asking a small local LLM to solve math or resolve conflicting clauses, Phase 2.1B handles all rule logic **deterministically in Python** with strict `Decimal` precision and explicit three-valued outcomes (`Pass`, `Fail`, `Unknown`). LLM output is used for narrative extraction and then verified against evidence and deterministic rules (`DETERMINISTIC_RULE_AGREEMENT` / conflict flagging).

---

## 2. Tender Rules, Conflicts & Cross-Clause Detection (`core/extraction/tender_rules.py`)

Running `enrich_tender_summary_with_rules(summary, parsed_docs)` executes generic extraction across parsed tender PDF/workbook segments:

- **TOC & Blank Form Noise Filtering:** Strips dotted Table-of-Contents leader lines and blank signature/template placeholders so page numbers or empty blanks never turn into bogus criteria or monetary values.
- **Conflicting Clause Detection (`TenderConflict`):**
  - Detects diverging **estimated project cost / budget** figures across NIT vs. SBD/ITB chapters (e.g., page 4/5 `851.74 Cr` vs page 29 `1277.61 Cr` or `170.35 Cr` earnest/project subsets). Preserves both competing values with exact `SourceReference` citations and marks human review required (`conflicts_detected=2` on `JSBCCL/65/2026-27`).
  - Detects diverging **submission or bid opening deadlines** across sections.
- **Cross-Clause Dependency Flags:** Flags references to appendices/annexures/drawings when the referenced schedule is absent from the tender corpus (`incomplete_cross_refs`).
- **Equipment (`Annexure-I`) & Personnel (`Annexure-II`) Schedules:** Extracts minimum required equipment counts/capacities (`EquipmentRequirement`) and key site engineers/experience rules (`PersonnelRequirement`) deterministically (`25` equipment and `62` personnel rows extracted on `65SBD.pdf`).
- **Pricing & Alignment Rules (`BOQPricingRule`):** Detects `deemed_included_blank_rate`, `unit_rate_governs`, `words_govern`, and `zero_rate_check` clauses directly from tender instructions to bidders.
- **Evaluation Stages (`EvaluationStageRule`):** Identifies two-envelope / technical-before-financial procurement workflows and tags financial stages with `gates_financial_access=True`.

---

## 3. Technical Specification & Inequality Evaluator (`core/evaluation/spec_evaluator.py`)

Enforces exact operator semantics without hallucinating passing grades:

- **Grade Parsing:** Recognizes concrete grades (`M15`..`M100`), reinforcing steel (`Fe415`, `Fe500`, `Fe500D`, `Fe550`, `Fe600`), dimensional tolerances (`mm`, `cm`, `m`, `inch`), pressures/strengths (`MPa`, `kN`, `bar`), and capacities (`cum/hr`, `kW`, `kVA`).
- **Comparative Operator Rigor:**
  - `minimum` / `>=`: offered value must meet or exceed required threshold (`M35` satisfies `minimum M30`).
  - `maximum` / `<=`: offered value must not exceed limit.
  - `equal` / `==`: higher grade **never** auto-passes an exact specification (`M35` fails `equal M30` unless explicitly approved).
  - Unit compatibility guard: incompatible physical families (`cum/hr` vs `kW`) return an explicit mismatch/clarification error rather than comparing raw magnitudes.
- **Contractor Claim Sanitization:** Strips comparative phrasing such as `"instead of M30"` or `"in place of 12 mm"` before extracting what the contractor actually offered (`"Proposed M25 instead of M30"` extracts `M25`, resulting in `Deviation`).

---

## 4. Safe Algebraic Formula AST Evaluator (`core/evaluation/formulas.py`)

Evaluates tender equations such as Available Bid Capacity (`A * N * 2 - B`):

- **Security:** Parsed strictly through Python `ast.parse` with a narrow AST node whitelist (`Expression`, `BinOp`, `UnaryOp`, `Name`, `Constant`) over `+`, `-`, `*`, `/`. **Zero `eval()` / `exec()` / function calls / attribute lookups** (`__import__`, `os`, `len`, etc. are rejected immediately).
- **Precision:** Every constant and variable input is coerced to `decimal.Decimal`.
- **Missing or Divide-by-Zero Inputs:** Never coerces missing variables to zero; returns `ThreeWayStatus = "Unknown"` with `missing_variables` and explanation notes.

---

## 5. Three-Valued Conditional Eligibility Tree (`core/evaluation/conditions.py`)

Evaluates nested qualification trees (`ConditionNode`) using Kleene three-valued logic (`Pass`, `Fail`, `Unknown`):

- Supported node operators: `AND`, `OR`, `minimum`, `maximum`, `equal`, `range`, `document_presence`, `minimum_project_count`, `alternative`.
- Short-circuits cleanly (`Pass OR Unknown -> Pass`; `Fail AND Unknown -> Fail`) and aggregates missing evidence without defaulting `Unknown` to pass or fail.

---

## 6. Frozen Status Precedence & Human-in-the-Loop Rules

IntelliBid preserves the binding `AGENTS.md` scope precedence verbatim:

```text
Excluded > Partial > Unclear > Included
```

Relevant bid statements are never labeled `Not Found`. Criterion findings track confidence governance flags (`UNCALIBRATED_CONFIDENCE`, `EVIDENCE_GROUNDED`, `DETERMINISTIC_RULE_AGREEMENT`), and IntelliBid never issues automatic contract awards.

---

## 7. Financial Bid Stage Gating (`backend/routers/documents.py`, `backend/routers/analysis.py`)

When a project enforces two-stage technical-before-financial evaluation (`V2StageLock` in PostgreSQL):

- Contractor pricing documents or BOQ financial details flagged `stage_restricted=True` return HTTP `403 Forbidden` with error code `FINANCIAL_STAGE_LOCKED` on `/content`, `/parsed`, `/workbook`, `/boq`, and `/process`.
- Authorized procurement reviewers explicitly unlock financial access after technical qualification via `POST /api/v2/projects/{project_id}/stages/unlock-financial`, updating persistent lock state (`V2StageLock`).
