"""Independent validator for the synthetic flagship, live mini, and scale-25 datasets."""

from __future__ import annotations

import csv
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import fitz
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.demo._catalog import SYNTHETIC_BANNER

EXPECTED_BUDGET = Decimal("1200000000.00")
MINI_EXPECTED_BUDGET = Decimal("100000000.00")


def _dec(val: Any) -> Decimal | None:
    if val is None or val == "":
        return None
    return Decimal(str(val)).quantize(Decimal("0.01"))


def _assert_pdf_readable(pdf_path: Path, *, min_pages: int = 1) -> int:
    if not pdf_path.exists():
        raise AssertionError(f"Missing PDF file: {pdf_path}")
    doc = fitz.open(str(pdf_path))
    try:
        pages = len(doc)
        if pages < min_pages:
            raise AssertionError(f"{pdf_path.name} has {pages} page(s), expected >= {min_pages}")
        first_txt = doc[0].get_text("text")
        if "SYNTHETIC DATA" not in first_txt or "ACADEMIC DEMONSTRATION ONLY" not in first_txt:
            raise AssertionError(f"{pdf_path.name} missing synthetic demo banner on page 1")
        return pages
    finally:
        doc.close()


def _validate_boq_sheet(
    xlsx_path: Path, expected_count: int
) -> tuple[list[dict[str, Any]], Decimal]:
    if not xlsx_path.exists():
        raise AssertionError(f"Missing workbook: {xlsx_path}")
    wb = load_workbook(str(xlsx_path), data_only=True)
    if "BOQ" not in wb.sheetnames:
        raise AssertionError(f"{xlsx_path.name} missing 'BOQ' sheet")
    ws = wb["BOQ"]
    banner = str(ws.cell(row=1, column=1).value or "")
    if SYNTHETIC_BANNER not in banner:
        raise AssertionError(f"{xlsx_path.name} BOQ!A1 missing synthetic banner")

    # Find header row
    header_row = None
    for r in range(1, 15):
        if str(ws.cell(row=r, column=1).value or "").strip() == "Item No.":
            header_row = r
            break
    if header_row is None:
        raise AssertionError(f"{xlsx_path.name} missing 'Item No.' header row")

    parsed_rows: list[dict[str, Any]] = []
    computed_total = Decimal("0.00")
    stated_total = Decimal("0.00")
    for r in range(header_row + 1, ws.max_row + 1):
        ino = ws.cell(row=r, column=1).value
        if ino is None:
            continue
        ino_str = str(ino).strip()
        qty = _dec(ws.cell(row=r, column=5).value)
        rate = _dec(ws.cell(row=r, column=6).value)
        amt = _dec(ws.cell(row=r, column=7).value)
        if ino_str == "TOTAL":
            stated_total = amt or Decimal("0.00")
            continue
        if ino_str.startswith("SEC-") or (qty is None and rate is None and amt is None):
            continue
        if qty is not None and rate is not None:
            computed_total += (qty * rate).quantize(Decimal("0.01"))
        parsed_rows.append(
            {
                "row": r,
                "item_no": ino_str,
                "desc": str(ws.cell(row=r, column=3).value or ""),
                "qty": qty,
                "rate": rate,
                "amt": amt,
            }
        )

    if len(parsed_rows) != expected_count:
        raise AssertionError(
            f"{xlsx_path.name} expected {expected_count} BOQ items, found {len(parsed_rows)}"
        )
    return parsed_rows, stated_total if stated_total > 0 else computed_total


