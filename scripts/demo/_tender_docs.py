"""Generate the 9 authentic flagship synthetic tender documents."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Any

from scripts.demo._catalog import (
    AUTHORITY_NAME,
    BID_SUBMISSION_DEADLINE,
    CORRIGENDUM_SUBMISSION_DEADLINE,
    EMD_AMOUNT,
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
    build_employer_items,
)
from scripts.demo._doc_builders import CONTENT_WIDTH, PdfStoryBuilder, build_xlsx_workbook


def _fmt_inr(amount: Decimal) -> str:
    return f"INR {amount:,.2f}"


def generate_flagship_tender_docs(
    tender_dir: Path, employer_items: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Generate tender files 01..09 under ``tender_dir`` and return recorded anchors & cell refs."""
    tender_dir.mkdir(parents=True, exist_ok=True)
    items = employer_items or build_employer_items()
    records: dict[str, Any] = {}

    # 1. Notice Inviting Tender
    nit = PdfStoryBuilder(
        doc_title="01 - Notice Inviting Tender (NIT)",
        authority=AUTHORITY_NAME,
        tender_ref=TENDER_REF,
        synthetic_banner=SYNTHETIC_BANNER,
    )
    nit.add_cover_block(
        title="NOTICE INVITING TENDER (E-PROCUREMENT — ITEM RATE)",
        subtitle=PROJECT_NAME,
        metadata_rows=[
            ("Notice / Tender Reference", TENDER_REF),
            ("Procuring Authority", AUTHORITY_NAME),
            ("Project Title", PROJECT_NAME),
            ("Approximate Value of Work", "Rs. 120,00,00,000/- (INR 120.00 Crores incl. 18% GST)"),
            ("Earnest Money Deposit (EMD)", "Rs. 1,20,00,000/- (INR 1.20 Crores)"),
            ("Completion Period", f"{PROJECT_DURATION_MONTHS} Months (2.0 Years)"),
            ("Submission of Bids Deadline", f"{BID_SUBMISSION_DEADLINE} (NIT Original Schedule)"),
            ("Opening of Technical Bid", "16-07-2026 at 11:30 AM"),
            ("Evaluation Methodology", "Two-Envelope System (Technical First, Financial Next)"),
        ],
    )
    nit.add_heading("1. Invitation for Bids", level=2, anchor_id="nit_invitation")
    nit.add_paragraph(
        f"{AUTHORITY_NAME} invites online percentage/item-rate two-bid tenders from experienced "
        f"Class-I civil and hospital MEP contractors for {PROJECT_NAME}. The scope comprises "
        "RCC substructure and superstructure, masonry, high-grade hospital finishes, medical "
        "gas pipeline systems (MGPS), modular operation theatres with ISO Class 5/7 HEPA AHU "
        "HVAC, fire detection and suppression, 11 kV / 1000 kVA substation and DG backup, "
        "hospital lifts, plumbing, BMS/ELV, and a 120 KLD MBBR sewage treatment plant.",
        anchor_id="nit_scope",
    )
    nit.add_heading("2. Critical Dates & Two-Stage Opening Rule", level=2, anchor_id="nit_dates")
    nit.add_bullets(
        [
            "Pre-Bid Conference: 05-05-2026 at 11:00 AM (MHDCC Board Room, Pune).",
            f"Submission of Bids Closing Date: {BID_SUBMISSION_DEADLINE}.",
            (
                '"Technical Bid" shall be opened first on 26-05-2026 at 11:30 AM; Financial Bid '
                "shall only be opened for technically responsive bidders."
            ),
            "Bid Validity Period: 120 Days from the date of bid opening.",
        ],
        anchor_id="nit_stage_rule",
    )
    nit.add_heading(
        "3. Key Eligibility & Financial Thresholds Summary", level=2, anchor_id="nit_summary"
    )
    nit.add_table(
        headers=["Criterion", "Prescribed Threshold", "Reference Clause"],
        rows=[
            ["Estimated Cost (NIT Value)", "Rs. 120,00,00,000/- (INR 120.00 Cr)", "NIT Clause 2.1"],
            [
                "Peak Annual Turnover (Last 5 FYs)",
                _fmt_inr(MIN_ANNUAL_TURNOVER) + " (INR 180 Cr)",
                "ITB 4.2(a)",
            ],
            [
                "Financial Resources / Credit Line",
                _fmt_inr(MIN_FINANCIAL_RESOURCES) + " (INR 24 Cr)",
                "ITB 4.2(b)",
            ],
            [
                "Assessed Available Bid Capacity",
                "(A * N * 2 - B) >= Quoted Bid, N = 2.0 yrs",
                "ITB 4.4",
            ],
            [
                "Similar Hospital / Institutional Work",
                "Option A: 2 >= INR 48 Cr OR Option B: 1 >= INR 96 Cr",
                "ITB 4.1",
            ],
            ["Evaluation Reference Cutoff Date", EVAL_REFERENCE_DATE, "ITB 4.1(c)"],
        ],
        col_widths=[170.0, 225.0, CONTENT_WIDTH - 395.0],
        anchor_id="nit_thresholds_table",
    )
    nit.add_heading("4. Document Precedence & Disclaimer", level=2)
    nit.add_paragraph(
        "In case of conflict between Notice Inviting Tender notices and duly published addenda or "
        "corrigenda, the Procurement Evaluation Committee shall record explicit conflict resolution "
        "prior to financial stage unlocking. All contractor submissions must strictly conform to "
        "Item-Rate BOQ rules set out in Section 3 (ITB)."
    )
    records["01_notice_inviting_tender.pdf"] = nit.save(
        tender_dir / "01_notice_inviting_tender.pdf"
    )

    # 2. Standard Bidding Document (~28-30 pages)
    sbd = PdfStoryBuilder(
        doc_title="02 - Standard Bidding Document (SBD)",
        authority=AUTHORITY_NAME,
        tender_ref=TENDER_REF,
        synthetic_banner=SYNTHETIC_BANNER,
    )
    sbd.add_cover_block(
        title="STANDARD BIDDING DOCUMENT (EPC / ITEM-RATE HOSPITAL WORKS)",
        subtitle=f"{PROJECT_NAME} — Contract Ref: {TENDER_REF}",
        metadata_rows=[
            ("Tender Authority", AUTHORITY_NAME),
            (
                "Document Part",
                "Sections 1 to 7 (ITB, Qualification, BOQ Rules, GCC, SCC, Appendix)",
            ),
            ("Estimated Project Outlay", "Rs. 120,00,00,000/- (INR 120.00 Cr, GST 18% inclusive)"),
            ("Stipulated Completion Time", f"{PROJECT_DURATION_MONTHS} Calendar Months"),
            ("Evaluation Cutoff Date", EVAL_REFERENCE_DATE),
        ],
    )
    sbd.add_heading("Section 1: Table of Contents", level=2)
    sbd.add_table(
        headers=["Section", "Title", "Scope Coverage"],
        rows=[
            [
                "Section 1",
                "Instructions to Bidders (ITB)",
                "Two-bid system, bid security, validity",
            ],
            [
                "Section 2",
                "Qualification & Eligibility Criteria",
                "Option A/B work history, turnover, bid capacity",
            ],
            [
                "Section 3",
                "BOQ Pricing & Evaluation Rules",
                "Deemed-included blank rates, arithmetic checks",
            ],
            [
                "Section 4",
                "General Conditions of Contract (GCC)",
                "Clauses 1 to 42 covering execution & QA/QC",
            ],
            [
                "Section 5",
                "Special Conditions of Contract (SCC)",
                "Clauses 1 to 20 hospital MEP & statutory rules",
            ],
            ["Section 6", "Appendix to ITB", "Contract data sheet & cross-referenced Annexures"],
        ],
        col_widths=[75.0, 195.0, CONTENT_WIDTH - 270.0],
    )

    sbd.add_heading(
        "Section 2: Qualification & Eligibility Criteria (ITB Clause 4)",
        level=2,
        anchor_id="sbd_eligibility",
    )
    sbd.add_paragraph(
        f"ITB 4.1 Similar Works Experience (5-Year Lookback from {EVAL_REFERENCE_DATE}): "
        "The bidder must have satisfactorily completed as prime contractor, within the last five (5) "
        f"years preceding the evaluation reference date {EVAL_REFERENCE_DATE} (i.e., completed on or "
        "after 15-06-2021), similar multi-storey hospital, medical college, or institutional healthcare "
        "building works meeting EITHER of the following conditional pathways:\n"
        "  • Option A: At least two (2) completed similar works each having a contract value of not less "
        "than INR 48,00,00,000 (INR 48.00 Crores, 40% of estimated cost); OR\n"
        "  • Option B: At least one (1) completed similar work having a contract value of not less than "
        "INR 96,00,00,000 (INR 96.00 Crores, 80% of estimated cost).\n"
        "Every claimed work must be supported by an employer-issued Completion Certificate clearly stating "
        "final executed value and actual completion date.",
        anchor_id="sbd_experience_clause",
    )
    sbd.add_paragraph(
        "ITB 4.2 Financial Standing:\n"
        f"  (a) Annual Turnover: Average or peak audited annual civil construction turnover of at least "
        f"{_fmt_inr(MIN_ANNUAL_TURNOVER)} (INR 180.00 Crores) during the last five financial years "
        "(FY 2020-21 to FY 2024-25 inclusive), certified by a Chartered Accountant with UDIN.\n"
        f"  (b) Liquid Assets / Solvency: Documentary availability of unencumbered liquid assets or bank "
        f"credit facilities of at least {_fmt_inr(MIN_FINANCIAL_RESOURCES)} (INR 24.00 Crores).",
        anchor_id="sbd_turnover_clause",
    )
    sbd.add_paragraph(
        "ITB 4.4 Assessed Available Bid Capacity: Bidders meeting minimum criteria shall additionally "
        "demonstrate sufficient available bid capacity calculated deterministically as:\n"
        "Available Bid Capacity = (A * N * 2 - B)\n"
        "where A = Maximum annual value of civil engineering works executed in any one financial year "
        "during the last 5 years; N = Prescribed completion period in years (24/12 = 2.0 years for this "
        "tender); B = Value of existing commitments and ongoing works to be completed during the next N years. "
        "Assessed Available Bid Capacity must equal or exceed the bidder's quoted bid amount.",
        anchor_id="sbd_bid_capacity_clause",
    )
    sbd.add_paragraph(
        "ITB 4.5 Technical Equipment & Personnel Cross-References: Bidders shall submit binding deployment "
        "undertakings fulfilling Annexure-I (Key Plant & Equipment Schedule, maximum permitted equipment age) "
        "and Annexure-II (Key Technical Personnel with prescribed academic degrees and hospital experience).",
        anchor_id="sbd_annex_crossref",
    )

    sbd.add_heading(
        "Section 3: Two-Stage Evaluation & BOQ Pricing Rules (ITB Clause 6)",
        level=2,
        anchor_id="sbd_pricing",
    )
    sbd.add_bullets(
        [
            '"Technical Bid" shall be opened first and evaluated for responsiveness; Financial Bids of only technically responsive bidders shall be unlocked.',
            "ITB 6.2 Deemed Included Rule: Where no rate or price is entered against any BOQ item in the bidder's priced schedule, that item will not be paid for separately and shall be deemed covered by other quoted rates in the BOQ.",
            "ITB 6.3 Arithmetic Checking: Unit rate as quoted will govern over line-item extended total errors; rate in words will govern where words differ from figures.",
            "ITB 6.4 GST Tax Leveling: All rates quoted in the Employer BOQ are inclusive of 18% GST. Bids submitted exclusive of GST shall be normalized upward by 18% GST solely for L1 commercial comparison.",
            f"ITB 6.5 Mobilization Advance Cap: Maximum 10% of accepted contract value against unconditional Bank Guarantee; EMD requirement is {_fmt_inr(EMD_AMOUNT)}.",
        ],
        anchor_id="sbd_boq_rules",
    )

    # Rich realistic GCC Clauses 1 to 42 (~16 pages natural flow)
    sbd.add_heading(
        "Section 4: General Conditions of Contract (GCC Clauses 1 to 42)",
        level=2,
        anchor_id="sbd_gcc",
    )
    gcc_clauses = [
        (
            "GCC 1. Definitions & Interpretations",
            "Employer means MHDCC (Synthetic). Engineer-in-Charge designates the Principal Project Director appointed for site administration and quality sign-off.",
        ),
        (
            "GCC 2. Priority of Contract Documents",
            "Priority follows Contract Agreement, Letter of Acceptance, Corrigenda/Addenda, Special Conditions (SCC), Technical Specifications, Priced BOQ, and GCC.",
        ),
        (
            "GCC 3. Performance Security & Retention",
            "Within 14 days of LOA, Contractor shall furnish Performance Security of 5% of Contract Price valid until 60 days beyond Defect Liability Period completion.",
        ),
        (
            "GCC 4. Site Possession & Phased Handover",
            "Site handover covers Phase A Diagnostic Block parcel upon signing; utility corridor clearances shall be coordinated with municipal authorities.",
        ),
        (
            "GCC 5. Programme & Baseline CPM Schedule",
            "Contractor shall submit an approved Primavera/MS Project baseline CPM schedule within 15 days identifying critical-path MEP long-lead items (chiller, OT AHUs, lifts).",
        ),
        (
            "GCC 6. Subcontracting Restrictions",
            "Specialized hospital subsystems (MGPS HTM 02-01, Modular OT, Fire Suppression, Lifts) require pre-qualified specialist OEM sub-vendors approved in writing.",
        ),
        (
            "GCC 7. Setting Out & Topographical Survey",
            "Total Station benchmark pillars shall be preserved throughout construction and cross-verified before substructure excavation.",
        ),
        (
            "GCC 8. Excavation Safety & Shoring",
            "Deep foundation excavations exceeding 2.0 m shall employ designed sheet piling or soldier piles with continuous piezometric groundwater monitoring.",
        ),
        (
            "GCC 9. Structural Concrete Quality Assurance",
            "All structural concrete M30/M35 shall be batched via automated computerized weigh-batching plants (minimum 60 cum/hr) with cube test registers at site lab.",
        ),
        (
            "GCC 10. Reinforcement Steel Traceability",
            "Only primary steel producers' Fe500D TMT bars conforming to IS 1786 with mill test certificates per heat batch are permitted on site.",
        ),
        (
            "GCC 11. Shuttering, Formwork & Deshuttering",
            "Aluminum system formwork / plywood-faced MS shuttering strictly designed for slab loads; props shall follow IS 456 minimum stripping periods.",
        ),
        (
            "GCC 12. Waterproofing & Membrane Integrity",
            "Basement retaining walls, raft slabs, wet areas, and terrace waterproofing carry a 10-year joint performance guarantee signed with specialist applicator.",
        ),
        (
            "GCC 13. Anti-Termite & Soil Poisoning",
            "Pre-construction chlorpyrifos/imidacloprid soil treatment per IS 6313 Part 2 executed prior to PCC bedding across entire building footprint.",
        ),
        (
            "GCC 14. Acoustic & Thermal Envelope Control",
            "Exterior AAC masonry, double-glazed facade, and hospital partition walls shall meet NBC acoustic attenuation minimums for ICU/ward privacy.",
        ),
        (
            "GCC 15. Cleanroom & Modular OT Compliance",
            "Modular Operating Theatres require flush SS304 antibacterial wall panels, antistatic conductive flooring, hermetically sealed doors, and HEPA H14 laminar ceilings.",
        ),
        (
            "GCC 16. Medical Gas Pipeline System (MGPS)",
            "Copper tubing BS EN 13348 degreased for medical service, brazed under continuous nitrogen purge, and third-party HTM 02-01 purity certified prior to commissioning.",
        ),
        (
            "GCC 17. Electrical Safety & Earthing Grid",
            "Maintain separate clean earth grid (< 1 Ohm) for ICU/OT medical IT isolation panels and diagnostic imaging equipment rooms.",
        ),
        (
            "GCC 18. Emergency Power & Auto-Synchronization",
            "Dual 1010 kVA acoustic DG sets with AMF & PLC auto-synchronizing LT panels shall restore vital hospital loads within 10 seconds of mains outage.",
        ),
        (
            "GCC 19. Vertical Transportation & Stretcher Access",
            "Bed-cum-passenger traction elevators with 1600 kg clear car depth >= 2400 mm, ARD rescue, and VVVF drive smoothness within +/- 3 mm leveling.",
        ),
        (
            "GCC 20. Fire & Life Safety Readiness",
            "Addressable analog smoke/heat detection, wet riser hydrants, sprinkler zones, and 120-minute fire-rated doors compliant with NBC Part IV & CFO NOC.",
        ),
        (
            "GCC 21. Biomedical Effluent & STP Compliance",
            "120 KLD MBBR STP with UV-ozone tertiary polish and effluent online BOD/COD analyzer compliant with CPCB hospital discharge norms.",
        ),
        (
            "GCC 22. Health, Safety & Environment (HSE)",
            "Mandatory Site Safety Management Plan, PPE enforcement, scaffold tagging, hot-work permits, and full-time qualified Safety Officer deployed continuously.",
        ),
        (
            "GCC 23. Labour Welfare & Statutory Records",
            "Compliance with Contract Labour Act, BOCW Cess, EPF, ESIC, minimum wages, and creche/medical aid facilities on site.",
        ),
        (
            "GCC 24. Site Laboratory & Third-Party Testing",
            "Contractor must establish on-site NABL-calibrated compression testing machine (2000 kN), sieve shakers, slump cones, and ultrasonic pulse velocity tester.",
        ),
        (
            "GCC 25. Progress Billing & Interim Payment Certificates",
            "Monthly RA bills backed by MB sheets, concrete/steel test reports, and GST e-invoices; Engineer certifies IPC within 14 working days.",
        ),
        (
            "GCC 26. Price Variation Adjustment Formula",
            "For contracts exceeding 12 months, cement and steel price variation applies strictly per RBI WPI index formula as detailed in Appendix to ITB.",
        ),
        (
            "GCC 27. Mobilization Advance Recovery",
            "If opted (up to ceiling of 10%), recovered pro-rata at 12.5% from each RA bill starting from 20% physical progress milestone.",
        ),
        (
            "GCC 28. Variations, Extra Items & Deviations",
            "Engineer may instruct quantity variations up to +/- 25%; extra non-BOQ items valued via DSR/market rate analysis approved by MHDCC.",
        ),
        (
            "GCC 29. Extensions of Time (EOT)",
            "Only justified Employer delays or documented force majeure qualify for EOT without compensation; contractor concurrency voids financial claims.",
        ),
        (
            "GCC 30. Liquidated Damages for Delay",
            "Delay beyond stipulated 24 months attracts Liquidated Damages at 0.5% of balance contract value per week of delay, capped at 10% maximum.",
        ),
        (
            "GCC 31. Suspension of Work",
            "Written suspension beyond 60 consecutive days entitles verified plant idling reimbursement excluding contractor-attributable defaults.",
        ),
        (
            "GCC 32. Completion Tests & Commissioning",
            "Integrated BMS point-to-point verification, HVAC cleanroom particle counts, MGPS purity certificates, and 72-hour continuous load test precede Taking-Over.",
        ),
        (
            "GCC 33. Taking-Over Certificate (TOC)",
            "Issued post rectification of all punch-list Category-A defects and receipt of As-Built CAD/BIM drawings and O&M manuals.",
        ),
        (
            "GCC 34. Defect Liability Period (DLP)",
            "24 calendar months from Taking-Over Certificate during which latent civil/MEP defects are rectified at Contractor's cost within 72 hours.",
        ),
        (
            "GCC 35. Care of Works & Insurance Coverage",
            "Contractor All Risk (CAR) policy for full contract value plus 15%, Workmen Compensation, and Third-Party Liability valid till DLP completion.",
        ),
        (
            "GCC 36. Indemnification & Patent Rights",
            "Contractor indemnifies MHDCC against proprietary hospital equipment/panel intellectual property claims and third-party injury claims.",
        ),
        (
            "GCC 37. Corrupt & Fraudulent Practices",
            "Misrepresentation of turnover, UDINs, experience certificates, or forged BG triggers immediate forfeiture of EMD/BG and 3-year debarment.",
        ),
        (
            "GCC 38. Termination for Contractor Default",
            "Unrectified slow progress (< 25% of scheduled milestone) or unauthorized abandonment authorizes MHDCC risk-and-cost termination on 14-day notice.",
        ),
        (
            "GCC 39. Termination for Employer Convenience",
            "Employer retains right to terminate on 30-day notice paying measured work executed plus reasonable demobilization expenses.",
        ),
        (
            "GCC 40. Force Majeure & Risk Allocation",
            "Epidemics, declared war, or seismic events above IS Zone-III design spectra qualify under mutual Force Majeure mitigation protocols.",
        ),
        (
            "GCC 41. Dispute Resolution & Arbitration",
            "Unresolved Engineer determinations escalate first to Dispute Resolution Board (30 days), failing which sole arbitration under Arbitration Act seated in Pune.",
        ),
        (
            "GCC 42. Governing Law & Jurisdiction",
            "Governed by laws of India; Civil Courts at Pune hold exclusive jurisdiction over arbitral enforcement proceedings.",
        ),
    ]
    for title, body in gcc_clauses:
        sbd.add_heading(title, level=3)
        sbd.add_paragraph(body)
        sbd.add_paragraph(
            "Verification Protocol: Documentary evidence (calibrated batching logs, third-party lab reports, "
            "statutory challans, and RFIs signed by PMC Resident Engineer) shall accompany every corresponding "
            "Interim Payment Certificate under this clause."
        )

    sbd.add_heading(
        "Section 5: Special Conditions of Contract (SCC Clauses 1 to 20)",
        level=2,
        anchor_id="sbd_scc",
    )
    scc_clauses = [
        (
            "SCC 1. Hospital Infection Control During Tie-In",
            "Zero cross-contamination barriers and negative-pressure dust curtains mandatory whenever connecting to live campus utilities.",
        ),
        (
            "SCC 2. AERB Shielding Verification (Radiology)",
            "Lead-lined doors, barytes plaster walls, and viewing lead glass in CT/Cath-Lab rooms require AERB radiation survey clearance before handover.",
        ),
        (
            "SCC 3. HVAC Cleanroom Validation ISO 14644-1",
            "DOP HEPA integrity leak testing, air changes per hour (>= 20 ACH), temperature (20+/-2 C), RH (45-55%), and +15 Pa cascade pressure verified.",
        ),
        (
            "SCC 4. Electrical Harmonics & Power Quality",
            "Main LT switchboards must limit THD <= 5% per IEEE 519 with active harmonic filters guarding sensitive MRI/CT imaging feeds.",
        ),
        (
            "SCC 5. Bim Level-2 Clash Detection Coordination",
            "Federated Revit/Navisworks LOD 350 shop drawings resolving chilled-water, MGPS, busbar, and structural clashes prior to sleeve casting.",
        ),
        (
            "SCC 6. Acoustic Noise Ceiling in ICU/Wards",
            "AHU room isolation springs, lined plenums, and low-noise grilles limiting ambient occupied ward sound pressure <= 40 dBA.",
        ),
        (
            "SCC 7. Seismic Bracing of Overhead MEP Services",
            "IS 1893 / SMACNA seismic cable bracing on all main fire mains, chilled-water headers, and MGPS manifolds across seismic joints.",
        ),
        (
            "SCC 8. Third-Party Structural & Steel Audit",
            "IIT/NIT or NABL-accredited peer verification of core strength and ultrasonic weld NDT before concrete encasement.",
        ),
        (
            "SCC 9. Mandatory ISO Management Compliance",
            "Valid ISO 9001 (Quality), ISO 14001 (Environment), and ISO 45001 (OHS) certifications maintained active throughout execution.",
        ),
        (
            "SCC 10. Electronic Weighbridge & Gate Logs",
            "Site gate entry/exit digital registry reconciling steel, RMC, and aggregate inward challans against theoretical BOQ consumption.",
        ),
        (
            "SCC 11. Green Hospital IGBC Gold Targets",
            "Low-VOC paints, solar hot water pre-heating, waterless urinals, STP treated-water HVAC cooling tower reuse, and fly-ash AAC blocks.",
        ),
        (
            "SCC 12. Standby Equipment Availability",
            "Zero tolerance for crane/batching downtime beyond 48 hours; standby DG and dewatering pumps kept ready on site.",
        ),
        (
            "SCC 13. Specialist MGPS & OT Warranty",
            "Direct back-to-back 5-year OEM maintenance spares commitment for vacuum pumps, PSA oxygen plant interfaces, and surgical pendants.",
        ),
        (
            "SCC 14. Documentation Archive & As-Built Dossier",
            "Three bound hardcopies plus editable CAD/BIM/PDF O&M binders submitted 15 days prior to TOC inspection.",
        ),
        (
            "SCC 15. Mandatory Key Personnel Attendance",
            "Resident Project Manager, MEP Lead, and Safety Officer biometric attendance verified monthly; unapproved absence attracts Rs. 50,000/week deduction.",
        ),
        (
            "SCC 16. Financial Stage Confidentiality",
            "Technical scorecards, clarifications, and qualification determinations conclude transparently before financial envelope decryption.",
        ),
        (
            "SCC 17. Pre-Qualification Material Sample Board",
            "Approved physical sample room displaying stone, cleanroom vinyl, fire door ironmongery, LED luminaire, and plumbing brassware.",
        ),
        (
            "SCC 18. Comprehensive 2-Year Free DLP O&M",
            "Routine preventive servicing of chillers, lifts, STP, BMS, and fire pumps included within DLP obligations at zero extra employer fee.",
        ),
        (
            "SCC 19. Environmental Dust & Noise Mitigation",
            "Wheel-wash bays, CPCB acoustic hoods on batching/DG units, and mist cannons maintaining PM10 within permissible Pune MPCB limits.",
        ),
        (
            "SCC 20. Final Closure & Release of Retention",
            "Balance 50% retention released after 24-month DLP expiry, tax clearances, and submission of No-Claim Certificate.",
        ),
    ]
    for title, body in scc_clauses:
        sbd.add_heading(title, level=3)
        sbd.add_paragraph(body)
        sbd.add_paragraph(
            "Hospital Commissioning Governance: Failure to submit calibrated test certificates, "
            "third-party cleanroom particle counts, or AERB/CFO NOCs under this SCC clause suspends "
            "Milestone Taking-Over and attracts defect rectification withholding under GCC 33."
        )

    sbd.add_heading("Section 6: Detailed Instructions to Bidders (ITB Articles 1 to 24)", level=2)
    for art in range(1, 25):
        sbd.add_heading(
            f"ITB Article {art}: Procurement Governance & Bid Submission Compliance", level=3
        )
        sbd.add_paragraph(
            f"Article {art}.1 Bidders examining this healthcare construction tender must validate site "
            "topography, utility tie-ins, subterranean strata, and cleanroom MEP interface tolerances "
            "prior to quoting item rates. No subsequent claim alleging unfamiliarity with hospital "
            "clinical zoning or infection-control phasing shall be entertained during execution."
        )
        sbd.add_paragraph(
            f"Article {art}.2 All rates shall account for night-shift acoustic restrictions, zero-dust "
            "containment barriers adjacent to operational diagnostics, NABL third-party material cube "
            "and rebar tensile testing, shop-drawing BIM coordination, and 24-month comprehensive DLP O&M."
        )
        sbd.add_paragraph(
            f"Article {art}.3 Bid Responsiveness Safeguard: Every submission package under Article {art} "
            "shall retain an auditable trail mapping unit rates, specification compliance letters, and "
            "equipment deployment schedules to specific BOQ item sequences for objective verification "
            "by the Procurement Evaluation Committee without verbal assumptions."
        )
        sbd.add_bullets(
            [
                f"Sub-clause {art}.3(a): Documentary cross-referencing to Appendix to ITB and Annexure-I/II.",
                f"Sub-clause {art}.3(b): Strict adherence to IS 456, IS 1786, IS 3614, and HTM 02-01 norms.",
                f"Sub-clause {art}.3(c): Commercial completeness without unapproved post-bid rate escalations.",
            ]
        )

    sbd.add_heading("Section 7: Quality Assurance, Material Testing & Escalation Matrices", level=2)
    sbd.add_table(
        headers=["Material / System", "Reference Code", "Mandatory Field / Lab Test", "Frequency"],
        rows=[
            [
                "Coarse & Fine Aggregates",
                "IS 383 / IS 2386",
                "Sieve analysis, flakiness, Los Angeles abrasion",
                "Every 200 cum",
            ],
            [
                "Structural Concrete M30/M35",
                "IS 456 / IS 516",
                "7-day & 28-day cube compressive strength",
                "Every 50 cum",
            ],
            [
                "Fe500D TMT Rebar Steel",
                "IS 1786 / IS 1608",
                "Yield strength, UTS, elongation >= 16%, bend",
                "Each heat batch",
            ],
            [
                "AAC Blockwork",
                "IS 2185 Part 3",
                "Oven-dry density & compressive strength >= 4 MPa",
                "Per 5000 blocks",
            ],
            [
                "120-Min Fire Doors",
                "IS 3614 / EN 1634",
                "Third-party type test certificate & intumescent seal",
                "Each door assembly",
            ],
            [
                "OT HEPA H14 Filters",
                "ISO 14644-1",
                "DOP aerosol photometer leak test & particle count",
                "100% of OTs",
            ],
            [
                "MGPS Medical Copper",
                "BS EN 13348",
                "Pneumatic pressure test, purge verification, purity",
                "Per clinical riser",
            ],
            [
                "120 KLD STP Effluent",
                "CPCB Hospital Norms",
                "Outlet BOD <= 10 mg/L, COD <= 50 mg/L, TSS <= 10",
                "Weekly lab sample",
            ],
        ],
        col_widths=[135.0, 95.0, 195.0, CONTENT_WIDTH - 425.0],
    )
    sbd.add_heading("Section 8: Standard Bidding Forms & Price Variation Schedule", level=2)
    form_titles = [
        "Form FIN-1: Audited Five-Year Financial Turnover Summary (UDIN Certified)",
        "Form FIN-2: Unencumbered Liquid Assets & Bank Solvency Certificate",
        "Form EXP-1: Completed Similar Multi-Storey Hospital Works Record",
        "Form EQP-1: Owned / Leased Plant & Equipment Deployment Undertaking (Annexure-I)",
        "Form PER-1: Key Personnel Qualification & Consent Declaration (Annexure-II)",
        "Form BG-1: Unconditional Irrevocable Bid Security / Performance Bank Guarantee Text",
        "Form PVC-1: Cement, Structural Steel & Diesel Wholesale Price Index Escalation Formula",
        "FormHSE-1: Hospital Dust Containment, Waste Segregation & Electrical Safety Plan",
        "FormQA-1: Automated Batching Plant Calibration & NABL Site Laboratory Undertaking",
        "FormCMP-1: Declaration of Unconditional Compliance Without Commercial Exclusions",
    ]
    for ftitle in form_titles:
        sbd.add_heading(ftitle, level=3)
        sbd.add_paragraph(
            "All synthetic bidding forms submitted by contractors must be duly indexed, page-numbered, "
            "and cross-referenced in the Technical Compliance Checklist prior to bid submission. "
            "Omission of required UDIN authentication, employer completion dates, or signed consent "
            "renders the corresponding criterion Insufficient Evidence or Non-Responsive under ITB 4."
        )
        sbd.add_table(
            headers=[
                "Verification Checkpoint",
                "Required Submission Artifact",
                "Evaluation Impact",
            ],
            rows=[
                [
                    "Authenticity",
                    "Signed & dated authorized signatory declaration",
                    "Mandatory responsiveness",
                ],
                [
                    "Quantitative Metric",
                    "Exact INR figure / capacity / age in specified units",
                    "Deterministic formula input",
                ],
                [
                    "Cross-Verification",
                    "Matched against Employer BOQ & Technical Schedule",
                    "Zero deviation tolerance",
                ],
            ],
            col_widths=[125.0, 235.0, CONTENT_WIDTH - 360.0],
        )

    sbd.add_heading("Section 8B: Detailed Daywork, Site Safety & Environmental Schedules", level=2)
    sched_topics = [
        (
            "Schedule A: Structural Concrete & Foundation Verification Protocol",
            "M30/M35 RMC plant audit, 7/28-day cube logs, and raft thermal gradient sensors.",
        ),
        (
            "Schedule B: Structural Rebar Traceability & Bend-Rebend Register",
            "Fe500D heat-wise mill test certificates, coupler tensile pull-out tests >= 125% yield.",
        ),
        (
            "Schedule C: Cleanroom OT HVAC Airflow, Pressure Cascade & DOP Testing",
            "HEPA H14 integrity certification, >= 20 ACH, ISO Class 5/7 particle counts.",
        ),
        (
            "Schedule D: Medical Gas Pipeline Brazing & Nitrogen Purge Protocol",
            "BS EN 13348 degreased Cu, 24-hr pneumatic standing pressure test, HTM 02-01 outlets.",
        ),
        (
            "Schedule E: Electrical HV/LV Harmonics & Medical IT Earthing",
            "Dual 1000 kVA transformers, 1010 kVA auto-sync DG sets, THD <= 5%.",
        ),
        (
            "Schedule F: Fire Life-Safety & 120-Minute Door Commissioning Checklist",
            "IS 3614 type test reports, stairwell pressurization, wet-riser flow tests.",
        ),
        (
            "Schedule G: Hospital Stretcher Elevator Smoothness & ARD Verification",
            "1600 kg traction lifts, 2400 mm clear car depth, emergency power recall.",
        ),
        (
            "Schedule H: 120 KLD MBBR Effluent Treatment & CPCB Online Telemetry",
            "Tertiary UF+UV polishing achieving BOD <= 10 mg/L, COD <= 50 mg/L.",
        ),
        (
            "Schedule I: Biometric Key Personnel & Equipment Calibration Log",
            "Deployment verification against Annexure-I (max equipment age) & Annexure-II.",
        ),
        (
            "Schedule J: Defect Liability Period Preventative O&M Matrix (24 Months)",
            "Quarterly chiller descaling, monthly DG black-start, annual electrical IR scan.",
        ),
    ]
    for stitle, sdesc in sched_topics:
        sbd.add_heading(stitle, level=3)
        sbd.add_paragraph(
            f"{sdesc} Mandatory site inspection sign-offs shall be logged digitally inside IntelliBid "
            "as auditable verification records prior to releasing retention or interim milestone claims."
        )
        sbd.add_table(
            headers=[
                "Inspection Gate",
                "Method Statement / Standard",
                "Acceptance Limit",
                "Sign-off Role",
            ],
            rows=[
                [
                    "Pre-Execution",
                    "Approved shop drawing + material test cert",
                    "Zero deviation",
                    "Resident Engineer",
                ],
                [
                    "In-Process QA",
                    "Third-party NABL witnessed sampling & calibration",
                    "100% pass rate",
                    "QA/QC Lead",
                ],
                [
                    "Final Witness",
                    "Integrated functional commissioning certificate",
                    "Handover ready",
                    "PMC Director",
                ],
            ],
            col_widths=[100.0, 175.0, 115.0, CONTENT_WIDTH - 390.0],
        )

    sbd.add_heading(
        "Section 9: Appendix to ITB (Contract Data Sheet)", level=2, anchor_id="sbd_appendix"
    )
    sbd.add_table(
        headers=["Item", "Contract Data Specification"],
        rows=[
            ["Employer / Authority", AUTHORITY_NAME],
            ["Project Name", PROJECT_NAME],
            ["Estimated Cost Reference", _fmt_inr(ESTIMATED_BUDGET) + " (INR 120.00 Crores)"],
            ["Completion Period (N)", f"{PROJECT_DURATION_MONTHS} Months (N = 24/12 = 2.0 Years)"],
            ["Evaluation Reference Date", EVAL_REFERENCE_DATE],
            ["GST Regime", "18% GST Inclusive in Employer BOQ"],
            ["Mobilization Advance Ceiling", "Maximum 10% of Contract Sum"],
            ["Liquidated Damages Cap", "0.5% per week up to max 10%"],
            ["Defect Liability Period", "24 Months from Taking-Over"],
            [
                "Mandatory Cross-Referenced Docs",
                "Annexure-I (Equipment), Annexure-II (Personnel), Appendix to ITB",
            ],
        ],
        col_widths=[185.0, CONTENT_WIDTH - 185.0],
        anchor_id="sbd_appendix_table",
    )

    sbd.add_heading("Section 10: Contract Agreement Covenants & Dispute Board Governance", level=2)
    gov_parts = [
        (
            "10.1 Contract Signing & Stamp Duty Compliance",
            "Within 21 days of Letter of Acceptance, the successful bidder shall execute the formal Contract Agreement incorporating all clarifications, resolved corrigenda, and unconditional commitments.",
        ),
        (
            "10.2 Confidentiality & Intellectual Property Custody",
            "All hospital architectural layouts, radiation shielding blueprints, biomedical containment schematics, and BMS topology remain confidential assets of the Authority.",
        ),
        (
            "10.3 Environmental, Social & Hospital Safety Audit",
            "Monthly independent OHS and biomedical dust-barrier audits verify compliance with AERB, NBC 2016 Part IV fire regulations, and Pune municipal pollution thresholds.",
        ),
        (
            "10.4 Bank Guarantee Invocation & Extension Protocol",
            "Performance Securities and Mobilization Advance Guarantees must carry automatic renewal clauses covering any approved Extension of Time until DLP closure.",
        ),
        (
            "10.5 Sub-Contractor Prequalification Dossier",
            "No site work by specialist HVAC, MGPS, Elevator, or STP sub-vendors shall start without documented proof of at least 3 completed hospital installations.",
        ),
        (
            "10.6 Measurement Book Digital Audit Trail",
            "All Running Account interim bills must reconcile computerized measurement sheets directly against approved BOQ item serial numbers 1.1 through 10.10.",
        ),
        (
            "10.7 Defect Rectification Response SLA",
            "During the 24-month DLP, critical life-safety faults (MGPS, ICU UPS, chiller, or fire pump) demand 4-hour emergency technician attendance on site.",
        ),
        (
            "10.8 Standing Dispute Review Board & Arbitration",
            "Any technical or financial determination contested under GCC 41 undergoes 30-day amicable mediation before invocation of arbitral proceedings under the Arbitration Act.",
        ),
        (
            "10.9 Post-Completion Handover & Training",
            "Before Taking-Over Certificate issuance, contractor OEM specialists shall conduct 40 hours of documented hands-on biomedical and BMS training for hospital engineering staff.",
        ),
    ]
    for g_idx, (gt, gb) in enumerate(gov_parts, start=1):
        sbd._new_page()
        sbd.add_heading(gt, level=3)
        sbd.add_paragraph(gb)
        sbd.add_paragraph(
            f"Governance Note {g_idx}: Every compliance matrix item verified under this section feeds "
            "IntelliBid's advisory risk register and evidence drawer audit trail without automatic award."
        )
        sbd.add_table(
            headers=["Compliance Element", "Contractual Metric", "Verification Artifact", "Owner"],
            rows=[
                [
                    "Documentary Evidence",
                    "Signed Undertaking & UDIN",
                    "Submitted PDF",
                    "Bidder Authorized Rep",
                ],
                [
                    "Technical Benchmark",
                    "Zero material/grade dilution",
                    "Lab / OEM Certificate",
                    "PMC QA/QC Lead",
                ],
                [
                    "Commercial Neutrality",
                    "18% GST & Cap adherence",
                    "Priced BOQ & SBD",
                    "Procurement Committee",
                ],
            ],
            col_widths=[125.0, 145.0, 130.0, CONTENT_WIDTH - 400.0],
        )
    records["02_standard_bidding_document.pdf"] = sbd.save(
        tender_dir / "02_standard_bidding_document.pdf"
    )

    # 3. Technical Specifications (~8 pages)
    tech = PdfStoryBuilder(
        doc_title="03 - Technical Specifications",
        authority=AUTHORITY_NAME,
        tender_ref=TENDER_REF,
        synthetic_banner=SYNTHETIC_BANNER,
    )
    tech.add_cover_block(
        title="DETAILED TECHNICAL SPECIFICATIONS (CIVIL, STRUCTURAL & HOSPITAL MEP)",
        subtitle=PROJECT_NAME,
        metadata_rows=[
            ("Tender Reference", TENDER_REF),
            (
                "Applicable Codes",
                "IS 456:2000, IS 1786, IS 3614, IS 1893, NBC 2016, HTM 02-01, ISO 14644-1",
            ),
            ("Mandatory Concrete Grade", "M30 / M35 Design Mix (Minimum M30 Structural)"),
            ("Mandatory Reinforcement Steel", "Fe500D TMT Corrosion-Resistant (IS 1786)"),
        ],
    )
    tech_sections = [
        (
            "tech_civil",
            "1. Earthwork, Substructure & Structural RCC (Disciplines 1 & 2)",
            "1.1 Concrete Strength & Mix Design: All structural foundations, columns, shear walls, and beams "
            "shall strictly use Grade M30 minimum (M35 in heavy transfer girders) with minimum cementitious "
            "content 360 kg/cum, max w/c ratio 0.42, slump 100 +/- 25 mm, and 28-day characteristic compressive "
            "strength >= 30 MPa. Substitution with M25 or lower structural grade is strictly unacceptable.\n"
            "1.2 Reinforcement Steel: High-ductility Fe500D TMT bars per IS 1786 with minimum elongation 16%. "
            "Plain Fe500 or Fe415 without ductility grade D is non-compliant.",
        ),
        (
            "tech_masonry",
            "2. Masonry, Hospital Finishes & Cleanroom Enclosures (Disciplines 3 & 4)",
            "2.1 Blockwork: Autoclaved Aerated Concrete (AAC) blocks 200 mm thick (density 550-650 kg/cum, "
            "compressive strength >= 4 MPa) laid in polymer-modified thin-bed adhesive.\n"
            "2.2 Cleanroom Finishes: Jointless epoxy/antistatic ESD vinyl flooring 2.0 mm thick in ICUs/OTs, "
            "antibacterial SS304 wall cladding, and AERB-compliant 2.0 mm lead-lined radiology partitions.",
        ),
        (
            "tech_doors_fire",
            "3. Doors, Windows, Fire Barriers & Life Safety (Disciplines 5 & 6)",
            "3.1 Fire-Rated Doors: Staircase, corridor, and ICU/OT escape doors shall be minimum 120 minutes "
            "fire-rated double-leaf steel/composite assemblies tested to IS 3614 Part 2 / BS EN 1634-1 with "
            "intumescent seals and panic exit hardware. Doors rated at 60 minutes are non-compliant.\n"
            "3.2 Active Fire Suppression: Automated addressable analog smoke/heat detection panel, UL/FM wet "
            "riser hydrant pumps (150 HP main + standby diesel), and zoned wet sprinklers per NBC Part IV.",
        ),
        (
            "tech_hvac",
            "4. Cleanroom HVAC & Medical Gas Pipeline System (Discipline 7)",
            "4.1 Chilled Water & OT AHUs: Water-cooled centrifugal/screw chillers (2 x 450 TR) with dedicated "
            "double-skin laminar-flow OT Air Handling Units equipped with terminal HEPA H14 filters "
            "(99.995% efficiency at 0.3 micron, ISO Class 5/7) and minimum 20 ACH.\n"
            "4.2 MGPS: Seamless solid-drawn medical copper pipes per BS EN 13348, oxygen/vacuum/N2O/compressed "
            "air zone service units, duplex PSA backup manifold, HTM 02-01 outlets and area alarms.",
        ),
        (
            "tech_elec_lifts",
            "5. Electrical HV/LV Substation & Hospital Elevators (Disciplines 8 & 9)",
            "5.1 Power Systems: 11 kV / 0.433 kV dual 1000 kVA ONAN transformers with RTCC, TTA-verified main LT "
            "PCCs (3200A, 50 kA), dual 1010 kVA acoustic DG sets with auto-sync, and 2 x 160 kVA online UPS.\n"
            "5.2 Hospital Lifts: 6 Nos. traction 26-passenger / 1600 kg bed-stretcher elevators in SS304 hairline "
            "cabins with VVVF, ARD, and emergency fireman override.",
        ),
        (
            "tech_stp",
            "6. External Civil Works, Rainwater Harvesting & 120 KLD STP (Discipline 10)",
            "6.1 Sewage Treatment Plant: 120 KLD Moving Bed Bio-Reactor (MBBR) packaged STP with tertiary "
            "ultrafiltration & UV disinfection producing treated effluent BOD <= 10 mg/L and TSS <= 10 mg/L "
            "for cooling-tower makeup reuse and landscaping.",
        ),
    ]
    for anchor, heading, body in tech_sections:
        tech.add_heading(heading, level=2, anchor_id=anchor)
        tech.add_paragraph(body)
    tech.add_heading("7. Consolidated Technical Threshold Matrix", level=2, anchor_id="tech_matrix")
    tech.add_table(
        headers=["Subsystem", "Mandatory Tender Spec", "Minimum Threshold", "Standard"],
        rows=[
            ["RCC Superstructure", "M30 Concrete Grade", ">= 30 MPa", "IS 456:2000"],
            ["Reinforcement Steel", "Fe500D TMT Rebar", "Elongation >= 16%", "IS 1786"],
            [
                "Hospital Escape/OT Doors",
                "Fire-Rated Steel Doors",
                ">= 120 Minutes",
                "IS 3614 / EN 1634",
            ],
            [
                "OT Air Filtration",
                "Terminal HEPA H14 Filters",
                "99.995% @ 0.3 micron",
                "ISO 14644-1",
            ],
            [
                "Medical Gas Piping",
                "Copper MGPS Tubing",
                "Degreased + N2 purge",
                "BS EN 13348 / HTM 02-01",
            ],
            [
                "Transformers & Backup",
                "2 x 1000 kVA + 2 x 1010 kVA DG",
                "Auto-sync <= 10 s",
                "IS 1180 / IEEE 519",
            ],
            [
                "Hospital Bed Elevators",
                "1600 kg Bed-Cum-Passenger",
                "Car >= 2400 mm deep",
                "IS 14665",
            ],
            [
                "Effluent Treatment",
                "120 KLD MBBR STP",
                "Outlet BOD <= 10 mg/L",
                "CPCB / MPCB Norms",
            ],
        ],
        col_widths=[125.0, 155.0, 125.0, CONTENT_WIDTH - 405.0],
        anchor_id="tech_matrix_table",
    )
    records["03_technical_specifications.pdf"] = tech.save(
        tender_dir / "03_technical_specifications.pdf"
    )

    # 4. Employer BOQ Workbook (150 items reconciling exactly to 1200000000.00)
    boq_rows: list[dict[str, Any]] = []
    sec_totals: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    current_sec = None
    for item in items:
        sec_key = (item["section_code"], item["section_title"])
        if sec_key != current_sec:
            current_sec = sec_key
            boq_rows.append(
                {
                    "kind": "section",
                    "values": [
                        item["section_code"],
                        "",
                        item["section_title"],
                        "",
                        None,
                        None,
                        None,
                    ],
                }
            )
        amt = item["estimated_amount"]
        sec_totals[sec_key] += amt
        boq_rows.append(
            {
                "kind": "data",
                "tag": f"boq_{item['item_number']}",
                "values": [
                    item["item_number"],
                    item["code"],
                    item["description"],
                    item["unit"],
                    float(item["quantity"]),
                    float(item["estimated_rate"]),
                    float(amt),
                ],
            }
        )
    grand_total = sum(sec_totals.values(), Decimal("0.00"))
    boq_rows.append(
        {
            "kind": "total",
            "tag": "boq_grand_total",
            "values": [
                "TOTAL",
                "",
                "TOTAL ESTIMATED EMPLOYER COST (150 ITEMS, INCL. 18% GST)",
                "",
                None,
                None,
                float(grand_total),
            ],
        }
    )

    summary_rows = [
        {
            "kind": "data",
            "tag": f"sec_{scode}",
            "values": [scode, stitle, float(amt)],
        }
        for (scode, stitle), amt in sec_totals.items()
    ]
    summary_rows.append(
        {
            "kind": "total",
            "tag": "summary_grand_total",
            "values": [
                "ALL",
                "GRAND TOTAL ESTIMATED PROJECT COST (INR 120.00 CRORES)",
                float(grand_total),
            ],
        }
    )

    records["04_employer_boq.xlsx"] = build_xlsx_workbook(
        tender_dir / "04_employer_boq.xlsx",
        [
            {
                "name": "Instructions",
                "banner": SYNTHETIC_BANNER,
                "headers": ["Clause", "Employer BOQ Pricing Instruction"],
                "col_widths": [22, 88],
                "rows": [
                    {
                        "kind": "data",
                        "values": [
                            "BOQ-1",
                            "Total 150 distinct line items across Sections 1 to 10.",
                        ],
                    },
                    {
                        "kind": "data",
                        "values": [
                            "BOQ-2",
                            "Rates are strictly inclusive of 18% GST, transport, testing, and installation.",
                        ],
                    },
                    {
                        "kind": "data",
                        "values": [
                            "BOQ-3",
                            "No rate entered against an item is not paid separately and deemed included elsewhere.",
                        ],
                    },
                    {
                        "kind": "data",
                        "values": [
                            "BOQ-4",
                            "Do not enter lump-sum text inside numeric Rate cells.",
                        ],
                    },
                ],
            },
            {
                "name": "BOQ",
                "banner": SYNTHETIC_BANNER,
                "meta_rows": [
                    ("Tender Ref", TENDER_REF),
                    ("Project", PROJECT_NAME),
                    ("Currency", "INR (18% GST Inclusive)"),
                ],
                "headers": [
                    "Item No.",
                    "Item Code",
                    "Description of Work Item",
                    "Unit",
                    "Quantity",
                    "Estimated Rate (INR)",
                    "Estimated Amount (INR)",
                ],
                "col_widths": [12, 15, 62, 10, 14, 20, 22],
                "qty_cols": [5],
                "currency_cols": [6, 7],
                "tag_col": 7,
                "rows": boq_rows,
            },
            {
                "name": "Summary",
                "banner": SYNTHETIC_BANNER,
                "headers": ["Section Code", "Discipline Title", "Estimated Section Total (INR)"],
                "col_widths": [16, 62, 26],
                "currency_cols": [3],
                "tag_col": 3,
                "rows": summary_rows,
            },
            {
                "name": "Technical Schedule",
                "banner": SYNTHETIC_BANNER,
                "headers": ["Parameter", "Design Code", "Employer Requirement"],
                "col_widths": [30, 24, 56],
                "rows": [
                    {
                        "kind": "data",
                        "values": [
                            "Structural Concrete",
                            "IS 456:2000",
                            "Minimum M30 Grade (M35 transfer slabs)",
                        ],
                    },
                    {
                        "kind": "data",
                        "values": ["Reinforcement Steel", "IS 1786", "Fe500D high-ductility TMT"],
                    },
                    {
                        "kind": "data",
                        "values": ["Fire Doors", "IS 3614 / BS EN 1634", "120 Minutes fire rating"],
                    },
                    {
                        "kind": "data",
                        "values": [
                            "OT Air Filtration",
                            "ISO 14644-1",
                            "HEPA H14 99.995% @ 0.3 micron",
                        ],
                    },
                    {
                        "kind": "data",
                        "values": [
                            "Substation & DG",
                            "IS 1180 / IEEE 519",
                            "2 x 1000 kVA + 2 x 1010 kVA DG",
                        ],
                    },
                    {
                        "kind": "data",
                        "values": ["Hospital STP", "CPCB Norms", "120 KLD MBBR <= 10 mg/L BOD"],
                    },
                ],
            },
        ],
    )

    # 5. Equipment Requirements PDF (Annexure-I)
    eq = PdfStoryBuilder(
        doc_title="05 - Equipment Requirements (Annexure-I)",
        authority=AUTHORITY_NAME,
        tender_ref=TENDER_REF,
        synthetic_banner=SYNTHETIC_BANNER,
    )
    eq.add_cover_block(
        title="ANNEXURE-I: LIST OF KEY PLANT & EQUIPMENT",
        subtitle=PROJECT_NAME,
        metadata_rows=[
            ("Tender Reference", TENDER_REF),
            ("Cross-Reference Clause", "SBD Section 2 — ITB Clause 4.5"),
            ("Total Mandatory Plant Items", str(len(EQUIPMENT_REQUIREMENTS))),
        ],
    )
    eq.add_heading("Annexure-I: List of Key Plant & Equipment", level=2, anchor_id="eq_annex1")
    eq.add_paragraph(
        "Bidders must establish owned or confirmed leased deployment of all 12 equipment items listed "
        "below, meeting minimum capacity and maximum permitted age at the time of mobilization."
    )
    eq.add_table(
        headers=[
            "Sl.",
            "Type of Equipment",
            "Minimum Capacity & Spec",
            "Max Age (Yrs)",
            "Required Qty",
        ],
        rows=[
            [
                str(idx),
                r["name"],
                f"Minimum Capacity - {r['min_capacity']}",
                str(r["max_age_years"]),
                f"{r['min_quantity']} No.",
            ]
            for idx, r in enumerate(EQUIPMENT_REQUIREMENTS, start=1)
        ],
        col_widths=[30.0, 140.0, 190.0, 72.0, CONTENT_WIDTH - 432.0],
        anchor_id="eq_table",
    )
    eq.add_heading("Section 5: Site Mobilization & Calibration Verification", level=2)
    eq.add_paragraph(
        "Equipment older than the maximum age ceiling or without valid registration/calibration records "
        "will trigger non-compliance under ITB 4.5 during Technical Evaluation."
    )
    records["05_equipment_requirements.pdf"] = eq.save(tender_dir / "05_equipment_requirements.pdf")

    # 6. Personnel Requirements PDF (Annexure-II)
    per = PdfStoryBuilder(
        doc_title="06 - Personnel Requirements (Annexure-II)",
        authority=AUTHORITY_NAME,
        tender_ref=TENDER_REF,
        synthetic_banner=SYNTHETIC_BANNER,
    )
    per.add_cover_block(
        title="ANNEXURE-II: KEY TECHNICAL PERSONNEL REQUIREMENTS",
        subtitle=PROJECT_NAME,
        metadata_rows=[
            ("Tender Reference", TENDER_REF),
            ("Cross-Reference Clause", "SBD Section 2 — ITB Clause 4.5"),
            ("Total Mandatory Key Roles", str(len(PERSONNEL_REQUIREMENTS))),
        ],
    )
    per.add_heading(
        "Annexure-II: Key Technical Personnel Requirements", level=2, anchor_id="per_annex2"
    )
    per.add_paragraph(
        "Bidders must commit named CVs with consent letters matching either primary or accepted alternative "
        "engineering/safety qualifications below."
    )
    per.add_table(
        headers=[
            "Sl.",
            "Designation",
            "Qualification (Primary or Alternative)",
            "Min Exp (Yrs)",
            "Qty",
        ],
        rows=[
            [
                str(idx),
                r["role"],
                f"{r['education']} or {r['alt']}",
                str(r["min_years"]),
                f"{r['required_count']} No.",
            ]
            for idx, r in enumerate(PERSONNEL_REQUIREMENTS, start=1)
        ],
        col_widths=[28.0, 125.0, 222.0, 66.0, CONTENT_WIDTH - 441.0],
        anchor_id="per_table",
    )
    per.add_heading("Annexure-III: Biometric Deployment & Substitution Protocol", level=2)
    per.add_paragraph(
        "Replacement of any approved key specialist post-award requires prior MHDCC approval of an "
        "equivalent or higher qualified substitute."
    )
    records["06_personnel_requirements.pdf"] = per.save(
        tender_dir / "06_personnel_requirements.pdf"
    )

    # 7. Drawings & Phased Schedule Index PDF
    drw = PdfStoryBuilder(
        doc_title="07 - Drawings & Schedule Index",
        authority=AUTHORITY_NAME,
        tender_ref=TENDER_REF,
        synthetic_banner=SYNTHETIC_BANNER,
    )
    drw.add_cover_block(
        title="DRAWINGS REGISTER & CONSTRUCTION MILESTONE SCHEDULE",
        subtitle=PROJECT_NAME,
        metadata_rows=[
            ("Tender Reference", TENDER_REF),
            ("Contract Period", f"{PROJECT_DURATION_MONTHS} Calendar Months"),
        ],
    )
    drw.add_heading("1. Tender Drawing Transmittal Schedule", level=2, anchor_id="drw_list")
    drw.add_table(
        headers=["Dwg Series", "Discipline", "Sheet Count", "Key Scope Coverage"],
        rows=[
            [
                "A-100 to A-145",
                "Architectural",
                "45 Sheets",
                "OPD, IPD Towers, OT Zoning, Cleanroom Layout",
            ],
            [
                "S-200 to S-238",
                "Structural",
                "38 Sheets",
                "Raft, Shear Walls, Columns, Transfer Girders (M30/M35)",
            ],
            [
                "M-300 to M-328",
                "HVAC & MGPS",
                "28 Sheets",
                "Chiller Plant, OT Laminar HEPA Plenums, MGPS Risers",
            ],
            [
                "E-400 to E-422",
                "Electrical & ELV",
                "22 Sheets",
                "11 kV Substation, DG Sync, Medical IT, Fire Alarm",
            ],
            [
                "P-500 to P-520",
                "Plumbing & STP",
                "20 Sheets",
                "Hydro-Pneumatic Supply, 120 KLD MBBR STP, RWH",
            ],
        ],
        col_widths=[95.0, 100.0, 75.0, CONTENT_WIDTH - 270.0],
    )
    drw.add_heading(
        "2. Binding Project Milestones (24 Months)", level=2, anchor_id="drw_milestones"
    )
    drw.add_table(
        headers=["Milestone", "Target Month", "Deliverable Gate", "Minimum Financial Progress"],
        rows=[
            ["M1", "Month 06", "Completion of Raft, Retaining Wall & Plinth", "20% Cumulative"],
            [
                "M2",
                "Month 12",
                "Superstructure RCC Frame & Phase A Diagnostic Shell",
                "45% Cumulative",
            ],
            [
                "M3",
                "Month 18",
                "MEP First Fix, Facade Glazing & Substation Erection",
                "75% Cumulative",
            ],
            [
                "M4",
                "Month 24",
                "OT Cleanroom, MGPS HTM 02-01, STP & Fire Commissioning",
                "100% Taking-Over",
            ],
        ],
        col_widths=[65.0, 85.0, 235.0, CONTENT_WIDTH - 385.0],
        anchor_id="drw_milestone_table",
    )
    records["07_drawings_and_schedule_index.pdf"] = drw.save(
        tender_dir / "07_drawings_and_schedule_index.pdf"
    )

    # 8. Pre-Bid Clarifications PDF
    pre = PdfStoryBuilder(
        doc_title="08 - Pre-Bid Clarifications",
        authority=AUTHORITY_NAME,
        tender_ref=TENDER_REF,
        synthetic_banner=SYNTHETIC_BANNER,
    )
    pre.add_cover_block(
        title="RECORD OF PRE-BID CONFERENCE & OFFICIAL CLARIFICATIONS",
        subtitle=PROJECT_NAME,
        metadata_rows=[
            ("Tender Reference", TENDER_REF),
            ("Conference Date", "05-05-2026"),
            ("Clarified Clauses", "GST Treatment, MGPS Certification, Concrete Grade, Escalation"),
        ],
    )
    pre.add_heading(
        "Approved Clarifications to Prospective Bidders", level=2, anchor_id="prebid_qa"
    )
    pre.add_table(
        headers=["Sl.", "Clause Ref", "Bidder Query Summary", "Authority Clarification"],
        rows=[
            [
                "1",
                "ITB 6.4",
                "Are BOQ unit rates inclusive or exclusive of GST?",
                "Strictly inclusive of 18% GST. Exclusive bids normalized upward by 18%.",
            ],
            [
                "2",
                "Tech 1.1",
                "Can M25 be substituted in minor non-critical slabs?",
                "No. Structural RCC strictly requires minimum M30 grade per IS 456.",
            ],
            [
                "3",
                "Tech 1.2",
                "Is standard Fe500 acceptable instead of Fe500D?",
                "No. Seismic Zone-III hospital mandates ductile Fe500D per IS 1786.",
            ],
            [
                "4",
                "Tech 3.1",
                "Will 60-min doors suffice in corridor partitions?",
                "No. Minimum 120 minutes fire rating mandatory throughout clinical blocks.",
            ],
            [
                "5",
                "Tech 4.1",
                "Can H13 filters replace H14 inside general OTs?",
                "No. All modular OTs strictly require terminal HEPA H14 (99.995%).",
            ],
            [
                "6",
                "SCC 13",
                "Is MGPS part of main civil+MEP lump-sum scope?",
                "Yes. Any exclusion of MGPS or STP renders scope Partial/Excluded.",
            ],
            [
                "7",
                "ITB 6.2",
                "How are unpriced / blank BOQ rows treated?",
                "Deemed included in other quoted rates; no separate payment.",
            ],
            [
                "8",
                "ITB 4.1",
                "What is cutoff date for 5-yr experience window?",
                f"{EVAL_REFERENCE_DATE} (works completed prior to 15-06-2021 ineligible).",
            ],
        ],
        col_widths=[28.0, 68.0, 175.0, CONTENT_WIDTH - 271.0],
        anchor_id="prebid_table",
    )
    records["08_prebid_clarifications.pdf"] = pre.save(tender_dir / "08_prebid_clarifications.pdf")

    # 9. Corrigendum-01 PDF (deliberate monetary & deadline conflicts for IntelliBid conflict panel)
    cor = PdfStoryBuilder(
        doc_title="09 - Corrigendum-01",
        authority=AUTHORITY_NAME,
        tender_ref=TENDER_REF,
        synthetic_banner=SYNTHETIC_BANNER,
    )
    cor.add_cover_block(
        title="CORRIGENDUM NO. 01 — SCHEDULE & ESTIMATE NOTICE",
        subtitle=PROJECT_NAME,
        metadata_rows=[
            ("Corrigendum Reference", f"{TENDER_REF}/CORR-01"),
            ("Issue Date", "12-05-2026"),
            ("Original NIT Deadline", BID_SUBMISSION_DEADLINE),
            ("Corrigendum Submission Deadline", CORRIGENDUM_SUBMISSION_DEADLINE),
            (
                "Revised Estimate Reference Note",
                "Rs. 122,50,00,000/- (incl. 2.08% contingency line)",
            ),
        ],
    )
    cor.add_heading(
        "1. Corrigendum Amendments Requiring Committee Confirmation",
        level=2,
        anchor_id="corr_conflicts",
    )
    cor.add_paragraph(
        f"Submission of Bids Deadline Amendment: In partial modification of NIT Clause 4, "
        f"the online submission of bids closing date is extended from {BID_SUBMISSION_DEADLINE} to "
        f"{CORRIGENDUM_SUBMISSION_DEADLINE}, and opening of technical bid is rescheduled to "
        "03-06-2026 at 11:30 AM.",
        anchor_id="corr_date_conflict",
    )
    cor.add_paragraph(
        "Estimated Cost Clarification / Conflict Trigger: Subject to final approval of the supplementary "
        "contingency reserve, the revised approximate value of work referenced in financial sanction note "
        "states Estimated Cost Rs. 122,50,00,000/- whereas the published 150-item Employer BOQ and NIT remain "
        "at Rs. 120,00,00,000/-. Procurement evaluators must resolve this monetary conflict explicitly "
        "(confirming Rs. 120,00,00,000/- BOQ baseline) prior to financial comparison.",
        anchor_id="corr_amount_conflict",
    )
    records["09_corrigendum_01.pdf"] = cor.save(tender_dir / "09_corrigendum_01.pdf")
    return records
