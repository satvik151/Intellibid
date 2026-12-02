"""Structured conditional eligibility, equipment, and personnel evaluators."""

from __future__ import annotations

import re
import uuid
from decimal import Decimal

from core.contracts_v2 import ParsedSegment, SourceReference
from core.contracts_v2_eval import (
    ConditionNode,
    ContractorProfile,
    CriterionFinding,
    EquipmentRequirement,
    EvaluationStatus,
    PersonnelRequirement,
    ThreeWayStatus,
)
from core.evaluation.evidence_confidence import assess_finding_evidence
from core.financial.calculations import parse_decimal_amount


def three_way_to_v2_status(
    status: ThreeWayStatus, *, incomplete_processing: bool = False
) -> EvaluationStatus:
    """Map deterministic three-way condition outcomes to approved V2 statuses."""
    if status == "Supported":
        return "Meets Requirement"
    if status == "Not Supported":
        return "Deviation"
    return "Requires Review" if incomplete_processing else "Insufficient Evidence"


def _profile_field_decimal(profile: ContractorProfile, field: str | None) -> Decimal | None:
    if not field:
        return None
    mapping = {
        "annual_turnover": profile.annual_turnover,
        "quoted_amount": profile.quoted_amount,
        "years_of_experience": (
            Decimal(str(profile.years_of_experience))
            if profile.years_of_experience is not None
            else None
        ),
        "proposed_duration": (
            Decimal(str(profile.proposed_duration))
            if profile.proposed_duration is not None
            else None
        ),
    }
    return mapping.get(field)


def _match_similar_projects(
    node: ConditionNode, profile: ContractorProfile
) -> tuple[ThreeWayStatus, str]:
    req_count = int(Decimal(node.expected_value or "1"))
    min_val = parse_decimal_amount(node.expected_min) if node.expected_min else None
    cat_needle = (node.field or "").strip().lower()

    if not profile.similar_projects:
        return (
            "Unknown",
            f"No documented similar projects provided for category '{node.field or ''}'.",
        )

    matched = 0
    for proj in profile.similar_projects:
        cat_txt = str(proj.get("category") or proj.get("description") or "").lower()
        if cat_needle and cat_needle not in cat_txt:
            continue
        if min_val is not None:
            raw_v = proj.get("value") or proj.get("amount")
            pv = parse_decimal_amount(str(raw_v)) if raw_v is not None else None
            if pv is None or pv < min_val:
                continue
        if proj.get("certificate") is False:
            continue
        matched += 1

    if matched >= req_count:
        return "Supported", f"Matched {matched} qualifying project(s) >= required {req_count}."
    return (
        "Not Supported",
        f"Matched {matched} qualifying project(s) < required {req_count}.",
    )


