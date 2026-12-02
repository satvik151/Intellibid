# Generic BOQ & Spreadsheet Architecture (Phase 2.1B)

This document explains how IntelliBid ingests, validates, classifies, and compares Bill of Quantities (BOQ) spreadsheets cleanly across `.xls`, `.xlsx`, and `.csv` formats without macros, LLM row-by-row overhead, or tender-specific hardcoding.

---

## 1. Plain-Language Architecture Overview (Viva Summary)

In government construction tenders, BOQs often arrive as old binary Excel `.xls` files (BIFF8 OLE2 format) with 1,000+ rows, decorative banners, dozens of hidden helper columns, merged header cells, and disabled macro sheets. Reading them naively or feeding every row to a local 4B LLM causes format crashes, misread columns, or 15+ minute stalls.

IntelliBid solves this with a four-stage **deterministic** pipeline:

1. **Signature-Aware Format Verification (`detect_document_signature`):** Validates file headers by magic bytes (PDF `%PDF-`, OOXML ZIP with `xl/`, OLE2 `D0 CF 11 E0` with UTF-16 `Workbook` stream, or plain UTF-8/CP1252 CSV) and enforces decompression limits (128 MiB cap for OOXML ZIP entries). Spoofed `.xls` files renamed to `.xlsx` or non-workbook OLE containers are rejected cleanly.
2. **Macro-Free Dual-Engine Parsing (`core/parsing/excel_parser.py`):**
   - `.xls` -> `xlrd==2.0.1` (`formatting_info=True` to preserve hidden columns, hidden rows, and merged ranges without executing macros).
   - `.xlsx` -> `openpyxl==3.1.5` (normal `data_only=True` pass when below 1M cells).
   - `.csv` -> standard Python `csv` decoder.
   - `Macros` / macro-only sheets are detected and skipped cleanly while recording `WorkbookSummary.formula_limitation_note`.
3. **Header Discovery & Nonconsecutive Column Mapping:** Scans upper sheet rows (including multi-row merged headers) to identify semantic column roles (`item_number`, `description`, `quantity`, `unit`, `estimated_rate`, `bidder_rate`, `cached_amount`, `amount_in_words`, `tender_rate`, `total_amount_with_taxes`) using a sequential header span guard so stray far-right hidden metadata columns (such as `IE..II`) never corrupt active item rows.
4. **Workbook Role & 10-Way Row Classification:** Separates metadata banners, section headings, unit-only divider rows, work items, totals/subtotals, and tax adjustments while tracking full coordinate provenance (`sheet_name`, `row_start`, `column_letter`, `column_index`, `cell_ref`, `header_role`).

---

## 2. Supported Formats & Signature Rules

| Extension | Required Magic / Structure | Reader Engine | Notes |
| --- | --- | --- | --- |
| `.pdf` | Starts with `%PDF-` | `pymupdf` + optional Tesseract OCR | Zero-image digital divider pages skip OCR |
| `.xlsx` | ZIP `PK` archive containing `xl/workbook.xml` | `openpyxl` | Rejects ZIP bombs >128 MiB and renamed `.xls` |
| `.xls` | OLE2 header `D0 CF 11 E0 A1 B1 1A E1` + `Workbook`/`Book` stream | `xlrd` (`2.0.1`) | Never executes Excel VBA/Excel 4.0 macros |
| `.csv` | Decodable UTF-8/CP1252 structured rows | Python `csv` | Treated as single tabular sheet |

---

## 3. Workbook Role Classification (`SpreadsheetRole`)

`core/extraction/boq_extractor.py` classifies each parsed workbook using structural signals (not filename assumptions):

- `employer_template`: Item structure present, blank bidder name and/or zero bidder rates filled (`bidder_name_present=False` on blank NIC item-rate BOQ templates such as `BOQ_164128.xls`).
- `employer_estimated`: Contains populated engineer/employer estimated rates without contractor bidder pricing.
- `contractor_bid`: Populated bidder name and/or bidder-entered rates or contractor submission context.
- `comparative_statement`: Multi-bidder comparative tabular workbook.
- `unknown`: Fallback when structural columns cannot be mapped cleanly (never silently guessed).

---

## 4. Row Classification & Blank-vs-Zero Rate Semantics

Every parsed spreadsheet row receives one explicit classification in `ParsedSegment.metadata["row_classification"]`:

- `metadata_banner`, `metadata_field`, `table_header`
- `section_heading` (tracked into hierarchical `section_path` and `composite_item_id`)
- `work_item` (extractable priced/unpriced BOQ line item)
- `subtotal`, `total`, `tax_or_adjustment`, `note_or_footer`, `blank`, `ambiguous_row`

Crucially:

- **Blank cell (`""`, `None`)** -> `unit_rate=None`, distinguished from explicit `0`! Under common government tender pricing rules (`deemed_included_blank_rate`), an unpriced/blank item in a contractor bid triggers `DEEMED_INCLUDED` during BOQ alignment rather than crashing arithmetic or silently reading `0.00` as an omission.
- **Explicit zero (`0` or `0.00`)** -> `unit_rate=Decimal("0")`.
- **Cached amounts & amount-in-words** (`cached_amount`, `amount_in_words`) are preserved alongside `rate * quantity` computed totals so `ARITHMETIC_DISCREPANCY` and `WORDS_FIGURES_CONFLICT` checks stay deterministic (`Decimal` arithmetic only).

---

## 5. Specification-Aware & Preamble-Deduplicated Matching

- **`core/matching/boq_matcher.py` (`match_boq_items`):** Extracts physical specifications (concrete/steel grades `M15..M100`, `Fe415..Fe600`, rebar/pipe/plate dimensions `10 mm vs 12 mm`, strengths `MPa`, capacities `cum/hr` vs `kW`/`kVA`, IS/ASTM codes). Near-identical BOQ items differing in dimension, grade, quantity, or unit raise explicit flags (`SPECIFICATION_MISMATCH`, `QUANTITY_MISMATCH`, `UNIT_MISMATCH`, `MODIFIED_DESCRIPTION`, `DEEMED_INCLUDED`, `ARITHMETIC_DISCREPANCY`) and set `needs_review=True`.
- **`core/extraction/boq_specs.py` (`summarize_boq_technical_specs`):** Deduplicates repeated tender preambles using SHA-256 digests and aggregates structured spec attributes deterministically with **0 LLM requests**.
- **`core/extraction/tender_extractor.py`:** Filters out BOQ `work_item` `spreadsheet_row` rows before building LLM tender chunks (`max_chunk_chars=3200`), ensuring 1,300+ BOQ rows never flood Ollama context windows.
