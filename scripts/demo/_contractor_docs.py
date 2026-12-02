"""Generate the 5 flagship contractor submission packages and ground-truth expectations."""

from __future__ import annotations

import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from scripts.demo._catalog import (
    AUTHORITY_NAME,
    CONTRACTOR_PROFILES,
    EQUIPMENT_REQUIREMENTS,
    ESTIMATED_BUDGET,
    EVAL_REFERENCE_DATE,
    MIN_ANNUAL_TURNOVER,
    MIN_FINANCIAL_RESOURCES,
    PERSONNEL_REQUIREMENTS,
    PROJECT_DURATION_MONTHS,
    PROJECT_NAME,
    SYNTHETIC_BANNER,
    TENDER_REF,
)
from scripts.demo._doc_builders import CONTENT_WIDTH, PdfStoryBuilder, build_xlsx_workbook

QUANT_2 = Decimal("0.01")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(QUANT_2, rounding=ROUND_HALF_UP)


def _compute_bid_capacity(a_val: Decimal | None, b_val: Decimal | None) -> Decimal | None:
    if a_val is None or b_val is None:
        return None
    return _q2(a_val * Decimal("2.0") * Decimal("2") - b_val)


def _build_contractor_boq_rows(
    profile: dict[str, Any],
    employer_items: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build deterministic 150-item contractor BOQ rows and exact reconciliation metrics."""
    folder = profile["folder"]
    target_quote: Decimal = profile["target_quote"]

    # Map special per-item rules cleanly
    b_excluded = {
        "7.1",
        "7.2",
        "7.3",
        "7.4",
        "7.5",
        "7.6",
        "10.1",
        "10.2",
        "10.3",
        "10.4",
        "10.5",
        "10.6",
    }
    b_arith_err_items = {"1.2", "5.8", "8.4"}
    e_blank_items = {"1.18", "4.11", "6.12"}
    e_zero_items = {"2.16", "9.8"}

    excluded_set = b_excluded if folder.startswith("B_") else set()
    blank_set = e_blank_items if folder.startswith("E_") else set()
    zero_set = e_zero_items if folder.startswith("E_") else set()
    arith_set = b_arith_err_items if folder.startswith("B_") else set()

    # Determine ratio factor over included items to hit target_quote accurately
    included_base = sum(
        (
            it["estimated_amount"]
            for it in employer_items
            if it["item_number"] not in excluded_set | blank_set | zero_set
        ),
        Decimal("0.00"),
    )
    ratio = target_quote / included_base if included_base > 0 else Decimal("1")

    item_records: list[dict[str, Any]] = []
    running_true_total = Decimal("0.00")
    last_adjustable_idx = -1

    for idx, it in enumerate(employer_items):
        ino = it["item_number"]
        qty: Decimal = it["quantity"]
        if ino in blank_set:
            rate: Decimal | None = None
            true_amt = Decimal("0.00")
            stated_amt: Decimal | None = None
            state_flag = "blank"
        elif ino in excluded_set or ino in zero_set:
            rate = Decimal("0.00")
            true_amt = Decimal("0.00")
            stated_amt = Decimal("0.00")
            state_flag = "excluded" if ino in excluded_set else "explicit_zero"
        else:
            raw_rate = _q2(it["estimated_rate"] * ratio)
            rate = max(Decimal("1.00"), raw_rate)
            true_amt = _q2(qty * rate)
            stated_amt = true_amt
            state_flag = "priced"
            last_adjustable_idx = idx
        running_true_total += true_amt
        item_records.append(
            {
                "item": it,
                "rate": rate,
                "true_amount": true_amt,
                "stated_amount": stated_amt,
                "state_flag": state_flag,
                "arith_discrepancy": Decimal("0.00"),
            }
        )

    # Adjust final unit-1 priced item (or close integer quantity) so true sum equals target_quote
    diff = target_quote - running_true_total
    if diff != Decimal("0.00"):
        # Pick last priced item with qty == 1 or integer dividing diff cleanly, else create clean rate
        adj_idx = last_adjustable_idx
        for idx, rec in enumerate(item_records):
            if rec["state_flag"] == "priced" and rec["item"]["quantity"] == Decimal("1"):
                adj_idx = idx
        rec = item_records[adj_idx]
        q = rec["item"]["quantity"]
        new_true = rec["true_amount"] + diff
        new_rate = _q2(new_true / q)
        new_true_exact = _q2(q * new_rate)
        delta_after = target_quote - (running_true_total - rec["true_amount"] + new_true_exact)
        rec["rate"] = new_rate
        rec["true_amount"] = new_true_exact
        rec["stated_amount"] = new_true_exact
        if delta_after != Decimal("0.00"):
            # Fine-tune another qty=1 or small item if division left 0.01..0.50 residual
            for idx2, rec2 in enumerate(item_records):
                if idx2 != adj_idx and rec2["state_flag"] == "priced":
                    q2_item = rec2["item"]["quantity"]
                    if q2_item == Decimal("1"):
                        rec2["rate"] = _q2(rec2["rate"] + delta_after)
                        rec2["true_amount"] = rec2["rate"]
                        rec2["stated_amount"] = rec2["rate"]
                        break

    # Apply deliberate arithmetic mistakes ONLY in stated_amount on B's flagged lines
    arith_anomalies: list[dict[str, Any]] = []
    if arith_set:
        shifts = [Decimal("-2500000.00"), Decimal("-1800000.00"), Decimal("-1200000.00")]
        shift_idx = 0
        for rec in item_records:
            ino = rec["item"]["item_number"]
            if ino in arith_set and rec["rate"] is not None:
                err = shifts[shift_idx]
                shift_idx += 1
                rec["stated_amount"] = _q2(rec["true_amount"] + err)
                rec["arith_discrepancy"] = err
                arith_anomalies.append(
                    {
                        "item_number": ino,
                        "description": rec["item"]["description"],
                        "qty": str(rec["item"]["quantity"]),
                        "quoted_rate": str(rec["rate"]),
                        "expected_extended_amount": str(rec["true_amount"]),
                        "stated_extended_amount": str(rec["stated_amount"]),
                        "discrepancy": str(err),
                    }
                )

    true_total = _q2(sum((r["true_amount"] for r in item_records), Decimal("0.00")))
    stated_total = _q2(
        sum(
            (r["stated_amount"] for r in item_records if r["stated_amount"] is not None),
            Decimal("0.00"),
        )
    )
    tax_incl = profile["tax_inclusion"]
    if tax_incl == "excluded":
        leveled_total = _q2(true_total * Decimal("1.18"))
    elif tax_incl == "unclear":
        leveled_total = _q2(true_total * Decimal("1.18"))
    else:
        leveled_total = true_total

    # Build XLSX table rows grouped by section
    xlsx_rows: list[dict[str, Any]] = []
    current_sec = None
    for rec in item_records:
        it = rec["item"]
        sec_key = (it["section_code"], it["section_title"])
        if sec_key != current_sec:
            current_sec = sec_key
            xlsx_rows.append(
                {
                    "kind": "section",
                    "values": [it["section_code"], "", it["section_title"], "", None, None, None],
                }
            )
        rate_val = float(rec["rate"]) if rec["rate"] is not None else None
        amt_val = float(rec["stated_amount"]) if rec["stated_amount"] is not None else None
        remark = (
            "RATE LEFT BLANK (DEEMED INCLUDED CHECK)"
            if rec["state_flag"] == "blank"
            else (
                "EXCLUDED FROM SCOPE (0.00)"
                if rec["state_flag"] == "excluded"
                else ("EXPLICIT ZERO RATE (0.00)" if rec["state_flag"] == "explicit_zero" else "")
            )
        )
        tag = (
            f"item_{it['item_number']}"
            if rec["state_flag"] != "priced" or it["item_number"] in arith_set
            else None
        )
        xlsx_rows.append(
            {
                "kind": "data",
                "tag": tag,
                "values": [
                    it["item_number"],
                    it["code"],
                    f"{it['description']}" + (f" [{remark}]" if remark else ""),
                    it["unit"],
                    float(it["quantity"]),
                    rate_val,
                    amt_val,
                ],
            }
        )

    xlsx_rows.append(
        {
            "kind": "total",
            "tag": "boq_stated_total",
            "values": [
                "TOTAL",
                "",
                f"TOTAL QUOTED AMOUNT ({profile['tax_inclusion'].upper()} GST)",
                "",
                None,
                None,
                float(stated_total),
            ],
        }
    )

    metrics = {
        "quoted_total_stated": str(stated_total),
        "computed_true_total": str(true_total),
        "tax_inclusion": tax_incl,
        "tax_leveled_total": str(leveled_total),
        "deviation_vs_budget_pct": str(
            _q2(((leveled_total - ESTIMATED_BUDGET) / ESTIMATED_BUDGET) * Decimal("100"))
        ),
        "arithmetic_discrepancies": arith_anomalies,
        "excluded_zero_items": sorted(excluded_set),
        "blank_rate_items": sorted(blank_set),
        "explicit_zero_items": sorted(zero_set),
        "item_count_total": len(item_records),
        "item_count_priced": sum(1 for r in item_records if r["state_flag"] == "priced"),
    }
    return xlsx_rows, metrics


def _write_contractor_package(
    ctr_dir: Path,
    profile: dict[str, Any],
    employer_items: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Create all PDF/XLSX files for one contractor and return anchor + financial metadata."""
    ctr_dir.mkdir(parents=True, exist_ok=True)
    sup_dir = ctr_dir / "supporting_evidence"
    sup_dir.mkdir(parents=True, exist_ok=True)

    folder = profile["folder"]
    cname = profile["name"]
    cid = profile["id_code"]
    recs: dict[str, Any] = {}

    boq_rows, fin_metrics = _build_contractor_boq_rows(profile, employer_items)
    tax_note = {
        "included": "Inclusive of 18% GST and statutory levies.",
        "excluded": "Strictly EXCLUSIVE of 18% GST (GST extra as applicable at 18%).",
        "unclear": "Taxes as applicable per prevailing notifications (GST treatment unclear).",
    }[profile["tax_inclusion"]]

    # 1. Bid Submission Letter
    b1 = PdfStoryBuilder(
        doc_title=f"{cid} - Bid Submission Letter",
        authority=cname,
        tender_ref=TENDER_REF,
        synthetic_banner=SYNTHETIC_BANNER,
    )
    b1.add_cover_block(
        title=f"TECHNICAL & COMMERCIAL BID SUBMISSION LETTER — {cname}",
        subtitle=f"Submitted to {AUTHORITY_NAME} for {PROJECT_NAME}",
        metadata_rows=[
            ("Contractor Name", cname),
            ("Contractor Synthetic ID", cid),
            ("Quoted Base Bid Amount", f"INR {Decimal(fin_metrics['quoted_total_stated']):,.2f}"),
            ("GST Treatment", tax_note),
            ("Proposed Completion Duration", f"{profile['duration_months']} Calendar Months"),
            ("Bid Validity", "120 Days from Bid Opening"),
        ],
    )
    b1.add_heading("Formal Undertaking & Bid Summary", level=2, anchor_id="bid_letter_main")
    b1.add_paragraph(
        f"We, {cname}, hereby submit our responsive bid against Tender Ref {TENDER_REF} for {PROJECT_NAME}. "
        f"Our quoted sum stands at INR {Decimal(fin_metrics['quoted_total_stated']):,.2f} ({tax_note}) with "
        f"completion in {profile['duration_months']} calendar months against the employer schedule of "
        f"{PROJECT_DURATION_MONTHS} months.",
        anchor_id="bid_letter_quote",
    )
    recs["01_bid_submission_letter.pdf"] = b1.save(ctr_dir / "01_bid_submission_letter.pdf")

    # 2. Priced BOQ Workbook
    recs["02_priced_boq.xlsx"] = build_xlsx_workbook(
        ctr_dir / "02_priced_boq.xlsx",
        [
            {
                "name": "Preamble",
                "banner": SYNTHETIC_BANNER,
                "headers": ["Bidder Declaration", "Statement"],
                "col_widths": [28, 80],
                "rows": [
                    {"kind": "data", "values": ["Bidder", cname]},
                    {
                        "kind": "data",
                        "values": ["Quoted Total", float(fin_metrics["quoted_total_stated"])],
                    },
                    {"kind": "data", "values": ["GST Basis", tax_note]},
                ],
            },
            {
                "name": "BOQ",
                "banner": SYNTHETIC_BANNER,
                "meta_rows": [
                    ("Bidder", cname),
                    ("Tender Ref", TENDER_REF),
                    ("Tax Basis", tax_note),
                ],
                "headers": [
                    "Item No.",
                    "Item Code",
                    "Description of Work Item",
                    "Unit",
                    "Quantity",
                    "Quoted Rate (INR)",
                    "Quoted Amount (INR)",
                ],
                "col_widths": [12, 15, 62, 10, 14, 20, 22],
                "qty_cols": [5],
                "currency_cols": [6, 7],
                "tag_col": 6,
                "rows": boq_rows,
            },
        ],
    )

    # 3. Technical Proposal (intentional specification variations across A..E)
    spec_profiles = {
        "A_vertex_infraworks": [
            (
                "Structural Concrete",
                "M30 / M35 Design Mix (32-38 MPa cube strength, automated batching)",
                "IS 456",
            ),
            (
                "Reinforcement Steel",
                "Fe500D high-ductility TMT steel with heat-wise mill test certificates",
                "IS 1786",
            ),
            (
                "Fire-Rated Doors",
                "120 Minutes double-leaf UL/IS 3614 fire-rated doors across stairs, ICU, OT",
                "IS 3614",
            ),
            (
                "OT Filtration",
                "Terminal HEPA H14 (99.995% @ 0.3 micron) laminar flow at 22 ACH",
                "ISO 14644-1",
            ),
            (
                "MGPS Piping",
                "BS EN 13348 degreased copper pipes, nitrogen-purged brazing, HTM 02-01 test",
                "HTM 02-01",
            ),
            (
                "Substation & DG",
                "Dual 1000 kVA ONAN transformers + dual 1010 kVA acoustic DG sets",
                "IS 1180",
            ),
            (
                "Hospital Lifts",
                "6 Nos. 1600 kg / 26-passenger SS304 traction lifts with ARD",
                "IS 14665",
            ),
            (
                "Hospital STP",
                "120 KLD MBBR + UF/UV tertiary STP guaranteeing BOD <= 10 mg/L",
                "CPCB",
            ),
        ],
        "B_apexbuild_engineering": [
            (
                "Structural Concrete",
                "M25 concrete offered for super-structure slabs and beams instead of M30 (25 MPa)",
                "IS 456",
            ),
            (
                "Reinforcement Steel",
                "Standard Fe500 TMT rebar offered in lieu of Fe500D (lower elongation 12%)",
                "IS 1786",
            ),
            (
                "Fire-Rated Doors",
                "60 minutes fire-rated doors proposed for ward corridors instead of 120 minutes",
                "IS 3614",
            ),
            (
                "OT Filtration",
                "HEPA H13 (99.95%) offered instead of HEPA H14 laminar plenums",
                "ISO 14644-1",
            ),
            (
                "MGPS Piping",
                "EXCLUDED — Medical Gas Pipeline System (MGPS) excluded from scope",
                "Exclusion",
            ),
            ("Substation & DG", "Dual 1000 kVA transformers + 1010 kVA DG proposed", "IS 1180"),
            (
                "Hospital Lifts",
                "Standard 1000 kg / 15-passenger passenger lifts instead of 1600 kg stretcher bed lifts",
                "Deviation",
            ),
            (
                "Hospital STP",
                "EXCLUDED — 120 KLD Sewage Treatment Plant excluded from our bid",
                "Exclusion",
            ),
        ],
        "C_meridian_construction": [
            (
                "Structural Concrete",
                "M35 high-performance concrete offered across foundation and frame (>= 35 MPa)",
                "IS 456",
            ),
            (
                "Reinforcement Steel",
                "Fe500D corrosion-resistant TMT CRS steel per IS 1786",
                "IS 1786",
            ),
            (
                "Fire-Rated Doors",
                "120 Minutes certified steel fire doors across all clinical blocks",
                "IS 3614",
            ),
            (
                "OT Filtration",
                "HEPA H14 terminal laminar OT AHUs (99.995% @ 0.3 micron, 24 ACH)",
                "ISO 14644-1",
            ),
            (
                "MGPS Piping",
                "Full HTM 02-01 / BS EN 13348 medical gas copper pipeline & alarms",
                "HTM 02-01",
            ),
            ("Substation & DG", "2 x 1000 kVA dry/oil + 2 x 1010 kVA DG auto-sync", "IS 1180"),
            (
                "Hospital Lifts",
                "6 Nos. 1600 kg hospital bed elevators with antimicrobial SS304",
                "IS 14665",
            ),
            ("Hospital STP", "120 KLD MBBR + MBR upgrade achieving BOD <= 5 mg/L", "CPCB"),
        ],
        "D_terraspan_projects": [
            (
                "Structural Concrete",
                "M30 RCC compliant design mix across structural frame",
                "IS 456",
            ),
            ("Reinforcement Steel", "Fe500D TMT steel compliant per IS 1786", "IS 1786"),
            (
                "Fire-Rated Doors",
                "120 minutes doors compliant; lead-lined AERB doors only 50% quantity included",
                "Partial",
            ),
            (
                "OT Filtration",
                "HEPA H14 OT AHU compliant; BIM Level-2 clash modeling excluded",
                "Partial",
            ),
            ("MGPS Piping", "Cu BS EN 13348 MGPS piping compliant", "HTM 02-01"),
            ("Substation & DG", "2 x 1000 kVA + 2 x 1010 kVA DG compliant", "IS 1180"),
            ("Hospital Lifts", "1600 kg hospital elevators compliant", "IS 14665"),
            ("Hospital STP", "120 KLD MBBR STP compliant", "CPCB"),
        ],
        "E_crestline_infrastructure": [
            (
                "Structural Concrete",
                "Grade M25/M30 concrete may be used subject to site vendor availability",
                "Unclear",
            ),
            (
                "Reinforcement Steel",
                "Fe500D/Fe500 steel subject to primary/secondary rolling mill stock",
                "Unclear",
            ),
            ("Fire-Rated Doors", "120 min fire doors as per approved hardware schedule", "IS 3614"),
            (
                "OT Filtration",
                "HEPA filters (H13/H14) subject to final AHU vendor make approval",
                "Unclear",
            ),
            (
                "MGPS Piping",
                "Medical gas piping included (exact outlet counts to be finalized post-award)",
                "Unclear",
            ),
            ("Substation & DG", "2 x 1000 kVA transformers & 2 x 1010 kVA DG sets", "IS 1180"),
            ("Hospital Lifts", "6 Nos. hospital elevators", "IS 14665"),
            ("Hospital STP", "120 KLD STP included", "CPCB"),
        ],
    }

    b3 = PdfStoryBuilder(
        doc_title=f"{cid} - Technical Proposal",
        authority=cname,
        tender_ref=TENDER_REF,
        synthetic_banner=SYNTHETIC_BANNER,
    )
    b3.add_cover_block(
        title=f"TECHNICAL COMPLIANCE PROPOSAL — {cname}",
        subtitle=PROJECT_NAME,
        metadata_rows=[("Bidder", cname), ("Tender Reference", TENDER_REF)],
    )
    b3.add_heading("Subsystem Technical Compliance Schedule", level=2, anchor_id="tech_prop_table")
    b3.add_table(
        headers=["Discipline / Subsystem", "Offered Technical Specification", "Reference"],
        rows=[[a, b, c] for a, b, c in spec_profiles[folder]],
        col_widths=[125.0, 290.0, CONTENT_WIDTH - 415.0],
        anchor_id="tech_spec_matrix",
    )
    recs["03_technical_proposal.pdf"] = b3.save(ctr_dir / "03_technical_proposal.pdf")

    # 4. Financial Turnover & Bid Capacity
    turn = profile["turnover_peak"]
    fin_res = profile["fin_resources"]
    cap_a = profile["bid_cap_A"]
    cap_b = profile["bid_cap_B"]
    assessed_cap = _compute_bid_capacity(cap_a, cap_b)

    b4 = PdfStoryBuilder(
        doc_title=f"{cid} - Financial Turnover & Bid Capacity",
        authority=cname,
        tender_ref=TENDER_REF,
        synthetic_banner=SYNTHETIC_BANNER,
    )
    b4.add_cover_block(
        title=f"AUDITED FINANCIAL TURNOVER & BID CAPACITY — {cname}",
        subtitle=f"UDIN CA Certificate (Synthetic Fixture) — {TENDER_REF}",
        metadata_rows=[
            (
                "Peak Annual Turnover (Last 5 FYs)",
                f"INR {turn:,.2f}" if turn else "OMITTED FOR FY 2024-25 (PENDING AUDIT)",
            ),
            (
                "Solvency / Unencumbered Credit Line",
                f"INR {fin_res:,.2f}" if fin_res else "Not Provided",
            ),
            (
                "Bid Capacity A (Max Annual Civil Work)",
                f"INR {cap_a:,.2f}" if cap_a else "Not Provided",
            ),
            (
                "Bid Capacity B (Existing Commitments)",
                f"INR {cap_b:,.2f}" if cap_b is not None else "NOT DISCLOSED / MISSING",
            ),
            ("Tender Multiplier N", "2.0 Years (24 / 12 Months)"),
            (
                "Computed Available Bid Capacity (A*N*2 - B)",
                f"INR {assessed_cap:,.2f}" if assessed_cap is not None else "UNKNOWN (B MISSING)",
            ),
        ],
    )
    fy_rows = (
        [
            ["FY 2024-25", f"INR {turn:,.2f}", "SYN-UDIN-2025-01"],
            ["FY 2023-24", f"INR {_q2(turn * Decimal('0.88')):,.2f}", "SYN-UDIN-2024-02"],
            ["FY 2022-23", f"INR {_q2(turn * Decimal('0.76')):,.2f}", "SYN-UDIN-2023-03"],
        ]
        if turn
        else [
            ["FY 2024-25", "AUDIT PENDING — CERTIFICATE NOT ATTACHED", "PENDING"],
            ["FY 2023-24", "INR 142,00,00,000.00 (Partial pre-merger)", "SYN-UDIN-2024-99"],
        ]
    )
    b4.add_heading("5-Year Audited Construction Turnover", level=2, anchor_id="fin_turnover")
    b4.add_table(
        headers=["Financial Year", "Audited Civil Construction Turnover", "CA UDIN Ref"],
        rows=fy_rows,
        col_widths=[120.0, 250.0, CONTENT_WIDTH - 370.0],
        anchor_id="fin_turnover_table",
    )
    recs["04_financial_turnover_and_bid_capacity.pdf"] = b4.save(
        ctr_dir / "04_financial_turnover_and_bid_capacity.pdf"
    )

    # 5. Experience Certificates Schedule
    exp_rows = {
        "A_vertex_infraworks": [
            [
                "EXP-A1",
                "Regional Cancer & Surgical Tower, Nagpur",
                "INR 108,50,00,000.00",
                "2024-09-18",
                "Attached (Option B Met)",
            ],
            [
                "EXP-A2",
                "District General Hospital Annex, Nashik",
                "INR 54,00,00,000.00",
                "2022-11-30",
                "Attached",
            ],
        ],
        "B_apexbuild_engineering": [
            [
                "EXP-B1",
                "Municipal Shopping Plaza & Offices, Surat",
                "INR 35,00,00,000.00",
                "2023-07-10",
                "Attached (< INR 48 Cr & Non-Hospital)",
            ],
            [
                "EXP-B2",
                "Commercial Warehouse Phase-II, Vadodara",
                "INR 28,40,00,000.00",
                "2022-03-14",
                "Attached (< INR 48 Cr)",
            ],
        ],
        "C_meridian_construction": [
            [
                "EXP-C1",
                "Apex Medical College & 450-Bed Hospital, Mysuru",
                "INR 72,00,00,000.00",
                "2024-12-20",
                "Attached (Option A Work 1)",
            ],
            [
                "EXP-C2",
                "State Trauma & Critical Care Centre, Kochi",
                "INR 68,00,00,000.00",
                "2023-06-15",
                "Attached (Option A Work 2)",
            ],
        ],
        "D_terraspan_projects": [
            [
                "EXP-D1",
                "Mother & Child Hospital Block, Indore",
                "INR 102,00,00,000.00",
                "2017-04-22",
                "OUTSIDE 5-YR WINDOW (> cutoff 2021-06-15)",
            ],
            [
                "EXP-D2",
                "Regional Polyclinic Upgrade, Bhopal",
                "INR 31,00,00,000.00",
                "2023-10-05",
                "Attached (< INR 48 Cr)",
            ],
        ],
        "E_crestline_infrastructure": [
            [
                "EXP-E1",
                "Integrated Super Speciality Wing, Chandigarh",
                "INR 98,00,00,000.00",
                "2024-02-11",
                "DECLARED IN TABLE — COMPLETION CERTIFICATE ABSENT",
            ],
        ],
    }
    b5 = PdfStoryBuilder(
        doc_title=f"{cid} - Experience Certificates",
        authority=cname,
        tender_ref=TENDER_REF,
        synthetic_banner=SYNTHETIC_BANNER,
    )
    b5.add_cover_block(
        title=f"SIMILAR WORK EXPERIENCE STATEMENT — {cname}",
        subtitle=f"Reference Cutoff Date: {EVAL_REFERENCE_DATE} (5-Year Lookback from 2021-06-15)",
        metadata_rows=[("Bidder", cname), ("Qualification Claim", profile["experience_option"])],
    )
    b5.add_heading("Declared Similar Works Schedule", level=2, anchor_id="exp_schedule")
    b5.add_table(
        headers=[
            "Ref ID",
            "Project Description",
            "Executed Value",
            "Completion Date",
            "Certificate Status",
        ],
        rows=exp_rows[folder],
        col_widths=[58.0, 175.0, 102.0, 75.0, CONTENT_WIDTH - 410.0],
        anchor_id="exp_table",
    )
    recs["05_experience_certificates.pdf"] = b5.save(ctr_dir / "05_experience_certificates.pdf")

    # 6. Equipment List
    b6 = PdfStoryBuilder(
        doc_title=f"{cid} - Plant & Equipment Schedule",
        authority=cname,
        tender_ref=TENDER_REF,
        synthetic_banner=SYNTHETIC_BANNER,
    )
    b6.add_cover_block(
        title=f"PLANT & EQUIPMENT DEPLOYMENT SCHEDULE — {cname}",
        subtitle=f"Response to Annexure-I — {TENDER_REF}",
        metadata_rows=[("Bidder", cname)],
    )
    eq_rows = []
    for sl_no, eq_item in enumerate(EQUIPMENT_REQUIREMENTS, start=1):
        age = 2
        status = "Owned / Calibrated"
        if folder.startswith("B_") and sl_no in {1, 2, 4, 8}:
            age = eq_item["max_age_years"] + 3
            status = f"AGE {age} YRS EXCEEDS MAX {eq_item['max_age_years']} YRS / LEASE UNCONFIRMED"
        elif folder.startswith("D_") and sl_no in {1, 2}:
            age = eq_item["max_age_years"] + 2
            status = f"AGE {age} YRS EXCEEDS MAX {eq_item['max_age_years']} YRS"
        elif folder.startswith("E_") and sl_no == 10:
            age = 4
            status = "THIRD-PARTY CALIBRATION LOG NOT ATTACHED"
        eq_rows.append(
            [
                str(sl_no),
                eq_item["name"],
                eq_item["min_capacity"],
                f"{age} Yrs (Limit {eq_item['max_age_years']} Yrs)",
                status,
            ]
        )
    b6.add_heading("Committed Equipment Schedule (12 Items)", level=2, anchor_id="ctr_eq_list")
    b6.add_table(
        headers=["Sl.", "Equipment", "Offered Spec", "Offered Age", "Ownership / Compliance"],
        rows=eq_rows,
        col_widths=[28.0, 125.0, 130.0, 92.0, CONTENT_WIDTH - 375.0],
    )
    recs["06_equipment_list.pdf"] = b6.save(ctr_dir / "06_equipment_list.pdf")

    # 7. Personnel CV Schedule
    b7 = PdfStoryBuilder(
        doc_title=f"{cid} - Key Technical Personnel",
        authority=cname,
        tender_ref=TENDER_REF,
        synthetic_banner=SYNTHETIC_BANNER,
    )
    b7.add_cover_block(
        title=f"KEY TECHNICAL PERSONNEL SCHEDULE — {cname}",
        subtitle=f"Response to Annexure-II — {TENDER_REF}",
        metadata_rows=[("Bidder", cname)],
    )
    per_rows = []
    for sl_no, pr in enumerate(PERSONNEL_REQUIREMENTS, start=1):
        qual = pr["alt"] if (folder.startswith("C_") and sl_no in {1, 3, 5}) else pr["education"]
        exp_yrs = pr["min_years"] + 2
        note = "CV & Consent Signed"
        if folder.startswith("B_") and sl_no in {4, 7}:
            qual = "Diploma (3 yrs)"
            exp_yrs = max(2, pr["min_years"] - 4)
            note = "UNDERQUALIFIED AGAINST ANNEXURE-II"
        elif folder.startswith("D_") and sl_no == 6:
            note = "SAFETY OFFICER CONSENT UNSIGNED"
        elif folder.startswith("E_") and sl_no in {4, 8}:
            note = "NO HOSPITAL MGPS/BIM REFERENCE IN CV"
        per_rows.append([str(sl_no), pr["role"], qual, f"{exp_yrs} Yrs", note])
    b7.add_heading("Proposed Key Personnel Team (10 Roles)", level=2, anchor_id="ctr_per_list")
    b7.add_table(
        headers=["Sl.", "Role", "Qualification Offered", "Exp", "Verification Status"],
        rows=per_rows,
        col_widths=[26.0, 120.0, 165.0, 52.0, CONTENT_WIDTH - 363.0],
    )
    recs["07_personnel_cv_schedule.pdf"] = b7.save(ctr_dir / "07_personnel_cv_schedule.pdf")

    # 8. Commercial Terms & Exclusions
    comm_bullets = {
        "A_vertex_infraworks": [
            "100% Unconditional acceptance of all NIT, SBD, GCC, SCC, and Technical Specification clauses.",
            "Quoted lump-sum prices are strictly inclusive of 18% GST and 24-month DLP O&M.",
            "Mobilization advance limited to 10% against bank guarantee per ITB 6.5.",
        ],
        "B_apexbuild_engineering": [
            "EXCLUSION 1: Medical Gas Pipeline System (MGPS, Section 7.1-7.6) is explicitly EXCLUDED from our scope and price.",
            "EXCLUSION 2: 120 KLD Sewage Treatment Plant & Effluent works (Section 10.1-10.6) are EXCLUDED and assigned to employer.",
            "COMMERCIAL DEVIATION: Price escalation claimed on all steel/cement items without base threshold.",
        ],
        "C_meridian_construction": [
            "Full compliance with scope, 24-month DLP, and 18% GST inclusive pricing.",
            "COMMERCIAL CLARIFICATION: Contractor requests 15% interest-free mobilization advance instead of 10% tender limit.",
        ],
        "D_terraspan_projects": [
            "TAX EXCLUSION: All unit rates in BOQ are strictly EXCLUSIVE of 18% GST (18% GST payable extra).",
            "PARTIAL SCOPE: BIM Level-2 LOD 350 modeling excluded and only 50% of AERB lead-lined shielding included.",
        ],
        "E_crestline_infrastructure": [
            "TAX AMBIGUITY: Applicable taxes, levies, and GST shall be charged as per actual notifications at billing time.",
            "BOQ RATES NOTE: Certain BOQ items are intentionally blank or 0.00; clarification required prior to award.",
        ],
    }
    b8 = PdfStoryBuilder(
        doc_title=f"{cid} - Commercial Terms & Exclusions",
        authority=cname,
        tender_ref=TENDER_REF,
        synthetic_banner=SYNTHETIC_BANNER,
    )
    b8.add_cover_block(
        title=f"COMMERCIAL TERMS, EXCEPTIONS & EXCLUSIONS — {cname}",
        subtitle=TENDER_REF,
        metadata_rows=[("Bidder", cname), ("Tax Regime", tax_note)],
    )
    b8.add_heading("Commercial Deviations & Scope Conditions", level=2, anchor_id="comm_terms")
    b8.add_bullets(comm_bullets[folder], anchor_id="comm_bullets")
    recs["08_commercial_terms_and_exclusions.pdf"] = b8.save(
        ctr_dir / "08_commercial_terms_and_exclusions.pdf"
    )

    # 9. Timeline & Methodology
    b9 = PdfStoryBuilder(
        doc_title=f"{cid} - Construction Timeline & Methodology",
        authority=cname,
        tender_ref=TENDER_REF,
        synthetic_banner=SYNTHETIC_BANNER,
    )
    b9.add_cover_block(
        title=f"EXECUTION METHODOLOGY & CONSTRUCTION SCHEDULE — {cname}",
        subtitle=f"Target Completion: {profile['duration_months']} Months vs Tender {PROJECT_DURATION_MONTHS} Months",
        metadata_rows=[
            ("Bidder", cname),
            ("Proposed Duration", f"{profile['duration_months']} Months"),
        ],
    )
    dur_note = f"Proposed completion period is {profile['duration_months']} months " + (
        "(exceeds prescribed 24-month cap by 4 months — timeline deviation risk)."
        if profile["duration_months"] > 24
        else "(meets or beats 24-month target)."
    )
    b9.add_heading("Critical Path & Phasing Commitment", level=2, anchor_id="timeline_plan")
    b9.add_paragraph(dur_note, anchor_id="timeline_duration")
    recs["09_timeline_and_methodology.pdf"] = b9.save(ctr_dir / "09_timeline_and_methodology.pdf")

    # Supporting evidence files — omit intentionally missing docs!
    missing_for = {
        "B_apexbuild_engineering": {"ISO_9001_14001_45001.pdf"},
        "D_terraspan_projects": {"Site_Safety_Management_Plan.pdf"},
        "E_crestline_infrastructure": {"Experience_Completion_Certificate.pdf"},
    }.get(folder, set())

    support_specs = [
        ("EMD_Bank_Guarantee.pdf", f"Synthetic EMD Bank Guarantee Receipt — INR 2.40 Cr ({cname})"),
        ("GST_and_PAN_Registration.pdf", f"Synthetic GSTIN & Corporate Tax Registration ({cname})"),
        ("ISO_9001_14001_45001.pdf", f"Synthetic ISO 9001 / 14001 / 45001 Certificates ({cname})"),
        (
            "Site_Safety_Management_Plan.pdf",
            f"Hospital Infection Control & Site HSE Plan ({cname})",
        ),
        (
            "Experience_Completion_Certificate.pdf",
            f"Authenticated Employer Completion Certificate ({cname})",
        ),
    ]
    for fname, body in support_specs:
        if fname in missing_for:
            continue
        sb = PdfStoryBuilder(
            doc_title=f"{cid} - {fname}",
            authority=cname,
            tender_ref=TENDER_REF,
            synthetic_banner=SYNTHETIC_BANNER,
        )
        sb.add_cover_block(
            title=fname.replace("_", " ").replace(".pdf", ""),
            subtitle=f"Supporting Documentary Evidence — {cname}",
            metadata_rows=[
                ("Bidder", cname),
                ("Artifact Status", "Present (Synthetic Academic Fixture)"),
            ],
        )
        sb.add_paragraph(body, anchor_id="support_body")
        recs[f"supporting_evidence/{fname}"] = sb.save(sup_dir / fname)

    return recs, fin_metrics


def generate_flagship_contractors_and_expected(
    root_dir: Path,
    tender_records: dict[str, Any],
    employer_items: list[dict[str, Any]],
) -> dict[str, Any]:
    """Generate all 5 contractor folders and write all 7 expected ground-truth JSON files."""
    contractors_dir = root_dir / "contractors"
    expected_dir = root_dir / "expected"
    expected_dir.mkdir(parents=True, exist_ok=True)

    ctr_records: dict[str, Any] = {}
    fin_summary: list[dict[str, Any]] = []
    for prof in CONTRACTOR_PROFILES:
        recs, fin_metrics = _write_contractor_package(
            contractors_dir / prof["folder"], prof, employer_items
        )
        ctr_records[prof["folder"]] = recs
        fin_summary.append(
            {
                "folder": prof["folder"],
                "name": prof["name"],
                "target_quote": str(prof["target_quote"]),
                **fin_metrics,
                "bid_capacity_A": str(prof["bid_cap_A"]),
                "bid_capacity_B": str(prof["bid_cap_B"]) if prof["bid_cap_B"] is not None else None,
                "computed_bid_capacity": (
                    str(_compute_bid_capacity(prof["bid_cap_A"], prof["bid_cap_B"]))
                    if prof["bid_cap_B"] is not None
                    else None
                ),
            }
        )

    # Leveled commercial ranking (note: tax-leveled totals)
    ranked_leveled = sorted(fin_summary, key=lambda x: Decimal(x["tax_leveled_total"]))
    for rank_idx, row in enumerate(ranked_leveled, start=1):
        row["leveled_commercial_rank"] = rank_idx

    # Write expected/ JSON ground truths
    (expected_dir / "tender_expected.json").write_text(
        json.dumps(
            {
                "synthetic_banner": SYNTHETIC_BANNER,
                "tender_ref": TENDER_REF,
                "project_name": PROJECT_NAME,
                "authority": AUTHORITY_NAME,
                "estimated_budget_inr": str(ESTIMATED_BUDGET),
                "duration_months": PROJECT_DURATION_MONTHS,
                "evaluation_reference_date": EVAL_REFERENCE_DATE,
                "expected_conflicts": [
                    {
                        "field_name": "submission_deadline",
                        "nit_value": "25-05-2026 at 17:00",
                        "corrigendum_value": "02-06-2026 at 17:00",
                        "expected_resolution": "02-06-2026 at 17:00 (Corrigendum-01 supersedes)",
                    },
                    {
                        "field_name": "estimated_cost",
                        "nit_value": "Rs. 120,00,00,000/-",
                        "corrigendum_value": "Rs. 122,50,00,000/-",
                        "expected_resolution": "Resolve to Rs. 120,00,00,000/- (Employer BOQ baseline)",
                    },
                ],
                "expected_formula": "Available Bid Capacity = (A * N * 2 - B), N = 2.0 years",
                "expected_pricing_rules": [
                    "deemed_included_blank_rate",
                    "words_govern",
                    "unit_rate_governs",
                ],
                "expected_equipment_count": len(EQUIPMENT_REQUIREMENTS),
                "expected_personnel_count": len(PERSONNEL_REQUIREMENTS),
                "expected_boq_item_count": len(employer_items),
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    (expected_dir / "financial_ground_truth.json").write_text(
        json.dumps(
            {
                "synthetic_banner": SYNTHETIC_BANNER,
                "employer_budget_inr": str(ESTIMATED_BUDGET),
                "contractors": fin_summary,
                "note": (
                    "B quotes lowest unadjusted total (INR 104.80 Cr) ONLY because MGPS & STP are excluded "
                    "and arithmetic errors shift -55L; D quotes INR 114.20 Cr exclusive of GST which levels "
                    "to INR 134.756 Cr (+12.30%). A (INR 118.40 Cr) is the true responsive commercial L1."
                ),
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    (expected_dir / "technical_compliance_matrix.json").write_text(
        json.dumps(
            {
                "synthetic_banner": SYNTHETIC_BANNER,
                "disciplines": [
                    "Structural Concrete Grade (M30)",
                    "Reinforcement Steel (Fe500D)",
                    "Fire-Rated Doors (120 min)",
                    "OT Filtration (HEPA H14)",
                    "MGPS Medical Copper (HTM 02-01)",
                    "Hospital STP (120 KLD MBBR)",
                    "Duration (<= 24 Months)",
                ],
                "contractors": {
                    "A_vertex_infraworks": {"status": "Meets Requirement", "flags": []},
                    "B_apexbuild_engineering": {
                        "status": "Deviation",
                        "flags": [
                            "M25 < M30",
                            "Fe500 != Fe500D",
                            "60m < 120m door",
                            "HEPA H13 < H14",
                            "MGPS Excluded",
                            "STP Excluded",
                        ],
                    },
                    "C_meridian_construction": {
                        "status": "Meets Requirement",
                        "flags": ["M35 exceeds M30", "20m faster delivery"],
                    },
                    "D_terraspan_projects": {
                        "status": "Deviation",
                        "flags": [
                            "BIM excluded",
                            "50% lead doors only (Partial)",
                            "28m > 24m timeline",
                        ],
                    },
                    "E_crestline_infrastructure": {
                        "status": "Insufficient Evidence",
                        "flags": ["M25/M30 ambiguous", "H13/H14 ambiguous"],
                    },
                },
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    (expected_dir / "eligibility_matrix.json").write_text(
        json.dumps(
            {
                "synthetic_banner": SYNTHETIC_BANNER,
                "thresholds": {
                    "min_turnover_inr": str(MIN_ANNUAL_TURNOVER),
                    "min_fin_resources_inr": str(MIN_FINANCIAL_RESOURCES),
                    "similar_work_option_a": "2 works >= INR 48 Cr within 5 yrs of 2026-06-15",
                    "similar_work_option_b": "1 work >= INR 96 Cr within 5 yrs of 2026-06-15",
                    "bid_capacity_formula": "A * 2.0 * 2 - B >= Quoted Bid",
                },
                "contractors": {
                    "A_vertex_infraworks": {
                        "turnover": "Supported",
                        "fin_resources": "Supported",
                        "experience": "Supported (Option B: INR 108.5 Cr in 2024)",
                        "bid_capacity": "Supported (INR 780 Cr >= 118.4 Cr)",
                        "equipment": "Supported",
                        "personnel": "Supported",
                        "missing_documents": [],
                    },
                    "B_apexbuild_engineering": {
                        "turnover": "Not Supported (INR 92 Cr < 180 Cr)",
                        "fin_resources": "Not Supported (INR 19 Cr < 24 Cr)",
                        "experience": "Not Supported (max INR 35 Cr)",
                        "bid_capacity": "Not Supported (INR 95 Cr < 104.8 Cr)",
                        "equipment": "Not Supported (aged > max age)",
                        "personnel": "Not Supported (underqualified)",
                        "missing_documents": ["ISO_9001_14001_45001.pdf"],
                    },
                    "C_meridian_construction": {
                        "turnover": "Supported",
                        "fin_resources": "Supported",
                        "experience": "Supported (Option A: INR 72 Cr & 68 Cr)",
                        "bid_capacity": "Supported (INR 980 Cr >= 127.6 Cr)",
                        "equipment": "Supported",
                        "personnel": "Supported (qualified via alternative degrees)",
                        "missing_documents": [],
                    },
                    "D_terraspan_projects": {
                        "turnover": "Supported",
                        "fin_resources": "Not Supported (INR 16 Cr < 24 Cr)",
                        "experience": "Not Supported (INR 102 Cr completed 2017 > 5-yr cutoff)",
                        "bid_capacity": "Supported (INR 380 Cr >= 114.2 Cr)",
                        "equipment": "Not Supported (tower crane & batching plant aged)",
                        "personnel": "Unknown (Safety Officer consent unsigned)",
                        "missing_documents": ["Site_Safety_Management_Plan.pdf"],
                    },
                    "E_crestline_infrastructure": {
                        "turnover": "Unknown (FY24-25 pending)",
                        "fin_resources": "Supported",
                        "experience": "Unknown (INR 98 Cr claimed but Completion Certificate absent)",
                        "bid_capacity": "Unknown (B missing)",
                        "equipment": "Unknown (calibration log missing)",
                        "personnel": "Unknown",
                        "missing_documents": ["Experience_Completion_Certificate.pdf"],
                    },
                },
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    (expected_dir / "risk_register_expected.json").write_text(
        json.dumps(
            {
                "synthetic_banner": SYNTHETIC_BANNER,
                "high_risk_findings": [
                    {
                        "contractor": "B_apexbuild_engineering",
                        "category": "scope_exclusion",
                        "summary": "MGPS & STP excluded + M25/Fe500/60m/H13 deviations + failed bid capacity",
                    },
                    {
                        "contractor": "D_terraspan_projects",
                        "category": "financial_and_schedule",
                        "summary": "18% GST excluded (+INR 20.56 Cr hidden impact), 28m timeline, expired 2017 experience",
                    },
                    {
                        "contractor": "E_crestline_infrastructure",
                        "category": "missing_evidence_and_boq",
                        "summary": "Missing completion cert, missing FY24-25 turnover, missing B input, blank BOQ rates",
                    },
                ],
                "medium_risk_findings": [
                    {
                        "contractor": "C_meridian_construction",
                        "category": "commercial_deviation",
                        "summary": "Requests 15% mobilization advance vs 10% cap; +6.33% above budget",
                    },
                ],
                "advisory_only_notice": "No automatic contract award. Human committee decision required.",
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    (expected_dir / "boq_expected.json").write_text(
        json.dumps(
            {
                "synthetic_banner": SYNTHETIC_BANNER,
                "employer_item_count": len(employer_items),
                "employer_total_inr": str(ESTIMATED_BUDGET),
                "special_test_items": {
                    "B_excluded_zero_items": ["7.1..7.6 (MGPS)", "10.1..10.6 (STP)"],
                    "B_arithmetic_error_items": ["1.2", "5.8", "8.4"],
                    "E_blank_rate_items": ["1.18", "4.11", "6.12"],
                    "E_explicit_zero_items": ["2.16", "9.8"],
                },
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    (expected_dir / "evidence_manifest.json").write_text(
        json.dumps(
            {
                "synthetic_banner": SYNTHETIC_BANNER,
                "tender_anchors": tender_records,
                "contractor_anchors": ctr_records,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    return {"contractors": ctr_records, "financial_summary": fin_summary}