def evaluate_condition_tree(
    node: ConditionNode, profile: ContractorProfile
) -> tuple[ThreeWayStatus, str]:
    """Deterministically evaluate a ConditionNode AST with strict Kleene 3-valued logic."""
    if node.op in {"AND", "OR", "alternative"}:
        if not node.children:
            return "Unknown", "Empty composite condition node."
        results = [evaluate_condition_tree(ch, profile) for ch in node.children]
        statuses = [s for s, _ in results]
        reasons = [r for _, r in results]

        if node.op == "AND":
            if "Not Supported" in statuses:
                return "Not Supported", "; ".join(reasons)
            if "Unknown" in statuses:
                return "Unknown", "; ".join(reasons)
            return "Supported", "; ".join(reasons)

        # OR / alternative
        if "Supported" in statuses:
            return "Supported", "; ".join(reasons)
        if "Unknown" in statuses:
            return "Unknown", "; ".join(reasons)
        return "Not Supported", "; ".join(reasons)

    if node.op == "minimum_project_count":
        return _match_similar_projects(node, profile)

    if node.op == "document_presence":
        target = (node.expected_value or node.field or "").lower().strip()
        if not profile.supplied_documents:
            return "Unknown", f"Document list unavailable to verify '{target}'."
        found = any(target in doc.lower() for doc in profile.supplied_documents)
        return (
            ("Supported", f"Document '{target}' found.")
            if found
            else ("Not Supported", f"Document '{target}' missing from supplied documents.")
        )

    observed = _profile_field_decimal(profile, node.field)
    if observed is None:
        return "Unknown", f"No documented value for '{node.field}'."

    if node.op == "minimum" and node.expected_value is not None:
        exp = Decimal(node.expected_value)
        ok = observed >= exp
        return ("Supported" if ok else "Not Supported"), f"{node.field}: {observed} vs min {exp}"

    if node.op == "maximum" and node.expected_value is not None:
        exp = Decimal(node.expected_value)
        ok = observed <= exp
        return ("Supported" if ok else "Not Supported"), f"{node.field}: {observed} vs max {exp}"

    if node.op == "equal" and node.expected_value is not None:
        exp = Decimal(node.expected_value)
        ok = observed == exp
        return ("Supported" if ok else "Not Supported"), f"{node.field}: {observed} == {exp}"

    if node.op == "range":
        low = Decimal(node.expected_min) if node.expected_min is not None else None
        high = Decimal(node.expected_max) if node.expected_max is not None else None
        ok_low = (
            True if low is None else (observed >= low if node.inclusive_min else observed > low)
        )
        ok_high = (
            True if high is None else (observed <= high if node.inclusive_max else observed < high)
        )
        ok = ok_low and ok_high
        return ("Supported" if ok else "Not Supported"), f"{node.field}: {observed} in range"

    return "Unknown", f"Unsupported condition operator '{node.op}'."


def evaluate_equipment_requirements(
    requirements: list[EquipmentRequirement],
    profile: ContractorProfile,
    segments: list[ParsedSegment],
) -> list[CriterionFinding]:
    """Compare tender equipment schedule against explicit contractor evidence only."""
    findings: list[CriterionFinding] = []
    submitted_pool = list(profile.equipment_details) + [
        s.text for s in segments if "equipment" in s.text.lower() or "plant" in s.text.lower()
    ]

    for idx, req in enumerate(requirements, start=1):
        needle = req.name.lower().split("(")[0].strip()
        matches = [txt for txt in submitted_pool if needle in txt.lower()]
        if not matches:
            findings.append(
                assess_finding_evidence(
                    CriterionFinding(
                        finding_id=f"eq_{uuid.uuid4().hex[:8]}",
                        criterion_id=f"equip_{idx}",
                        contractor_id=profile.contractor_id,
                        category="technical",
                        status="Insufficient Evidence",
                        expected_value=f"{req.name} (min {req.min_quantity or 1})",
                        observed_value=None,
                        reason=(
                            f"No documented contractor evidence found for equipment '{req.name}'."
                        ),
                        evidence=[],
                        requires_human_review=True,
                        clarification_question=(
                            f"Provide ownership/deployment evidence for {req.name}."
                        ),
                    ),
                    has_deterministic_rule_agreement=True,
                )
            )
            continue

        joined = " ".join(matches)
        qty_m = re.search(r"(\d+)\s*(?:nos?|units?)", joined, re.IGNORECASE)
        age_m = re.search(r"(\d+(?:\.\d+)?)\s*years?\s*old", joined, re.IGNORECASE)
        qty_ok = True
        if req.min_quantity and qty_m:
            qty_ok = int(qty_m.group(1)) >= req.min_quantity
        age_ok = True
        if req.max_age_years is not None and age_m:
            age_ok = float(age_m.group(1)) <= req.max_age_years

        meets = qty_ok and age_ok
        findings.append(
            assess_finding_evidence(
                CriterionFinding(
                    finding_id=f"eq_{uuid.uuid4().hex[:8]}",
                    criterion_id=f"equip_{idx}",
                    contractor_id=profile.contractor_id,
                    category="technical",
                    status="Meets Requirement" if meets else "Deviation",
                    expected_value=f"{req.name} (min {req.min_quantity or 1})",
                    observed_value=matches[0][:120],
                    reason=(
                        f"Submitted equipment satisfies '{req.name}'."
                        if meets
                        else f"Submitted equipment fails quantity/age threshold for '{req.name}'."
                    ),
                    evidence=[
                        SourceReference(
                            document_id="contractor_profile",
                            filename="bid",
                            source_text=matches[0][:120],
                        )
                    ]
                    if not segments
                    else [s.source for s in segments if needle in s.text.lower()][:2]
                    or list(profile.source_references[:1]),
                    requires_human_review=not meets,
                ),
                has_deterministic_rule_agreement=True,
            )
        )
    return findings


