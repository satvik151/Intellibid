"""Deterministic technical specification extraction and operator-aware evaluation."""

from __future__ import annotations

import re
import uuid
from decimal import Decimal
from typing import Any

from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference
from core.contracts_v2_eval import CriterionFinding, EvaluationCriterion, EvaluationStatus
from core.evaluation.evidence_confidence import assess_finding_evidence

_CONCRETE_GRADE_RE = re.compile(r"\b(M\s?\d{2,3})\b", re.IGNORECASE)
_STEEL_GRADE_RE = re.compile(r"\b(Fe\s?\d{3}[A-Z]?)\b", re.IGNORECASE)
_REPLACED_CLAUSE_RE = re.compile(
    r"(?:instead\s+of|in\s+lieu\s+of|against\s+tender|replacing|vice)\s+[^\.;\n]+",
    re.IGNORECASE,
)
_LENGTH_DIM_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(mm|cm|m|inch|in)\b",
    re.IGNORECASE,
)
_STRENGTH_RE = re.compile(
    r"(?:compressive|flexural)?\s*(?:strength)?\s*[><=]?\s*(\d+(?:\.\d+)?)\s*(mpa|n/mm2|n/mm²)",
    re.IGNORECASE,
)
_COMP_STRENGTH_RE = re.compile(
    r"compressive\s+strength[^\d]{0,15}(\d+(?:\.\d+)?)\s*(mpa|n/mm2)",
    re.IGNORECASE,
)
_FLEX_STRENGTH_RE = re.compile(
    r"flexural\s+strength[^\d]{0,15}(\d+(?:\.\d+)?)\s*(mpa|n/mm2)",
    re.IGNORECASE,
)
_CAP_CUM_HR_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:m3/h(?:r|our)?|cum/hr)\b", re.IGNORECASE)
_POWER_KW_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(kw|mw|kva|kv|hp|amp)\b", re.IGNORECASE)
_FIRE_MIN_RE = re.compile(r"fire[^\d]{0,25}(\d+(?:\.\d+)?)\s*(?:min|minutes?)", re.IGNORECASE)
_PRESSURE_BAR_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*bar\b", re.IGNORECASE)
_STANDARD_RE = re.compile(
    r"\b((?:IS|IRC|EN|DIN|ISO|ASTM|EAD)\s*[-:]?\s*\d+(?:[-:]\d+){0,2})\b",
    re.IGNORECASE,
)

_COMPATIBLE_CAP_UNITS = {"cum/hr", "m3/hr", "m3/hour", "m3/h"}
_INCOMPATIBLE_POWER_UNITS = {"kw", "mw", "kva", "kv", "hp", "amp"}


def _strip_replaced_targets(text: str) -> str:
    """Remove 'instead of <tender spec>' clauses so substituted specs aren't misread as offered."""
    return _REPLACED_CLAUSE_RE.sub(" ", text)


def _to_mm(val: Decimal, unit: str) -> Decimal:
    """Convert linear dimensions cleanly into millimeters."""
    u = unit.lower()
    if u == "mm":
        return val
    if u == "cm":
        return val * Decimal("10")
    if u == "m":
        return val * Decimal("1000")
    if u in {"inch", "in"}:
        return val * Decimal("25.4")
    return val


def extract_comparable_specs(text: str, *, for_contractor: bool = False) -> dict[str, Any]:
    """Extract normalized comparable engineering specifications from text."""
    cleaned = _strip_replaced_targets(text) if for_contractor else text

    concrete_grades = [
        f"M{re.sub(r'\\D', '', m.group(1))}" for m in _CONCRETE_GRADE_RE.finditer(cleaned)
    ]
    steel_grades = [
        re.sub(r"\s+", "", m.group(1)).upper().replace("FE", "Fe")
        for m in _STEEL_GRADE_RE.finditer(cleaned)
    ]
    comp_strengths = [Decimal(m.group(1)) for m in _COMP_STRENGTH_RE.finditer(cleaned)]
    flex_strengths = [Decimal(m.group(1)) for m in _FLEX_STRENGTH_RE.finditer(cleaned)]
    general_strengths = [Decimal(m.group(1)) for m in _STRENGTH_RE.finditer(cleaned)]
    cap_cum_hr = [Decimal(m.group(1)) for m in _CAP_CUM_HR_RE.finditer(cleaned)]
    power_units = [
        (Decimal(m.group(1)), m.group(2).lower()) for m in _POWER_KW_RE.finditer(cleaned)
    ]
    dims_mm = [_to_mm(Decimal(m.group(1)), m.group(2)) for m in _LENGTH_DIM_RE.finditer(cleaned)]
    fire_mins = [Decimal(m.group(1)) for m in _FIRE_MIN_RE.finditer(cleaned)]
    pressures = [Decimal(m.group(1)) for m in _PRESSURE_BAR_RE.finditer(cleaned)]
    standards = list(
        dict.fromkeys(" ".join(m.group(1).upper().split()) for m in _STANDARD_RE.finditer(cleaned))
    )

    return {
        "concrete_grades": list(dict.fromkeys(concrete_grades)),
        "steel_grades": list(dict.fromkeys(steel_grades)),
        "compressive_strength_mpa": comp_strengths or general_strengths,
        "flexural_strength_mpa": flex_strengths,
        "capacity_cum_hr": cap_cum_hr,
        "power_ratings": power_units,
        "dimensions_mm": dims_mm,
        "fire_rating_minutes": fire_mins,
        "pressure_bar": pressures,
        "standards": standards,
    }


