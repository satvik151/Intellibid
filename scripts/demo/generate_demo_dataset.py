"""Generate the complete flagship synthetic procurement dataset, live mini demo, and scale-25."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.demo._catalog import (
    AUTHORITY_NAME,
    CONTRACTOR_PROFILES,
    EQUIPMENT_REQUIREMENTS,
    ESTIMATED_BUDGET,
    EVAL_REFERENCE_DATE,
    PERSONNEL_REQUIREMENTS,
    PROJECT_DURATION_MONTHS,
    PROJECT_NAME,
    SYNTHETIC_BANNER,
    TENDER_REF,
    build_employer_items,
)
from scripts.demo._contractor_docs import generate_flagship_contractors_and_expected
from scripts.demo._mini_and_scale import generate_live_mini_dataset, generate_scale_25_dataset
from scripts.demo._tender_docs import generate_flagship_tender_docs


def generate_all(base_dir: Path | None = None) -> dict[str, object]:
    """Generate flagship, live_mini, and scale_25 datasets deterministically."""
    demo_root = base_dir or (ROOT / "data" / "demo")
    flagship_dir = demo_root / "hospital_flagship"
    mini_dir = demo_root / "live_mini"
    scale_dir = demo_root / "scale_25"

    employer_items = build_employer_items()
    tender_records = generate_flagship_tender_docs(flagship_dir / "tender", employer_items)
    ctr_out = generate_flagship_contractors_and_expected(
        flagship_dir, tender_records, employer_items
    )
    mini_out = generate_live_mini_dataset(mini_dir)
    scale_out = generate_scale_25_dataset(scale_dir)

    sbd_pages = int(tender_records["02_standard_bidding_document.pdf"]["pages"])
    (flagship_dir / "README.md").write_text(
        f"# IntelliBid Flagship Synthetic Demonstration Dataset\n\n"
        f"**{SYNTHETIC_BANNER}**\n\n"
        f"- **Project:** {PROJECT_NAME}\n"
        f"- **Authority:** {AUTHORITY_NAME}\n"
        f"- **Tender Reference:** `{TENDER_REF}`\n"
        f"- **Estimated Cost:** INR {ESTIMATED_BUDGET:,.2f} (INR 120.00 Crores incl. 18% GST)\n"
        f"- **Duration:** {PROJECT_DURATION_MONTHS} Months (`N = 2.0 Years`) | Evaluation Cutoff: `{EVAL_REFERENCE_DATE}`\n"
        f"- **BOQ Size:** {len(employer_items)} Distinct Civil + Hospital MEP Items across 10 Disciplines\n"
        f"- **SBD Length:** {sbd_pages} Pages | **Equipment:** {len(EQUIPMENT_REQUIREMENTS)} | "
        f"**Personnel:** {len(PERSONNEL_REQUIREMENTS)} | **Contractors:** {len(CONTRACTOR_PROFILES)}\n\n"
        "## Intended Demonstration Roles\n\n"
        "- **A — Vertex Infraworks (INR 118.40 Cr):** Clean compliant responsive bidder (true commercial L1).\n"
        "- **B — ApexBuild Engineering (INR 104.80 Cr):** Low-price trap (MGPS/STP exclusions, 3 arithmetic bugs, M25/Fe500/H13/60-min deviations, failed bid capacity, missing ISO).\n"
        "- **C — Meridian Construction (INR 127.60 Cr):** High-quality strong compliance, 20-mo delivery, +6.33% over budget, requests 15% advance vs 10% cap.\n"
        "- **D — TerraSpan Projects (INR 114.20 Cr excl. GST -> INR 134.76 Cr leveled):** Hidden tax impact, partial scope (BIM/50% AERB doors), 28-mo overrun, 2017 out-of-window project, aged plant, missing Safety Plan.\n"
        "- **E — Crestline Infrastructure (INR 121.50 Cr):** Ambiguous specs, unclear taxes, 3 blank BOQ cells + 2 explicit zero cells, missing FY24-25 turnover, missing Bid Capacity B -> `Unknown` AST, missing Completion Certificate.\n",
        encoding="utf-8",
    )

    manifest = {
        "synthetic_banner": SYNTHETIC_BANNER,
        "project_name": PROJECT_NAME,
        "authority_name": AUTHORITY_NAME,
        "tender_ref": TENDER_REF,
        "estimated_budget_inr": str(ESTIMATED_BUDGET),
        "employer_boq_item_count": len(employer_items),
        "sbd_page_count": sbd_pages,
        "equipment_count": len(EQUIPMENT_REQUIREMENTS),
        "personnel_count": len(PERSONNEL_REQUIREMENTS),
        "contractors": [c["folder"] for c in CONTRACTOR_PROFILES],
        "expected_files": sorted(p.name for p in (flagship_dir / "expected").glob("*.json")),
        "mini_dataset": mini_out,
        "scale_25_dataset": scale_out,
    }
    (flagship_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {
        "flagship": manifest,
        "mini": mini_out,
        "scale_25": scale_out,
        "fin_summary": ctr_out["financial_summary"],
    }


if __name__ == "__main__":
    summary = generate_all()
    print(
        json.dumps(
            {
                "sbd_pages": summary["flagship"]["sbd_page_count"],
                "boq_items": summary["flagship"]["employer_boq_item_count"],
                "contractors": summary["flagship"]["contractors"],
                "mini": summary["mini"],
                "scale_25": summary["scale_25"],
            },
            indent=2,
        )
    )