def _matches_qualification_option(option_text: str, candidate_text: str) -> bool:
    """Check whether degree/diploma keyword and optional years of experience match."""
    opt_low = option_text.lower()
    cand_low = candidate_text.lower()
    deg_tokens = [
        tok for tok in ("b.e.", "b.tech", "dip.", "diploma", "b. arch", "degree") if tok in opt_low
    ]
    if deg_tokens and not any(
        tok in cand_low
        or (tok == "dip." and "dip" in cand_low)
        or (tok == "b.e." and "be" in cand_low)
        for tok in deg_tokens
    ):
        return False
    exp_req = re.search(r"(\d+)\s*years?", opt_low)
    exp_obs = re.search(r"(\d+)\s*years?", cand_low)
    if exp_req and exp_obs:
        return int(exp_obs.group(1)) >= int(exp_req.group(1))
    return bool(deg_tokens)


def evaluate_personnel_requirements(
    requirements: list[PersonnelRequirement],
    profile: ContractorProfile,
    segments: list[ParsedSegment],
) -> list[CriterionFinding]:
    """Compare tender personnel schedules (including Or alternatives) against contractor bids."""
    findings: list[CriterionFinding] = []
    pool = list(profile.manpower_details) + [s.text for s in segments]

    for idx, req in enumerate(requirements, start=1):
        role_low = req.role.lower()
        matches = [txt for txt in pool if role_low in txt.lower()]
        if not matches:
            findings.append(
                assess_finding_evidence(
                    CriterionFinding(
                        finding_id=f"pers_{uuid.uuid4().hex[:8]}",
                        criterion_id=f"pers_{idx}",
                        contractor_id=profile.contractor_id,
                        category="experience",
                        status="Insufficient Evidence",
                        expected_value=f"{req.role} ({req.required_count or 1})",
                        observed_value=None,
                        reason=f"No documented personnel submission found for '{req.role}'.",
                        evidence=[],
                        requires_human_review=True,
                    ),
                    has_deterministic_rule_agreement=True,
                )
            )
            continue

        joined = " ".join(matches)
        options = [opt for opt in [req.education or "", *req.alternative_qualifications] if opt]
        qual_ok = (
            True
            if not options
            else any(_matches_qualification_option(opt, joined) for opt in options)
        )
        findings.append(
            assess_finding_evidence(
                CriterionFinding(
                    finding_id=f"pers_{uuid.uuid4().hex[:8]}",
                    criterion_id=f"pers_{idx}",
                    contractor_id=profile.contractor_id,
                    category="experience",
                    status="Meets Requirement" if qual_ok else "Deviation",
                    expected_value=f"{req.role}: {req.education or ''}",
                    observed_value=matches[0][:120],
                    reason=(
                        f"Submitted personnel matches qualification criteria for '{req.role}'."
                        if qual_ok
                        else f"Submitted qualification does not satisfy options for '{req.role}'."
                    ),
                    evidence=list(profile.source_references[:1]),
                    requires_human_review=not qual_ok,
                ),
                has_deterministic_rule_agreement=True,
            )
        )
    return findings