def _extract_grade_number(grade_str: str) -> Decimal | None:
    digits = re.sub(r"\D", "", grade_str)
    return Decimal(digits) if digits else None


def _compare_values(
    expected_num: Decimal,
    observed_num: Decimal,
    op: str,
    *,
    expected_label: str,
    observed_label: str,
    evidence: list[SourceReference],
    criterion: EvaluationCriterion,
    contractor_id: str,
    incomplete_processing: bool,
) -> CriterionFinding:
    """Apply exact comparison operator without assuming higher always meets exact requirements."""
    if op == "equal":
        meets = observed_num == expected_num
        verb = "matches" if meets else "differs from exact requirement"
    elif op == "minimum":
        meets = observed_num >= expected_num
        verb = "meets minimum" if meets else "is below minimum"
    elif op == "maximum":
        meets = observed_num <= expected_num
        verb = "is within maximum limit" if meets else "exceeds maximum limit"
    else:
        meets = observed_num == expected_num
        verb = "matches" if meets else "does not match"

    status: EvaluationStatus = "Meets Requirement" if meets else "Deviation"
    return assess_finding_evidence(
        CriterionFinding(
            finding_id=f"find_{uuid.uuid4().hex[:10]}",
            criterion_id=criterion.criterion_id,
            contractor_id=contractor_id,
            category=criterion.category,
            status=status,
            expected_value=expected_label,
            observed_value=observed_label,
            reason=(
                f"Deterministic specification check: '{observed_label}' {verb} '{expected_label}'."
            ),
            evidence=evidence,
            requires_human_review=not meets,
            clarification_question=(
                None
                if meets
                else (
                    f"Please clarify specification '{observed_label}' "
                    f"against required '{expected_label}'."
                )
            ),
        ),
        has_deterministic_rule_agreement=True,
        incomplete_processing=incomplete_processing,
    )