def validate_all(base_dir: Path | None = None) -> dict[str, Any]:
    """Validate flagship, live_mini, scale_25, and protected asset integrity."""
    demo_root = base_dir or (ROOT / "data" / "demo")
    flagship = demo_root / "hospital_flagship"
    tender_dir = flagship / "tender"
    expected_dir = flagship / "expected"

    # 1. Verify tender PDFs & SBD length (28-32 pages)
    tender_pdfs = [
        ("01_notice_inviting_tender.pdf", 1),
        ("02_standard_bidding_document.pdf", 28),
        ("03_technical_specifications.pdf", 2),
        ("05_equipment_requirements.pdf", 1),
        ("06_personnel_requirements.pdf", 1),
        ("07_drawings_and_schedule_index.pdf", 1),
        ("08_prebid_clarifications.pdf", 1),
        ("09_corrigendum_01.pdf", 1),
    ]
    page_counts: dict[str, int] = {}
    for fname, min_p in tender_pdfs:
        pages = _assert_pdf_readable(tender_dir / fname, min_pages=min_p)
        page_counts[fname] = pages
    if page_counts["02_standard_bidding_document.pdf"] > 35:
        raise AssertionError("SBD unexpectedly exceeded 35 pages")

    # 2. Employer BOQ exact 150 items & INR 120.00 Cr
    emp_rows, emp_total = _validate_boq_sheet(tender_dir / "04_employer_boq.xlsx", 150)
    if emp_total != EXPECTED_BUDGET:
        raise AssertionError(f"Employer BOQ total {emp_total} != {EXPECTED_BUDGET}")
    emp_computed = sum(
        (r["qty"] * r["rate"]).quantize(Decimal("0.01"))
        for r in emp_rows
        if r["qty"] is not None and r["rate"] is not None
    )
    if emp_computed != EXPECTED_BUDGET:
        raise AssertionError(f"Employer computed total {emp_computed} != {EXPECTED_BUDGET}")

    # 3. Validate expected JSONs & evidence manifest page counts
    for exp_file in (
        "tender_expected.json",
        "financial_ground_truth.json",
        "technical_compliance_matrix.json",
        "eligibility_matrix.json",
        "risk_register_expected.json",
        "boq_expected.json",
        "evidence_manifest.json",
    ):
        ep = expected_dir / exp_file
        if not ep.exists():
            raise AssertionError(f"Missing expected truth file: {ep}")
        json.loads(ep.read_text(encoding="utf-8"))

    fin_gt = json.loads((expected_dir / "financial_ground_truth.json").read_text(encoding="utf-8"))
    evidence = json.loads((expected_dir / "evidence_manifest.json").read_text(encoding="utf-8"))
    for doc_name, meta in evidence["tender_anchors"].items():
        if doc_name.endswith(".pdf"):
            actual_p = page_counts.get(doc_name)
            if actual_p != meta["pages"]:
                raise AssertionError(
                    f"Manifest page mismatch for {doc_name}: {meta['pages']} vs {actual_p}"
                )

    # 4. Validate all 5 contractors & intentionally absent supporting docs
    expected_missing_support = {
        "B_apexbuild_engineering": "ISO_9001_14001_45001.pdf",
        "D_terraspan_projects": "Site_Safety_Management_Plan.pdf",
        "E_crestline_infrastructure": "Experience_Completion_Certificate.pdf",
    }
    ctr_targets = {c["folder"]: Decimal(c["target_quote"]) for c in fin_gt["contractors"]}
    for folder, target_amt in ctr_targets.items():
        cdir = flagship / "contractors" / folder
        for pname in (
            "01_bid_submission_letter.pdf",
            "03_technical_proposal.pdf",
            "04_financial_turnover_and_bid_capacity.pdf",
            "05_experience_certificates.pdf",
            "06_equipment_list.pdf",
            "07_personnel_cv_schedule.pdf",
            "08_commercial_terms_and_exclusions.pdf",
            "09_timeline_and_methodology.pdf",
        ):
            _assert_pdf_readable(cdir / pname)

        c_rows, c_stated_total = _validate_boq_sheet(cdir / "02_priced_boq.xlsx", 150)
        c_computed = sum(
            (r["qty"] * r["rate"]).quantize(Decimal("0.01"))
            for r in c_rows
            if r["qty"] is not None and r["rate"] is not None
        )
        if c_computed != target_amt:
            raise AssertionError(f"{folder} BOQ computed {c_computed} != target {target_amt}")

        if folder == "B_apexbuild_engineering":
            zero_ex = [
                r for r in c_rows if r["rate"] == Decimal("0.00") and "EXCLUDED" in r["desc"]
            ]
            if len(zero_ex) != 12:
                raise AssertionError(f"Expected 12 excluded zero items for B, found {len(zero_ex)}")
            arith_bugs = [
                r
                for r in c_rows
                if r["rate"] is not None
                and r["amt"] is not None
                and (r["qty"] * r["rate"]).quantize(Decimal("0.01")) != r["amt"]
            ]
            if len(arith_bugs) != 3:
                raise AssertionError(
                    f"Expected 3 arithmetic anomaly rows for B, found {len(arith_bugs)}"
                )

        if folder == "E_crestline_infrastructure":
            blanks = [r for r in c_rows if r["rate"] is None]
            zeros = [r for r in c_rows if r["rate"] == Decimal("0.00")]
            if len(blanks) != 3 or len(zeros) != 2:
                raise AssertionError(
                    f"Expected 3 blank and 2 zero rates for E, got {len(blanks)}/{len(zeros)}"
                )

        missing_doc = expected_missing_support.get(folder)
        if missing_doc and (cdir / "supporting_evidence" / missing_doc).exists():
            raise AssertionError(
                f"Expected missing supporting doc {missing_doc} unexpectedly exists for {folder}"
            )

    # 5. Live mini validation (6-page PDF, 12-item BOQ = INR 10 Cr)
    mini = demo_root / "live_mini"
    mini_pages = _assert_pdf_readable(mini / "tender" / "01_mini_tender_document.pdf", min_pages=5)
    mini_rows, mini_total = _validate_boq_sheet(mini / "tender" / "02_mini_boq.xlsx", 12)
    if mini_total != MINI_EXPECTED_BUDGET:
        raise AssertionError(f"Mini employer BOQ {mini_total} != {MINI_EXPECTED_BUDGET}")
    if (mini / "contractors" / "M2_valuecraft" / "03_iso_certificate.pdf").exists():
        raise AssertionError("M2_valuecraft ISO certificate should be absent")

    # 6. Scale-25 validation
    scale_csv = demo_root / "scale_25" / "scale_25_contractors.csv"
    with scale_csv.open(encoding="utf-8") as fh:
        scale_rows = list(csv.DictReader(fh))
    if len(scale_rows) != 25:
        raise AssertionError(
            f"Expected 25 rows in scale_25_contractors.csv, found {len(scale_rows)}"
        )

    return {
        "status": "PASSED",
        "flagship_sbd_pages": page_counts["02_standard_bidding_document.pdf"],
        "flagship_boq_items": len(emp_rows),
        "flagship_budget_inr": str(emp_total),
        "mini_pages": mini_pages,
        "mini_boq_items": len(mini_rows),
        "scale_25_rows": len(scale_rows),
    }


if __name__ == "__main__":
    print(json.dumps(validate_all(), indent=2))
