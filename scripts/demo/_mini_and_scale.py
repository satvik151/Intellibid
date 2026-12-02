"""Generate the compact Live Mini demo (fast live Ollama demo) and Scale-25 fixture."""

from __future__ import annotations

import csv
import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from scripts.demo._catalog import SYNTHETIC_BANNER
from scripts.demo._doc_builders import CONTENT_WIDTH, PdfStoryBuilder, build_xlsx_workbook

MINI_AUTHORITY = "MHDCC — Mini Live Demo Division (Synthetic)"
MINI_REF = "DEMO-MINI-2026-001"
MINI_PROJECT = "Synthetic Diagnostic Annex Block (Live Quick Demo)"
MINI_BUDGET = Decimal("100000000.00")  # INR 10.00 Cr

MINI_BOQ_ITEMS = [
    (
        "SEC-1",
        "Earthwork & RCC Structure",
        "1.1",
        "CIV-101",
        "Mass excavation in hard murum & soil up to 3.5m depth",
        "cum",
        Decimal("4000"),
        Decimal("500.00"),
    ),
    (
        "SEC-1",
        "Earthwork & RCC Structure",
        "1.2",
        "CIV-102",
        "PCC M15 100mm levelling course under raft footing",
        "cum",
        Decimal("500"),
        Decimal("5200.00"),
    ),
    (
        "SEC-1",
        "Earthwork & RCC Structure",
        "1.3",
        "CIV-103",
        "RCC Grade M30 design mix in raft, columns & slabs (IS 456)",
        "cum",
        Decimal("2000"),
        Decimal("8500.00"),
    ),
    (
        "SEC-1",
        "Earthwork & RCC Structure",
        "1.4",
        "CIV-104",
        "Supply & bending Fe500D ductile TMT reinforcement steel (IS 1786)",
        "MT",
        Decimal("300"),
        Decimal("72000.00"),
    ),
    (
        "SEC-2",
        "Masonry, Fire Doors & Finishes",
        "2.1",
        "FIN-201",
        "200mm AAC block masonry in polymer thin-bed mortar",
        "sqm",
        Decimal("5000"),
        Decimal("1400.00"),
    ),
    (
        "SEC-2",
        "Masonry, Fire Doors & Finishes",
        "2.2",
        "FIN-202",
        "120 Minutes fire-rated double-leaf hospital steel doors (IS 3614)",
        "sqm",
        Decimal("250"),
        Decimal("16000.00"),
    ),
    (
        "SEC-2",
        "Masonry, Fire Doors & Finishes",
        "2.3",
        "FIN-203",
        "Antistatic 2mm conductive vinyl flooring for ICU/OT zones",
        "sqm",
        Decimal("1500"),
        Decimal("3000.00"),
    ),
    (
        "SEC-2",
        "Masonry, Fire Doors & Finishes",
        "2.4",
        "FIN-204",
        "Hospital acoustic gypsum ceiling & low-VOC washable finish",
        "sqm",
        Decimal("4000"),
        Decimal("1500.00"),
    ),
    (
        "SEC-3",
        "Hospital HVAC & Life Safety",
        "3.1",
        "MEP-301",
        "Water-cooled screw chiller 200 TR with primary/secondary pumps",
        "LS",
        Decimal("1"),
        Decimal("11500000.00"),
    ),
    (
        "SEC-3",
        "Hospital HVAC & Life Safety",
        "3.2",
        "MEP-302",
        "Double-skin laminar OT AHU with HEPA H14 (99.995% @ 0.3 um)",
        "Nos",
        Decimal("2"),
        Decimal("4500000.00"),
    ),
    (
        "SEC-3",
        "Hospital HVAC & Life Safety",
        "3.3",
        "MEP-303",
        "Addressable fire detection, wet riser & sprinkler loop",
        "LS",
        Decimal("1"),
        Decimal("7500000.00"),
    ),
    (
        "SEC-3",
        "Hospital HVAC & Life Safety",
        "3.4",
        "MEP-304",
        "Modular copper Medical Gas Pipeline manifold & wall outlets",
        "LS",
        Decimal("1"),
        ("7300000.00"),
    ),
]


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def generate_live_mini_dataset(mini_dir: Path) -> dict[str, Any]:
    """Build the 6-page tender, 12-item BOQ, 2 contractors, and ``expected/mini_expected.json``."""
    mini_dir.mkdir(parents=True, exist_ok=True)
    tender_dir = mini_dir / "tender"
    expected_dir = mini_dir / "expected"
    expected_dir.mkdir(parents=True, exist_ok=True)

    # Normalize mini items exact decimal totals (100,000,000.00)
    items: list[dict[str, Any]] = []
    running = Decimal("0.00")
    for sec, stitle, ino, code, desc, unit, qty, rate in MINI_BOQ_ITEMS:
        r_dec = Decimal(str(rate))
        amt = _q2(qty * r_dec)
        running += amt
        items.append(
            {
                "section_code": sec,
                "section_title": stitle,
                "item_number": ino,
                "code": code,
                "description": desc,
                "unit": unit,
                "quantity": qty,
                "rate": r_dec,
                "amount": amt,
            }
        )
    if running != MINI_BUDGET:
        delta = MINI_BUDGET - running
        items[-1]["rate"] = _q2(items[-1]["rate"] + delta)
        items[-1]["amount"] = _q2(items[-1]["quantity"] * items[-1]["rate"])

    # 6-page Tender Document covering every rule cleanly
    pdf = PdfStoryBuilder(
        doc_title="Live Mini Construction Tender (6 Pages)",
        authority=MINI_AUTHORITY,
        tender_ref=MINI_REF,
        synthetic_banner=SYNTHETIC_BANNER,
    )
    pdf.add_cover_block(
        title="LIVE MINI CONSTRUCTION TENDER — SYNTHETIC DIAGNOSTIC BLOCK",
        subtitle=f"{MINI_PROJECT} — {MINI_REF}",
        metadata_rows=[
            ("Tender Reference", MINI_REF),
            ("Estimated Cost (NIT)", "Rs. 10,00,00,000/- (INR 10.00 Crores incl. 18% GST)"),
            ("Completion Period", "24 Months (N = 24/12 = 2.0 Years)"),
            ("Submission of Bids Deadline", "25-05-2026 at 17:00"),
            ("Evaluation Reference Date", "2026-06-15"),
        ],
    )
    pdf.add_heading("1. Two-Stage Evaluation & Conflict Notice", level=2)
    pdf.add_bullets(
        [
            '"Technical Bid" shall be opened first; Financial Bids opened only for technically responsive bidders.',
            "Addendum Notice: Submission of bids deadline revised from 25-05-2026 to 02-06-2026 at 17:00.",
            "Estimated Cost Cross-Note: Revised estimate Rs. 10,40,00,000/- noted vs BOQ total Rs. 10,00,00,000/-.",
        ]
    )

    pdf._new_page()
    pdf.add_heading("2. Eligibility & Bid Capacity Formula (ITB 4)", level=2)
    pdf.add_paragraph(
        "Option A: At least 2 completed hospital/institutional works >= INR 4,00,00,000 (INR 4 Cr) OR "
        "Option B: 1 work >= INR 8,00,00,000 (INR 8 Cr) within 5 years prior to 2026-06-15.\n"
        "Annual Turnover >= INR 15,00,00,000 (INR 15 Cr); Financial Solvency >= INR 2,00,00,000 (INR 2 Cr).\n"
        "Available Bid Capacity = (A * N * 2 - B) where N = 24/12 = 2.0 years.\n"
        "ITB 6.2 Deemed Included: Where no rate or price is entered against any item, it will not be paid "
        "separately and is deemed covered. Unit rate as quoted will govern arithmetic discrepancies."
    )

    pdf._new_page()
    pdf.add_heading("3. Mandatory Technical Specifications", level=2)
    pdf.add_table(
        headers=["Subsystem", "Minimum Spec", "Standard"],
        rows=[
            ["Structural RCC", "Minimum M30 Grade (>= 30 MPa)", "IS 456:2000"],
            ["Reinforcement Steel", "Fe500D ductile TMT rebar", "IS 1786"],
            ["Fire Escape Doors", "120 Minutes fire rating", "IS 3614"],
            ["OT Air Filtration", "HEPA H14 (99.995% @ 0.3 micron)", "ISO 14644-1"],
        ],
        col_widths=[140.0, 240.0, CONTENT_WIDTH - 380.0],
    )

    pdf._new_page()
    pdf.add_heading("Annexure-I: Key Plant & Equipment (Mini Schedule)", level=2)
    pdf.add_table(
        headers=["Sl.", "Type of Equipment", "Minimum Capacity", "Max Age", "Qty"],
        rows=[
            [
                "1",
                "Automated Concrete Batching Plant",
                "Minimum Capacity - 30 cum/hr",
                "5",
                "1 No.",
            ],
            ["2", "Tower Crane", "Minimum Capacity - 8 MT @ 45m", "6", "1 No."],
            ["3", "Concrete Pump", "Minimum Capacity - 45 cum/hr", "5", "1 No."],
        ],
        col_widths=[28.0, 150.0, 175.0, 62.0, CONTENT_WIDTH - 415.0],
    )

    pdf._new_page()
    pdf.add_heading("Annexure-II: Key Personnel Requirements", level=2)
    pdf.add_table(
        headers=["Sl.", "Designation", "Qualification (Primary or Alternative)", "Min Exp", "Qty"],
        rows=[
            ["1", "Project Manager", "B.E./B.Tech Civil or M.Tech Structural", "10", "1 No."],
            [
                "2",
                "Hospital MEP Lead",
                "B.E./B.Tech Mechanical or Electrical Engineering",
                "8",
                "1 No.",
            ],
        ],
        col_widths=[28.0, 125.0, 220.0, 62.0, CONTENT_WIDTH - 435.0],
    )

    pdf._new_page()
    pdf.add_heading("Section 5: Statutory & Documentary Submissions", level=2)
    pdf.add_paragraph(
        "Mandatory attachments: EMD Guarantee, GST Registration, ISO 9001 Certificate, and "
        "Employer Completion Certificates. Incomplete bids without ISO or HVAC/MEP pricing face "
        "technical responsiveness flags and commercial normalization."
    )
    pdf_meta = pdf.save(tender_dir / "01_mini_tender_document.pdf")

    # 12-item Mini BOQ XLSX
    boq_rows: list[dict[str, Any]] = []
    cur_sec = None
    for it in items:
        if (it["section_code"], it["section_title"]) != cur_sec:
            cur_sec = (it["section_code"], it["section_title"])
            boq_rows.append(
                {
                    "kind": "section",
                    "values": [it["section_code"], "", it["section_title"], "", None, None, None],
                }
            )
        boq_rows.append(
            {
                "kind": "data",
                "values": [
                    it["item_number"],
                    it["code"],
                    it["description"],
                    it["unit"],
                    float(it["quantity"]),
                    float(it["rate"]),
                    float(it["amount"]),
                ],
            }
        )
    boq_rows.append(
        {
            "kind": "total",
            "values": [
                "TOTAL",
                "",
                "TOTAL MINI EMPLOYER ESTIMATE (INCL. 18% GST)",
                "",
                None,
                None,
                float(MINI_BUDGET),
            ],
        }
    )
    build_xlsx_workbook(
        tender_dir / "02_mini_boq.xlsx",
        [
            {
                "name": "BOQ",
                "banner": SYNTHETIC_BANNER,
                "headers": [
                    "Item No.",
                    "Item Code",
                    "Description",
                    "Unit",
                    "Quantity",
                    "Estimated Rate (INR)",
                    "Estimated Amount (INR)",
                ],
                "col_widths": [12, 14, 56, 10, 12, 20, 22],
                "qty_cols": [5],
                "currency_cols": [6, 7],
                "rows": boq_rows,
            }
        ],
    )

    # 2 Contractors for live mini
    mini_contractors = [
        {
            "folder": "M1_primebuild",
            "name": "PrimeBuild Healthcare Civil (Synthetic)",
            "target": Decimal("98500000.00"),
            "duration": 22,
            "include_iso": True,
            "excluded_sec3": False,
        },
        {
            "folder": "M2_valuecraft",
            "name": "ValueCraft Turnkey Contractors (Synthetic)",
            "target": Decimal("89000000.00"),
            "duration": 28,
            "include_iso": False,
            "excluded_sec3": True,
        },
    ]

    for mc in mini_contractors:
        cdir = mini_dir / "contractors" / mc["folder"]
        cdir.mkdir(parents=True, exist_ok=True)
        # Build BOQ
        excluded_nos = {"3.1", "3.2", "3.3", "3.4"} if mc["excluded_sec3"] else set()
        base_sum = sum(
            (it["amount"] for it in items if it["item_number"] not in excluded_nos), Decimal("0.00")
        )
        ratio = mc["target"] / base_sum
        c_rows: list[dict[str, Any]] = []
        running_sum = Decimal("0.00")
        computed_items: list[dict[str, Any]] = []
        for it in items:
            ino = it["item_number"]
            if ino in excluded_nos:
                r_dec = Decimal("0.00")
                amt_dec = Decimal("0.00")
            else:
                r_dec = _q2(it["rate"] * ratio)
                amt_dec = _q2(it["quantity"] * r_dec)
            running_sum += amt_dec
            computed_items.append({"it": it, "rate": r_dec, "amt": amt_dec})
        # Reconcile target exactly on last priced qty=1 or last item
        diff = mc["target"] - running_sum
        if diff != Decimal("0.00"):
            for ci in reversed(computed_items):
                if ci["it"]["item_number"] not in excluded_nos and ci["it"]["quantity"] == Decimal(
                    "1"
                ):
                    ci["rate"] = _q2(ci["rate"] + diff)
                    ci["amt"] = ci["rate"]
                    break
            else:
                ci = next(
                    ci
                    for ci in reversed(computed_items)
                    if ci["it"]["item_number"] not in excluded_nos
                )
                q = ci["it"]["quantity"]
                ci["rate"] = _q2((ci["amt"] + diff) / q)
                ci["amt"] = _q2(q * ci["rate"])
        # Inject arithmetic discrepancy on M2 item 1.4 (-500,000)
        for ci in computed_items:
            it = ci["it"]
            stated_amt = ci["amt"]
            if mc["folder"] == "M2_valuecraft" and it["item_number"] == "1.4":
                stated_amt = _q2(ci["amt"] - Decimal("500000.00"))
            c_rows.append(
                {
                    "kind": "data",
                    "values": [
                        it["item_number"],
                        it["code"],
                        it["description"],
                        it["unit"],
                        float(it["quantity"]),
                        float(ci["rate"]),
                        float(stated_amt),
                    ],
                }
            )
        stated_sum = sum(Decimal(str(r["values"][6])) for r in c_rows)
        c_rows.append(
            {
                "kind": "total",
                "values": [
                    "TOTAL",
                    "",
                    f"QUOTED BID — {mc['name']}",
                    "",
                    None,
                    None,
                    float(stated_sum),
                ],
            }
        )
        build_xlsx_workbook(
            cdir / "01_priced_boq.xlsx",
            [
                {
                    "name": "BOQ",
                    "banner": SYNTHETIC_BANNER,
                    "headers": [
                        "Item No.",
                        "Item Code",
                        "Description",
                        "Unit",
                        "Quantity",
                        "Quoted Rate (INR)",
                        "Quoted Amount (INR)",
                    ],
                    "col_widths": [12, 14, 56, 10, 12, 20, 22],
                    "qty_cols": [5],
                    "currency_cols": [6, 7],
                    "rows": c_rows,
                }
            ],
        )

        # Narrative Bid PDF
        cpdf = PdfStoryBuilder(
            doc_title=f"Mini Bid Proposal — {mc['name']}",
            authority=mc["name"],
            tender_ref=MINI_REF,
            synthetic_banner=SYNTHETIC_BANNER,
        )
        cpdf.add_cover_block(
            title=f"CONTRACTOR SUBMISSION — {mc['name']}",
            subtitle=MINI_PROJECT,
            metadata_rows=[
                ("Bidder", mc["name"]),
                ("Quoted Amount", f"INR {stated_sum:,.2f} (Inclusive of 18% GST)"),
                ("Duration", f"{mc['duration']} Months"),
            ],
        )
        if mc["folder"] == "M1_primebuild":
            cpdf.add_paragraph(
                "Technical & Commercial Offer: Full compliance with M30 structural concrete, Fe500D rebar, "
                "120 minutes fire-rated doors, HEPA H14 OT AHU, and copper MGPS scope. Audited turnover "
                "INR 24.50 Cr >= 15 Cr; liquid solvency INR 4.20 Cr >= 2 Cr; Available Bid Capacity "
                "(A = 22 Cr, N = 2.0, B = 8 Cr) = INR 80.00 Cr. Completed 1 Hospital Block INR 9.20 Cr in 2024."
            )
            cpdf.add_paragraph("ISO 9001:2015 Certificate Attached (SYN-ISO-M1-001).")
        else:
            cpdf.add_paragraph(
                "EXCLUSION NOTICE: Hospital HVAC, Chiller, OT HEPA AHU & MGPS (Section 3.1 to 3.4) are EXCLUDED "
                "from our quoted lump sum.\n"
                "TECHNICAL OFFER: M25 concrete offered for super-structure slabs instead of M30; Fe500 rebar offered "
                "instead of Fe500D; 60 minutes fire doors offered instead of 120 minutes.\n"
                "FINANCIAL & SCHEDULE: Peak turnover INR 11.20 Cr (< 15 Cr); liquid credit INR 1.40 Cr (< 2 Cr); "
                "Available Bid Capacity (A = 8 Cr, B = 24 Cr -> INR 8 Cr < 8.9 Cr); Timeline 28 months (> 24 months)."
            )
        cpdf.save(cdir / "02_technical_and_commercial_bid.pdf")

        if mc["include_iso"]:
            ipdf = PdfStoryBuilder(
                doc_title="ISO Certificate",
                authority=mc["name"],
                tender_ref=MINI_REF,
                synthetic_banner=SYNTHETIC_BANNER,
            )
            ipdf.add_cover_block(
                "ISO 9001:2015 QUALITY CERTIFICATE",
                mc["name"],
                [("Status", "Valid Synthetic Fixture")],
            )
            ipdf.save(cdir / "03_iso_certificate.pdf")

    (expected_dir / "mini_expected.json").write_text(
        json.dumps(
            {
                "synthetic_banner": SYNTHETIC_BANNER,
                "tender_ref": MINI_REF,
                "boq_item_count": len(items),
                "employer_budget_inr": str(MINI_BUDGET),
                "contractors": {
                    "M1_primebuild": {
                        "quoted": "98500000.00",
                        "status": "Compliant / Responsive L1",
                        "duration": 22,
                    },
                    "M2_valuecraft": {
                        "quoted_stated": "88500000.00",
                        "computed_true": "89000000.00",
                        "arithmetic_error_item": "1.4 (-500,000.00)",
                        "status": "Excluded Scope & Spec Deviation (M25, Fe500, 60m, Missing ISO, Timeline 28m)",
                    },
                },
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (mini_dir / "README.md").write_text(
        f"# Live Mini Synthetic Demo (`data/demo/live_mini/`)\n\n"
        f"**{SYNTHETIC_BANNER}**\n\n"
        "Compact 6-page tender + 12-item BOQ (INR 10.00 Cr) + 2 contractors designed for quick "
        "real-time live Ollama (`qwen3:4b`) ingestion, conflict resolution, and evaluation (< 2 minutes).\n",
        encoding="utf-8",
    )
    (mini_dir / "manifest.json").write_text(
        json.dumps(
            {
                "synthetic_banner": SYNTHETIC_BANNER,
                "dataset": "live_mini",
                "tender_pages": pdf_meta["pages"],
                "boq_items": len(items),
                "contractors": ["M1_primebuild", "M2_valuecraft"],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return {"pages": pdf_meta["pages"], "boq_items": len(items)}


def generate_scale_25_dataset(scale_dir: Path) -> dict[str, Any]:
    """Generate the 25-contractor controlled orchestration & scale fixture."""
    scale_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    tiers = ["Compliant", "Partial", "Excluded", "Unclear", "Deviation"]
    for i in range(1, 26):
        tier = tiers[(i - 1) % len(tiers)]
        pct = Decimal("95.00") + Decimal(str((i * 17) % 19))
        quoted = _q2(Decimal("1200000000.00") * pct / Decimal("100"))
        rows.append(
            {
                "contractor_id": f"SCALE-{i:02d}",
                "contractor_name": f"Scale Builder {i:02d} Infra (Synthetic)",
                "compliance_tier": tier,
                "quoted_amount_inr": str(quoted),
                "gst_inclusive": i % 4 != 0,
                "proposed_duration_months": 22 + (i % 7),
                "has_arithmetic_error": i in {4, 11, 19},
                "missing_doc": "ISO_9001.pdf" if i % 5 == 0 else None,
            }
        )

    csv_path = scale_dir / "scale_25_contractors.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    (scale_dir / "scale_25_summary.json").write_text(
        json.dumps(
            {
                "synthetic_banner": SYNTHETIC_BANNER,
                "contractor_count": 25,
                "note": "Controlled 25-contractor scale/orchestration fixture; not run against 25 live Ollama calls.",
                "contractors": rows,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (scale_dir / "README.md").write_text(
        f"# Controlled 25-Contractor Scale Dataset (`data/demo/scale_25/`)\n\n"
        f"**{SYNTHETIC_BANNER}**\n\n"
        "Deterministic 25-contractor schema/orchestration dataset for verifying batch scaling, ranking, "
        "anomaly flags, and checkpoint recovery without invoking 25 live Ollama runs.\n",
        encoding="utf-8",
    )
    (scale_dir / "manifest.json").write_text(
        json.dumps({"synthetic_banner": SYNTHETIC_BANNER, "contractor_count": 25}, indent=2),
        encoding="utf-8",
    )
    return {"contractor_count": 25}