def evaluate_specification_criterion(
    *,
    criterion: EvaluationCriterion,
    contractor_id: str,
    contractor_docs: list[ParsedDocument],
    candidate_segments: list[ParsedSegment],
    incomplete_processing: bool = False,
) -> CriterionFinding | None:
    """Deterministically evaluate comparable technical specifications when possible.

    Returns None when the criterion is purely narrative or has no comparable spec token,
    allowing the semantic evaluation stage to handle narrative judgments cleanly.
    """
    crit_text = f"{criterion.title} {criterion.description} {criterion.expected_value or ''}"
    crit_specs = extract_comparable_specs(crit_text, for_contractor=False)
    op = criterion.comparison_operator or "equal"
    if op == "semantic":
        op = "equal"

    segs_to_check = candidate_segments or [s for d in contractor_docs for s in d.text_segments]

    # 1. Concrete grade (e.g. M30 vs M25/M35)
    if crit_specs["concrete_grades"]:
        exp_grade = crit_specs["concrete_grades"][0]
        exp_num = _extract_grade_number(exp_grade)
        observed_hits: list[tuple[str, SourceReference]] = []
        for seg in segs_to_check:
            seg_specs = extract_comparable_specs(seg.text, for_contractor=True)
            for g in seg_specs["concrete_grades"]:
                observed_hits.append((g, seg.source))
        unique_grades = list(dict.fromkeys(g for g, _ in observed_hits))
        if len(unique_grades) > 1:
            return assess_finding_evidence(
                CriterionFinding(
                    finding_id=f"find_{uuid.uuid4().hex[:10]}",
                    criterion_id=criterion.criterion_id,
                    contractor_id=contractor_id,
                    category=criterion.category,
                    status="Requires Review",
                    expected_value=exp_grade,
                    observed_value=", ".join(unique_grades),
                    reason=(
                        f"Conflicting concrete grades ({', '.join(unique_grades)}) detected "
                        "across contractor excerpts; human verification required."
                    ),
                    evidence=[src for _, src in observed_hits[:3]],
                    requires_human_review=True,
                    clarification_question=(
                        f"Confirm single proposed concrete grade (required {exp_grade})."
                    ),
                ),
                has_deterministic_rule_agreement=True,
                incomplete_processing=incomplete_processing,
            )
        if len(unique_grades) == 1 and exp_num is not None:
            obs_grade = unique_grades[0]
            obs_num = _extract_grade_number(obs_grade)
            if obs_num is not None:
                return _compare_values(
                    exp_num,
                    obs_num,
                    op,
                    expected_label=exp_grade,
                    observed_label=obs_grade,
                    evidence=[src for _, src in observed_hits[:2]],
                    criterion=criterion,
                    contractor_id=contractor_id,
                    incomplete_processing=incomplete_processing,
                )

    # 2. Steel grade (Fe415 / Fe500 / Fe550)
    if crit_specs["steel_grades"]:
        exp_steel = crit_specs["steel_grades"][0]
        exp_num = _extract_grade_number(exp_steel)
        obs_hits: list[tuple[str, SourceReference]] = []
        for seg in segs_to_check:
            for g in extract_comparable_specs(seg.text, for_contractor=True)["steel_grades"]:
                obs_hits.append((g, seg.source))
        unique_steel = list(dict.fromkeys(g for g, _ in obs_hits))
        if len(unique_steel) == 1 and exp_num is not None:
            obs_s = unique_steel[0]
            obs_num = _extract_grade_number(obs_s)
            if obs_num is not None:
                return _compare_values(
                    exp_num,
                    obs_num,
                    op,
                    expected_label=exp_steel,
                    observed_label=obs_s,
                    evidence=[src for _, src in obs_hits[:2]],
                    criterion=criterion,
                    contractor_id=contractor_id,
                    incomplete_processing=incomplete_processing,
                )

    # 3. Equipment capacity (cum/hr vs incompatible units like kW)
    exp_unit_norm = (criterion.expected_unit or "").strip().lower()
    if crit_specs["capacity_cum_hr"] or exp_unit_norm in _COMPATIBLE_CAP_UNITS:
        exp_val = (
            crit_specs["capacity_cum_hr"][0]
            if crit_specs["capacity_cum_hr"]
            else Decimal(str(criterion.expected_value))
        )
        cum_hits: list[tuple[Decimal, SourceReference]] = []
        incompat_hits: list[tuple[str, SourceReference]] = []
        for seg in segs_to_check:
            sp = extract_comparable_specs(seg.text, for_contractor=True)
            for v in sp["capacity_cum_hr"]:
                cum_hits.append((v, seg.source))
            if not sp["capacity_cum_hr"]:
                for pval, punit in sp["power_ratings"]:
                    if punit in _INCOMPATIBLE_POWER_UNITS:
                        incompat_hits.append((f"{pval} {punit}", seg.source))
        if cum_hits and not incompat_hits:
            obs_vals = {v for v, _ in cum_hits}
            if len(obs_vals) == 1:
                obs_v = next(iter(obs_vals))
                return _compare_values(
                    exp_val,
                    obs_v,
                    criterion.comparison_operator or "minimum",
                    expected_label=f"{exp_val} cum/hr",
                    observed_label=f"{obs_v} cum/hr",
                    evidence=[src for _, src in cum_hits[:2]],
                    criterion=criterion,
                    contractor_id=contractor_id,
                    incomplete_processing=incomplete_processing,
                )
        if incompat_hits:
            labels = ", ".join(lbl for lbl, _ in incompat_hits[:2])
            return assess_finding_evidence(
                CriterionFinding(
                    finding_id=f"find_{uuid.uuid4().hex[:10]}",
                    criterion_id=criterion.criterion_id,
                    contractor_id=contractor_id,
                    category=criterion.category,
                    status="Requires Review",
                    expected_value=f"{exp_val} {criterion.expected_unit or 'cum/hr'}",
                    observed_value=labels,
                    reason=(
                        f"Incompatible unit reported ({labels} vs required cum/hr); "
                        "cannot convert units deterministically."
                    ),
                    evidence=[src for _, src in incompat_hits[:2]],
                    requires_human_review=True,
                    clarification_question="Confirm volumetric output capacity in cum/hr.",
                ),
                has_deterministic_rule_agreement=True,
                incomplete_processing=incomplete_processing,
            )

    return None
