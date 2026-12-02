# Real-World Government Procurement Validation (Phase 2.1B)

This report documents the baseline audit, Phase 2.1B remediation, and observed execution metrics of IntelliBid 2.0 on the unmodified government tender documents under `data/real_world/JSBCCL_65_2026_27/`.

---

## 1. Source Corpus & Integrity Verification

The original source documents were never modified, re-saved, or converted in place:

| File | Size (bytes) | SHA-256 Digest | Role in Test |
| --- | ---: | --- | --- |
| `data/real_world/JSBCCL_65_2026_27/65SBD.pdf` | 11,442,227 | `250ab0a02c652b96bef60590355f5f9ac1f76182a5fffd1f50a01e58f7746196` | Employer SBD tender document (JSBCCL/65/2026-27) |
| `data/real_world/JSBCCL_65_2026_27/BOQ_164128.xls` | 1,651,712 | `6fa0e271713fbdcd9d60e994e1c1121d63dd0b6c0a2b9c251675bceffaebae47` | Legacy binary BIFF8 Item-Rate BOQ template |

Project under tender: *Proposed renovation, augmentation and redevelopment of SNMMCH College and Teaching Hospital, Dhanbad* (Authority: Jharkhand State Building Construction Corporation Ltd.).

---

## 2. Before vs. After Remediation Comparison

### `65SBD.pdf` (108 Pages)

| Metric | Pre-2.1B Baseline (No OCR) | Pre-2.1B Baseline (OCR Enabled) | Post-2.1B Final (`eval/real_world_benchmark.py`) |
| --- | ---: | ---: | ---: |
| Extracted pages | 108 / 108 | 108 / 108 | 108 / 108 |
| OCR-applied pages | 0 | 17 | 17 |
| Pages flagged `needs_ocr` after parse | 19 (`71, 87, 92..108`) | 2 (`71, 87`) | **0 (`[]`)** |
| False OCR divider flags (`71`, `87`) | Yes | Yes | **Fixed** (zero-image divider pages preserved) |
| Total segments | 1,675 | 1,692 | 1,692 (`352` table rows) |
| Elapsed parse duration | 5.956s | 23.82s | 24.175s |

### `BOQ_164128.xls` (Legacy OLE2 BIFF8 Workbook)

| Metric | Pre-2.1B Baseline | Post-2.1B Final (`eval/real_world_benchmark.py`) |
| --- | --- | --- |
| Format detection | Rejected (`Unsupported document extension '.xls'.`) | `xls_biff80` (OLE2 CFBF `Workbook` stream) |
| Workbook role | N/A | `employer_template` (`bidder_name_present=False`, 0 bidder rates) |
| Sheets inspected | 0 | 2 (`BoQ1`, `Macros`) |
| Hidden columns | N/A | 47 (`BoQ1` visible columns `A, B, D, E, M, BA, BC`) |
| Total parsed rows | 0 | 2,182 (`2,168` in `BoQ1`, `14` in `Macros`) |
| Work items extracted | 0 | **1,309** |
| Section headings preserved | 0 | **843** |
| Ambiguous rows | N/A | **0** |
| BOQ LLM requests | N/A | **0** |
| Parse duration | 0.000s (fail) | **0.203s** |

---

## 3. Observed End-to-End Benchmark Results

Recorded from `eval/real_world_benchmark.py` output in `storage/benchmarks/real_world_benchmark.json`:

1. **Deterministic Indian Monetary Grounding (High-Digit Crore Prefixes):**
   - Page 4 (`891 Cr` text): `8919996721`
   - Page 5 (`851,74,29,356.00`): `8517429356.00`
   - Page 29 (`1277,61,44,034.00`): `12776144034.00`
   - Page 30 (`170,34,85,871.00`): `1703485871.00`

2. **Tender Rule & Cross-Clause Extraction (`65SBD.pdf` + `BOQ_164128.xls`):**
   - Conflicts detected: `2` (`estimated_budget`, `submission_or_opening_dates`)
   - Bid capacity formula extracted: `A * N * 2 - B`
   - Equipment requirements (`Annexure-I`): `25`
   - Personnel requirements (`Annexure-II`): `62`
   - Pricing rules extracted: `deemed_included_blank_rate`, `unit_rate_governs`
   - Evaluation stages extracted: `Technical Evaluation & Responsiveness`, `Financial Bid Evaluation`
   - LLM criteria extracted from bounded SBD excerpts: `9`

3. **BOQ Technical Specification Summary (Zero LLM Calls):**
   - `work_item_count`: `1,309`
   - `unique_preamble_count`: `1,230`
   - `items_with_specs_count`: `1,309`
   - `llm_requests_used`: `0`

4. **Hybrid Semantic Indexing & Retrieval (FAISS + MiniLM):**
   - Model: `sentence-transformers/all-MiniLM-L6-v2` (`embedding_dim=384`)
   - Indexed vectors: `1,732` (`2,660,397` bytes on disk)
   - Build time: `10.582s`; warm disk reload time: `0.0231s` (`reload_verified=true`)

5. **Local Ollama (`qwen3:4b`) Inference & Caching Telemetry:**
   - Cold bounded extraction requests: `4` (`0` failed requests; `5,070` prompt tokens, `3,131` completion tokens; `288.46s`)
   - Warm cache reuse pass: `0` new LLM requests (`3` disk cache hits; `0.2954s`)
   - Controlled M25-offered vs M30-required deviation check under live `qwen3:4b`: final status `Deviation` with flags `UNCALIBRATED_CONFIDENCE`, `EVIDENCE_GROUNDED`, `DETERMINISTIC_RULE_AGREEMENT`
   - Total end-to-end benchmark runtime: `373.84s`

---

## 4. Known Scope Boundaries & Honest Limitations

- **Blank Employer BOQ vs. Competing Bids:** `BOQ_164128.xls` is an unpriced employer template (`INR Zero Only`, no bidder name, no filled unit rates). It validates real-world ingestion, hierarchy classification, conflict detection, and zero-rate/blank differentiation, **not** blind real-world accuracy across third-party submitted contractor bids.
- **No Unapproved Test Dataset / Gold Labels:** There are no independent human-labeled contractor ground-truth pairs for `JSBCCL/65/2026-27`. Contractor deviation flags (`SPECIFICATION_MISMATCH`, `QUANTITY_MISMATCH`, `ARITHMETIC_DISCREPANCY`, `DEEMED_INCLUDED`, and live `M25` vs `M30` grade comparison) are verified using clearly labelled synthetic/controlled test fixtures (`tests/test_phase21b_real_world_e2e.py`, `tests/test_phase21b_spec_eval.py`, `tests/test_phase21b_tender_rules_stages.py`).
- **Chunk Size Sensitivity on 4B Local Models:** Dense tender chunks above ~10k characters caused `qwen3:4b` inference timeouts (>300s). Bounding LLM chunks via `max_chunk_chars=3200` and excluding non-metadata BOQ `spreadsheet_row` rows keeps live 4B extraction reliable within the default 300s timeout.
- **BIFF8 Cached Formula Values:** `xlrd` reads pre-computed cached numeric values stored inside binary `.xls` cells rather than re-evaluating Excel formulas dynamically, which IntelliBid records cleanly via `WorkbookSummary.formula_limitation_note`.
