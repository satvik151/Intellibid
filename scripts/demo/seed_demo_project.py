"""Seed and execute real end-to-end IntelliBid workflows on live API + PostgreSQL + Ollama."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.demo._catalog import CONTRACTOR_PROFILES, PROJECT_NAME, TENDER_REF
from scripts.demo.reset_demo_project import reset_demo_projects

FLAGSHIP_PROJECT_TITLE = "DEMO — Integrated Multispeciality Hospital"
MINI_PROJECT_TITLE = "DEMO — Live Mini Construction Tender"


def _upload_file(
    client: httpx.Client,
    project_id: str,
    file_path: Path,
    document_type: str,
    contractor_id: str | None = None,
    *,
    stage_restricted: bool = False,
) -> dict[str, Any]:
    """Upload a real document through ``POST /api/v2/projects/{pid}/documents``."""
    data: dict[str, str] = {
        "document_type": document_type,
        "stage_restricted": "true" if stage_restricted else "false",
    }
    if contractor_id:
        data["contractor_id"] = contractor_id
    with file_path.open("rb") as fh:
        files = {"file": (file_path.name, fh, "application/octet-stream")}
        resp = client.post(
            f"/api/v2/projects/{project_id}/documents",
            data=data,
            files=files,
        )
    if resp.status_code not in {200, 201}:
        raise RuntimeError(f"Upload failed for {file_path.name}: {resp.status_code} {resp.text}")
    return resp.json()


def _wait_for_run(
    client: httpx.Client,
    run_id: str,
    *,
    timeout_s: float = 900.0,
) -> dict[str, Any]:
    """Poll ``/analyses/{run_id}/progress`` cleanly until evaluation completes or errors."""
    start = time.monotonic()
    while True:
        resp = client.get(f"/api/v2/analyses/{run_id}/progress")
        resp.raise_for_status()
        prog = resp.json()
        status = prog.get("status")
        if status in {"completed", "partial", "failed"}:
            return prog
        if time.monotonic() - start > timeout_s:
            raise TimeoutError(f"Evaluation run {run_id} timed out after {timeout_s}s: {prog}")
        time.sleep(2.5)


def _run_mini_workflow(client: httpx.Client, demo_root: Path) -> dict[str, Any]:
    """Seed and execute the fast 6-page Live Mini tender + 2-contractor workflow end-to-end."""
    t0 = time.monotonic()
    mini_dir = demo_root / "live_mini"

    proj_resp = client.post(
        "/api/v2/projects",
        json={
            "name": MINI_PROJECT_TITLE,
            "category": "Healthcare & Hospital Construction",
            "procurement_type": "government",
            "description": (
                "SYNTHETIC DATA — ACADEMIC DEMONSTRATION ONLY. Compact 6-page tender + 12 BOQ items "
                "+ 2 contractors for rapid live Ollama (qwen3:4b) walkthrough."
            ),
            "currency": "INR",
        },
    )
    proj_resp.raise_for_status()
    project = proj_resp.json()
    pid = project["project_id"]

    _upload_file(client, pid, mini_dir / "tender" / "01_mini_tender_document.pdf", "tender")
    _upload_file(client, pid, mini_dir / "tender" / "02_mini_boq.xlsx", "boq")

    ta_t0 = time.monotonic()
    ta_resp = client.post(f"/api/v2/projects/{pid}/tender-analysis", json={})
    ta_resp.raise_for_status()
    ta_data = ta_resp.json()
    ta_elapsed = round(time.monotonic() - ta_t0, 2)
    ta_id = ta_data["tender_analysis_id"]
    summary = ta_data["tender_summary"]

    # Resolve any detected tender conflicts & approve criteria/formulas/pricing rules
    resolved_conflicts = []
    for conflict in summary.get("tender_conflicts", []):
        cid_conf = conflict["conflict_id"]
        vals = conflict.get("values") or []
        chosen = vals[-1] if vals else "Verified per Addendum"
        if "budget" in str(conflict.get("topic", "")).lower():
            chosen = next((v for v in vals if "100000000" in v or "10,00,00,000" in v), chosen)
        c_resp = client.patch(
            f"/api/v2/tender-analyses/{ta_id}/conflicts/{cid_conf}",
            json={
                "resolution_status": "resolved",
                "selected_value": chosen,
                "reviewer_notes": "Confirmed via live mini seed script (Corrigendum/BOQ baseline).",
            },
        )
        if c_resp.status_code == 200:
            resolved_conflicts.append({"conflict_id": cid_conf, "selected": chosen})

    app_resp = client.post(f"/api/v2/tender-analyses/{ta_id}/approve", json={})
    app_resp.raise_for_status()

    # Create & upload 2 mini contractors (mark M2 BOQ restricted initially to test 403 gate!)
    mini_ctrs = [
        ("M1_primebuild", "PrimeBuild Healthcare Civil (Synthetic)"),
        ("M2_valuecraft", "ValueCraft Turnkey Contractors (Synthetic)"),
    ]
    ctr_ids: dict[str, str] = {}
    restricted_doc_id = None
    for folder, cname in mini_ctrs:
        cr = client.post(f"/api/v2/projects/{pid}/contractors", json={"name": cname})
        cr.raise_for_status()
        cid = cr.json()["contractor_id"]
        ctr_ids[folder] = cid
        cpath = mini_dir / "contractors" / folder
        for f in sorted(cpath.glob("*")):
            if not f.is_file():
                continue
            dtype = "boq" if f.suffix.lower() in {".xlsx", ".xls", ".csv"} else "bid"
            is_restricted = folder == "M2_valuecraft" and dtype == "boq"
            up = _upload_file(client, pid, f, dtype, cid, stage_restricted=is_restricted)
            if is_restricted:
                restricted_doc_id = up["document_id"]

    # Verify Financial Stage Lock returns 403 before human unlock
    stage_lock_verified = False
    if restricted_doc_id:
        gate_check = client.get(f"/api/v2/documents/{restricted_doc_id}/content")
        stage_lock_verified = gate_check.status_code == 403

    unlock_resp = client.post(
        f"/api/v2/projects/{pid}/stages/unlock-financial",
        json={
            "technical_responsiveness_confirmed": True,
            "reviewer_notes": "Technical bids verified; unlocking financial schedules for comparison.",
        },
    )
    unlock_resp.raise_for_status()

    ev_t0 = time.monotonic()
    ev_resp = client.post(f"/api/v2/projects/{pid}/evaluate", json={"tender_analysis_id": ta_id})
    ev_resp.raise_for_status()
    run_id = ev_resp.json()["analysis_id"]
    prog = _wait_for_run(client, run_id, timeout_s=1200.0)
    ev_elapsed = round(time.monotonic() - ev_t0, 2)

    res_resp = client.get(f"/api/v2/analyses/{run_id}")
    res_resp.raise_for_status()
    result = res_resp.json()

    return {
        "project_id": pid,
        "project_name": MINI_PROJECT_TITLE,
        "tender_analysis_id": ta_id,
        "analysis_run_id": run_id,
        "run_status": prog.get("status"),
        "stage_lock_403_verified": stage_lock_verified,
        "tender_analysis_seconds": ta_elapsed,
        "evaluation_seconds": ev_elapsed,
        "total_seconds": round(time.monotonic() - t0, 2),
        "conflicts_detected": len(summary.get("tender_conflicts", [])),
        "conflicts_resolved": resolved_conflicts,
        "equipment_count": len(summary.get("equipment_requirements", [])),
        "personnel_count": len(summary.get("personnel_requirements", [])),
        "estimated_budget": result.get("tender_summary", {}).get("estimated_budget"),
        "boq_rows_count": len(
            (result.get("contractor_evaluations") or [{}])[0].get("boq_comparison", [])
        ),
        "financial_comparison": result.get("financial_comparison", []),
        "risk_summary": result.get("risk_summary", {}),
        "metrics": prog.get("metrics", {}),
    }


def _run_flagship_workflow(client: httpx.Client, demo_root: Path) -> dict[str, Any]:
    """Seed and execute the complete 150-BOQ, 5-contractor flagship hospital workflow."""
    t0 = time.monotonic()
    fdir = demo_root / "hospital_flagship"

    proj_resp = client.post(
        "/api/v2/projects",
        json={
            "name": FLAGSHIP_PROJECT_TITLE,
            "category": "Healthcare & Hospital Construction",
            "procurement_type": "government",
            "description": (
                f"SYNTHETIC DATA — ACADEMIC DEMONSTRATION ONLY. {PROJECT_NAME} ({TENDER_REF}): "
                "INR 120.00 Cr, 150-item BOQ across 10 disciplines, 29-page SBD, 5 contractors."
            ),
            "currency": "INR",
        },
    )
    proj_resp.raise_for_status()
    pid = proj_resp.json()["project_id"]

    # Upload all 9 tender docs
    for f in sorted((fdir / "tender").glob("*")):
        if not f.is_file():
            continue
        dtype = "boq" if f.suffix.lower() in {".xlsx", ".xls", ".csv"} else "tender"
        _upload_file(client, pid, f, dtype)

    ta_t0 = time.monotonic()
    ta_resp = client.post(f"/api/v2/projects/{pid}/tender-analysis", json={})
    ta_resp.raise_for_status()
    ta_data = ta_resp.json()
    ta_elapsed = round(time.monotonic() - ta_t0, 2)
    ta_id = ta_data["tender_analysis_id"]
    summary = ta_data["tender_summary"]

    # Resolve submission deadline conflict while leaving budget conflict clearly documented/resolved
    conflicts = summary.get("tender_conflicts", [])
    conflict_actions = []
    for conf in conflicts:
        topic = str(conf.get("topic", "")).lower()
        cid_conf = conf["conflict_id"]
        vals = conf.get("values") or []
        if "date" in topic or "deadline" in topic:
            chosen = next(
                (v for v in vals if "29-07-2026" in v), vals[-1] if vals else "29-07-2026"
            )
            r = client.patch(
                f"/api/v2/tender-analyses/{ta_id}/conflicts/{cid_conf}",
                json={
                    "resolution_status": "resolved",
                    "selected_value": chosen,
                    "reviewer_notes": "Corrigendum-01 extends bid submission deadline to 29-07-2026.",
                },
            )
            if r.status_code == 200:
                conflict_actions.append(
                    {"conflict_id": cid_conf, "topic": topic, "action": "resolved", "value": chosen}
                )
        else:
            chosen = next(
                (v for v in vals if "1200000000" in v or "120,00" in v), vals[-1] if vals else ""
            )
            if chosen:
                r = client.patch(
                    f"/api/v2/tender-analyses/{ta_id}/conflicts/{cid_conf}",
                    json={
                        "resolution_status": "resolved",
                        "selected_value": chosen,
                        "reviewer_notes": "Confirmed Employer BOQ baseline Rs. 120,00,00,000/-.",
                    },
                )
                if r.status_code == 200:
                    conflict_actions.append(
                        {
                            "conflict_id": cid_conf,
                            "topic": topic,
                            "action": "resolved",
                            "value": chosen,
                        }
                    )

    app_resp = client.post(f"/api/v2/tender-analyses/{ta_id}/approve", json={})
    app_resp.raise_for_status()
    approved_summary = app_resp.json()["tender_summary"]

    # Create & upload all 5 flagship contractors
    ctr_map: dict[str, str] = {}
    restricted_b_doc_id = None
    for prof in CONTRACTOR_PROFILES:
        cr = client.post(f"/api/v2/projects/{pid}/contractors", json={"name": prof["name"]})
        cr.raise_for_status()
        cid = cr.json()["contractor_id"]
        ctr_map[prof["folder"]] = cid
        cdir = fdir / "contractors" / prof["folder"]
        for f in sorted(cdir.glob("*")):
            if not f.is_file():
                continue
            dtype = "boq" if f.suffix.lower() in {".xlsx", ".xls", ".csv"} else "bid"
            is_restr = prof["folder"].startswith("B_") and dtype == "boq"
            up = _upload_file(client, pid, f, dtype, cid, stage_restricted=is_restr)
            if is_restr:
                restricted_b_doc_id = up["document_id"]
        sup_dir = cdir / "supporting_evidence"
        if sup_dir.exists():
            for sf in sorted(sup_dir.glob("*")):
                if sf.is_file():
                    _upload_file(client, pid, sf, "supporting", cid)

    stage_lock_403_verified = False
    if restricted_b_doc_id:
        chk = client.get(f"/api/v2/documents/{restricted_b_doc_id}/content")
        stage_lock_403_verified = chk.status_code == 403

    unlock_resp = client.post(
        f"/api/v2/projects/{pid}/stages/unlock-financial",
        json={
            "technical_responsiveness_confirmed": True,
            "reviewer_notes": (
                "Technical evaluations logged across 5 bidders; financial stage unlocked for matrix review."
            ),
        },
    )
    unlock_resp.raise_for_status()

    ev_t0 = time.monotonic()
    ev_resp = client.post(f"/api/v2/projects/{pid}/evaluate", json={"tender_analysis_id": ta_id})
    ev_resp.raise_for_status()
    run_id = ev_resp.json()["analysis_id"]
    prog = _wait_for_run(client, run_id, timeout_s=3600.0)
    ev_elapsed = round(time.monotonic() - ev_t0, 2)

    # Evaluate AST Bid Capacity Formula cleanly via /formulas/{fid}/evaluate (keeping E's B missing!)
    formula_evaluations: dict[str, Any] = {}
    formula_id = (
        approved_summary["formulas"][0]["formula_id"] if approved_summary.get("formulas") else None
    )
    if formula_id:
        for prof in CONTRACTOR_PROFILES:
            cid = ctr_map[prof["folder"]]
            inputs: dict[str, str] = {
                "A": str(prof["bid_cap_A"]),
                "N": "2.0",
            }
            if prof["bid_cap_B"] is not None:
                inputs["B"] = str(prof["bid_cap_B"])
            fe_resp = client.post(
                f"/api/v2/analyses/{run_id}/contractors/{cid}/formulas/{formula_id}/evaluate",
                json={
                    "inputs": inputs,
                    "threshold": str(prof["target_quote"]),
                    "reviewer_notes": "Assessed Bid Capacity from CA Financial Form FIN-1.",
                },
            )
            if fe_resp.status_code == 200:
                formula_evaluations[prof["folder"]] = fe_resp.json().get("formula_result")

    # Fetch full result & log one human finding review interaction on Contractor B
    full_res = client.get(f"/api/v2/analyses/{run_id}")
    full_res.raise_for_status()
    analysis = full_res.json()

    reviewed_finding_id = None
    b_cid = ctr_map["B_apexbuild_engineering"]
    for ce in analysis.get("contractor_evaluations", []):
        if ce["contractor_id"] == b_cid:
            for fd in ce.get("criterion_findings", []):
                if fd.get("status") in {"Deviation", "Insufficient Evidence"}:
                    rev_resp = client.post(
                        f"/api/v2/findings/{fd['finding_id']}/review",
                        json={
                            "status": fd["status"],
                            "requires_human_review": False,
                            "reviewer_notes": "Committee verified non-compliance against SBD requirements.",
                            "clarification_question": "Confirm omission of MGPS & M30 concrete.",
                        },
                    )
                    if rev_resp.status_code == 200:
                        reviewed_finding_id = fd["finding_id"]
                    break

    # Reload final result after AST + finding review
    final_res = client.get(f"/api/v2/analyses/{run_id}")
    final_res.raise_for_status()
    final_payload = final_res.json()

    return {
        "project_id": pid,
        "project_name": FLAGSHIP_PROJECT_TITLE,
        "tender_analysis_id": ta_id,
        "analysis_run_id": run_id,
        "run_status": prog.get("status"),
        "stage_lock_403_verified": stage_lock_403_verified,
        "tender_analysis_seconds": ta_elapsed,
        "evaluation_seconds": ev_elapsed,
        "total_seconds": round(time.monotonic() - t0, 2),
        "contractor_ids": ctr_map,
        "conflicts_detected": len(conflicts),
        "conflict_actions": conflict_actions,
        "equipment_count": len(approved_summary.get("equipment_requirements", [])),
        "personnel_count": len(approved_summary.get("personnel_requirements", [])),
        "formula_evaluations": formula_evaluations,
        "reviewed_finding_id": reviewed_finding_id,
        "estimated_budget": final_payload.get("tender_summary", {}).get("estimated_budget"),
        "boq_rows_count": len(
            (final_payload.get("contractor_evaluations") or [{}])[0].get("boq_comparison", [])
        ),
        "financial_comparison": final_payload.get("financial_comparison", []),
        "risk_summary": final_payload.get("risk_summary", {}),
        "metrics": prog.get("metrics", {}),
        "contractor_evaluations_summary": [
            {
                "contractor_id": c["contractor_id"],
                "contractor_name": c.get("contractor_profile", {}).get("contractor_name"),
                "quoted_amount": c.get("financial_summary", {}).get("quoted_amount"),
                "computed_boq_total": c.get("financial_summary", {}).get("computed_boq_total"),
                "criteria_count": len(c.get("criterion_findings", [])),
                "scope_count": len(c.get("scope_findings", [])),
                "equipment_count": len(c.get("equipment_findings", [])),
                "personnel_count": len(c.get("personnel_findings", [])),
                "missing_documents": c.get("contractor_profile", {}).get("missing_documents", []),
                "risk_count": len(c.get("risks", [])),
            }
            for c in final_payload.get("contractor_evaluations", [])
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed IntelliBid synthetic demo datasets cleanly.")
    parser.add_argument("--api-base", default="http://127.0.0.1:8000")
    parser.add_argument("--skip-reset", action="store_true")
    parser.add_argument("--only", choices=["all", "mini", "flagship"], default="all")
    args = parser.parse_args()

    demo_root = ROOT / "data" / "demo"
    if not args.skip_reset:
        reset_info = reset_demo_projects()
        print("Reset summary:", json.dumps(reset_info))

    results: dict[str, Any] = {}
    with httpx.Client(base_url=args.api_base, timeout=httpx.Timeout(1800.0)) as client:
        health = client.get("/api/v2/health")
        health.raise_for_status()
        results["health"] = health.json()

        if args.only in {"all", "mini"}:
            print("Seeding & evaluating Live Mini dataset via live Ollama...")
            results["live_mini"] = _run_mini_workflow(client, demo_root)

        if args.only in {"all", "flagship"}:
            print("Seeding & evaluating Flagship Hospital dataset (5 contractors, 150 BOQ)...")
            results["hospital_flagship"] = _run_flagship_workflow(client, demo_root)

    pres_dir = demo_root / "hospital_flagship" / "presentation"
    pres_dir.mkdir(parents=True, exist_ok=True)
    out_file = pres_dir / "live_run_results.json"
    if args.skip_reset and out_file.exists():
        try:
            prev = json.loads(out_file.read_text(encoding="utf-8"))
            if isinstance(prev, dict):
                results = {**prev, **results}
        except Exception:
            pass
    out_file.write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
    print(f"Saved live evaluation report JSON to {out_file}")
    print(json.dumps(results, indent=2, default=str))


if __name__ == "__main__":
    main()
