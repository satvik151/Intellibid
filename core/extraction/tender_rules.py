"""Generic tender rule, conflict, cross-clause, formula, equipment & stage extractor."""

from __future__ import annotations

import re
import uuid
from decimal import Decimal

from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference
from core.contracts_v2_eval import (
    BOQPricingRule,
    EquipmentRequirement,
    EvaluationCriterion,
    EvaluationStageRule,
    FormulaSpec,
    PersonnelRequirement,
    TenderConflict,
    TenderSummary,
)
from core.financial.normalization import normalize_monetary_text

_TOC_LEADER_RE = re.compile(r"\.{4,}\s*\d+\s*$")
_BLANK_FORM_RE = re.compile(r"_{4,}|\.{6,}")

_ESTIMATE_AMT_RE = re.compile(
    r"(?:amount\s+in\s*\(rs\)|approximate\s+value\s+of\s+work|estimated\s+cost|estimated\s+budget)"
    r"[^\d₹]{0,40}((?:₹|rs\.?|inr)?\s*[\d,]+(?:\.\d+)?(?:\s*/-)?)",
    re.IGNORECASE,
)
_BARE_LARGE_RUPEE_RE = re.compile(r"\b(\d{1,3}(?:,\d{2})*,\d{3}(?:\.\d+)?)\s*(?:/-)?")
_DATE_EVENT_RE = re.compile(
    r"(?P<kind>pre\s*-?\s*bid|submission\s+of\s+bids|opening\s+of\s+(?:technical\s+)?bid)"
    r"[^\d]{0,45}(?P<date>\d{2}[-./]\d{2}[-./]\d{4}(?:\s+(?:at\s+)?\d{1,2}:\d{2}\s*(?:AM|PM))?)",
    re.IGNORECASE,
)
_BID_CAP_RE = re.compile(
    r"available\s+bid\s+capacity\s*=\s*\(?\s*A\s*\*\s*N\s*\*\s*2\s*[-−]\s*B\s*\)?",
    re.IGNORECASE,
)
_DEEMED_RATE_RE = re.compile(
    r"no\s+rate\s+or\s+price\s+is\s+entered.{0,120}?(?:not\s+be\s+paid|deemed\s+covered)",
    re.IGNORECASE | re.DOTALL,
)
_TECH_FIRST_RE = re.compile(
    r'["“]?technical\s+bid["”]?\s+shall\s+be\s+opened\s+first|financial\s+bid.{0,80}responsive',
    re.IGNORECASE | re.DOTALL,
)
_CROSS_REF_RE = re.compile(
    r"\b(Annexure\s*[-–]?\s*[IVX]+|Appendix(?:\s+to\s+ITB)?)\b",
    re.IGNORECASE,
)


def _is_noise_segment(seg: ParsedSegment) -> bool:
    """Ignore Table of Contents dotted leader lines and unfilled blank form lines."""
    txt = seg.text.strip()
    if not txt:
        return True
    if _TOC_LEADER_RE.search(txt):
        return True
    if _BLANK_FORM_RE.search(txt) and len(re.sub(r"[_\.\s:]", "", txt)) < 25:
        return True
    return False


def _detect_conflicts(docs: list[ParsedDocument]) -> list[TenderConflict]:
    """Detect conflicting monetary estimates and submission/opening dates without overwriting."""
    conflicts: list[TenderConflict] = []

    est_candidates: list[tuple[Decimal, str, SourceReference]] = []
    date_candidates: list[tuple[str, str, SourceReference]] = []

    for doc in docs:
        active_est_col: dict[int | None, int | None] = {}
        for seg in doc.text_segments:
            if _is_noise_segment(seg):
                continue
            txt = seg.text
            p_key = seg.source.page_no

            if seg.kind == "table_row":
                cells = [p.strip() for p in txt.split("|")]
                low_cells = [" ".join(c.lower().split()) for c in cells]
                est_idx = next(
                    (
                        i
                        for i, hc in enumerate(low_cells)
                        if any(
                            k in hc
                            for k in (
                                "amount in (rs)",
                                "approximate value of work",
                                "estimated cost",
                                "estimated budget",
                            )
                        )
                    ),
                    None,
                )
                if est_idx is not None:
                    active_est_col[p_key] = est_idx
                elif active_est_col.get(p_key) is not None:
                    col_i = active_est_col[p_key]
                    if col_i is not None and col_i < len(cells):
                        raw_cell = cells[col_i].strip()
                        norm = normalize_monetary_text(raw_cell)
                        if norm.value is not None and norm.value >= Decimal("1000000"):
                            est_candidates.append((norm.value, raw_cell, seg.source))

            for m in _ESTIMATE_AMT_RE.finditer(txt):
                raw_amt = m.group(1)
                norm = normalize_monetary_text(raw_amt)
                if norm.value is not None and norm.value >= Decimal("1000000"):
                    est_candidates.append((norm.value, raw_amt.strip(), seg.source))

            for m_dt in _DATE_EVENT_RE.finditer(txt):
                kind = " ".join(m_dt.group("kind").lower().split())
                dt_str = " ".join(m_dt.group("date").split())
                date_candidates.append((kind, dt_str, seg.source))

    unique_ests = {v: (raw, src) for v, raw, src in est_candidates}
    if len(unique_ests) > 1:
        ordered = sorted(unique_ests.items(), key=lambda x: x[1][1].page_no or 0)
        conflicts.append(
            TenderConflict(
                conflict_id=f"conf_budget_{uuid.uuid4().hex[:8]}",
                topic="estimated_budget",
                classification="contradiction",
                description=(
                    "Multiple differing project estimate amounts found across tender sections."
                ),
                values=[f"Rs. {raw} ({val})" for val, (raw, _) in ordered],
                source_references=[src for _, (_, src) in ordered],
                resolution_status="open",
                requires_human_review=True,
            )
        )

    distinct_dates = list(dict.fromkeys(dt for _, dt, _ in date_candidates))
    if len(distinct_dates) >= 2:
        # Compare normalized DD.MM.YYYY signatures to detect differing submission/opening schedules
        norm_days = {re.sub(r"[-/]", ".", d.split()[0]) for d in distinct_dates}
        if len(norm_days) >= 3:
            conflicts.append(
                TenderConflict(
                    conflict_id=f"conf_date_{uuid.uuid4().hex[:8]}",
                    topic="submission_or_opening_dates",
                    classification="amendment",
                    description=(
                        "Multiple pre-bid / submission / bid-opening dates appear across tender "
                        "pages; verify whether later notice amends earlier schedule."
                    ),
                    values=[f"{k}: {d}" for k, d, _ in date_candidates[:6]],
                    source_references=[src for _, _, src in date_candidates[:6]],
                    resolution_status="open",
                    requires_human_review=True,
                )
            )

    return conflicts


_ANNEX1_HEAD_RE = re.compile(r"\bannexure\s*[-–]?\s*i(?![ivx/])\b", re.IGNORECASE)
_ANNEX2_HEAD_RE = re.compile(r"\bannexure\s*[-–]?\s*ii(?![ivx/])\b", re.IGNORECASE)


def _extract_equipment_from_segments(segments: list[ParsedSegment]) -> list[EquipmentRequirement]:
    """Parse structured equipment schedule rows (e.g. Annexure-I)."""
    reqs: list[EquipmentRequirement] = []
    in_annex = False
    opened_page: int | None = None
    last_doc_id: str | None = None
    for seg in segments:
        if seg.source.document_id != last_doc_id:
            in_annex = False
            opened_page = None
            last_doc_id = seg.source.document_id
        txt = seg.text.strip()
        low = txt.lower()
        if _ANNEX1_HEAD_RE.search(low) and (
            seg.kind == "heading"
            or low.startswith("annexure")
            or low.startswith("list of key plant")
        ):
            in_annex = True
            opened_page = seg.source.page_no
        elif _ANNEX2_HEAD_RE.search(low) or (
            "section 5" in low and (opened_page is None or seg.source.page_no != opened_page)
        ):
            in_annex = False
        if not in_annex or seg.kind != "table_row":
            continue
        parts = [p.strip() for p in txt.split("|") if p.strip()]
        if len(parts) < 3 or any(
            h in low
            for h in (
                "type of equipment",
                "sl.",
                "maximum age",
                "verification checkpoint",
                "parameter | value",
            )
        ):
            continue
        name = parts[1] if parts[0].rstrip(".").isdigit() and len(parts) > 1 else parts[0]
        qty_m = re.search(r"(\d+)\s*nos?", txt, re.IGNORECASE)
        cap_m = re.search(r"minimum\s+capacity\s*[-–:]?\s*([^)\n]+)", txt, re.IGNORECASE)
        age_val: float | None = None
        for p in parts:
            if p.isdigit() and 1 <= int(p) <= 20:
                age_val = float(p)
                break
        if len(name) >= 3 and (qty_m is not None or age_val is not None or cap_m is not None):
            reqs.append(
                EquipmentRequirement(
                    name=name,
                    min_quantity=int(qty_m.group(1)) if qty_m else None,
                    max_age_years=age_val,
                    min_capacity=cap_m.group(1).strip() if cap_m else None,
                    source_references=[seg.source],
                )
            )
    return reqs


def _extract_personnel_from_segments(segments: list[ParsedSegment]) -> list[PersonnelRequirement]:
    """Parse structured key personnel schedule rows including Or alternatives."""
    reqs: list[PersonnelRequirement] = []
    in_annex = False
    opened_page: int | None = None
    last_doc_id: str | None = None
    for seg in segments:
        if seg.source.document_id != last_doc_id:
            in_annex = False
            opened_page = None
            last_doc_id = seg.source.document_id
        txt = seg.text.strip()
        low = txt.lower()
        if _ANNEX2_HEAD_RE.search(low) and (
            seg.kind == "heading" or low.startswith("annexure") or low.startswith("key technical")
        ):
            in_annex = True
            opened_page = seg.source.page_no
        elif ("annexure-iii" in low or "section 4" in low) and (
            opened_page is None or seg.source.page_no != opened_page
        ):
            in_annex = False
        if not in_annex or seg.kind != "table_row":
            continue
        parts = [p.strip() for p in txt.split("|") if p.strip()]
        if len(parts) < 3 or any(h in low for h in ("total", "designation", "parameter | value")):
            continue
        role = parts[1] if parts[0].rstrip(".").isdigit() and len(parts) > 2 else parts[0]
        qual_raw = parts[2] if parts[0].rstrip(".").isdigit() and len(parts) > 2 else parts[1]
        qty_m = re.search(r"(\d+)\s*nos?", txt, re.IGNORECASE)
        qual_opts = [
            q.strip() for q in re.split(r"\bor\b", qual_raw, flags=re.IGNORECASE) if q.strip()
        ]
        if len(role) >= 3 and qual_opts and not qual_raw.startswith("SBD "):
            reqs.append(
                PersonnelRequirement(
                    role=role,
                    required_count=int(qty_m.group(1)) if qty_m else None,
                    education=qual_opts[0],
                    alternative_qualifications=qual_opts[1:],
                    source_references=[seg.source],
                )
            )
    return reqs


def enrich_tender_summary_with_rules(
    summary: TenderSummary,
    docs: list[ParsedDocument],
) -> TenderSummary:
    """Deterministically extract conflicts, formulas, cross-clauses, equipment & stages."""
    all_segments = [s for d in docs for s in d.text_segments if not _is_noise_segment(s)]
    full_lower = "\n".join(s.text.lower() for s in all_segments)

    conflicts = list(summary.tender_conflicts) + _detect_conflicts(docs)

    formulas = list(summary.formulas)
    pricing_rules = list(summary.pricing_rules)
    stages = list(summary.evaluation_stages)
    criteria = list(summary.criteria)

    available_headings: set[str] = set()
    for seg in all_segments:
        up = seg.text.lower()
        if "annexure-i" in up and ("list of key plant" in up or seg.kind == "heading"):
            available_headings.add("annexure-i")
        if "annexure-ii" in up and ("personnel" in up or seg.kind == "heading"):
            available_headings.add("annexure-ii")
        if "appendix to itb" in up:
            available_headings.add("appendix to itb")

    seen_incomplete: set[str] = set()
    for seg in all_segments:
        txt = seg.text
        if _BID_CAP_RE.search(txt) and not any(
            f.expression.replace(" ", "") == "A*N*2-B" for f in formulas
        ):
            has_30_12 = "30/12" in txt
            formulas.append(
                FormulaSpec(
                    formula_id="bid_capacity",
                    name="Assessed Available Bid Capacity",
                    expression="A * N * 2 - B",
                    comparison_operator="minimum",
                    variables={
                        "A": "Max annual civil work value (last 5 years, updated to price level)",
                        "N": "Prescribed completion years (30/12 = 2.5 years for this tender)"
                        if has_30_12
                        else "Prescribed completion period in years",
                        "B": "Existing commitments & ongoing works during N",
                    },
                    unit="INR",
                    notes="30/12 Years (2.5 years) applies specifically to this formula."
                    if has_30_12
                    else None,
                    source_references=[seg.source],
                    review_status="draft",
                )
            )

        if _DEEMED_RATE_RE.search(txt) and not any(
            r.rule_type == "deemed_included_blank_rate" for r in pricing_rules
        ):
            pricing_rules.append(
                BOQPricingRule(
                    rule_id="rule_deemed_included_blank_rate",
                    rule_type="deemed_included_blank_rate",
                    description=(
                        "Items without an entered bidder rate are not separately paid and are "
                        "deemed covered by other quoted BOQ rates (requires human approval)."
                    ),
                    approved=False,
                    source_references=[seg.source],
                )
            )

        if "rate in words will govern" in txt.lower() and not any(
            r.rule_type == "words_govern" for r in pricing_rules
        ):
            pricing_rules.append(
                BOQPricingRule(
                    rule_id="rule_words_govern",
                    rule_type="words_govern",
                    description="Rate in words governs when discrepant with rate in figures.",
                    approved=False,
                    source_references=[seg.source],
                )
            )

        if "unit rate as quoted will govern" in txt.lower() and not any(
            r.rule_type == "unit_rate_governs" for r in pricing_rules
        ):
            pricing_rules.append(
                BOQPricingRule(
                    rule_id="rule_unit_rate_governs",
                    rule_type="unit_rate_governs",
                    description="Quoted unit rate governs over line-item total mismatch.",
                    approved=False,
                    source_references=[seg.source],
                )
            )

        if _TECH_FIRST_RE.search(txt) and not stages:
            stages.extend(
                [
                    EvaluationStageRule(
                        stage_order=1,
                        stage_name="Technical Evaluation & Responsiveness",
                        stage_type="technical",
                        gates_financial_access=True,
                        description=(
                            "Evaluate eligibility, bid security, equipment & personnel first."
                        ),
                        source_references=[seg.source],
                    ),
                    EvaluationStageRule(
                        stage_order=2,
                        stage_name="Financial Bid Evaluation",
                        stage_type="financial",
                        gates_financial_access=False,
                        description=(
                            "Unlocks priced BOQ evaluation only after technical responsiveness."
                        ),
                        source_references=[seg.source],
                    ),
                ]
            )

        for m_ref in _CROSS_REF_RE.finditer(txt):
            ref_lbl = m_ref.group(1).strip()
            norm_lbl = re.sub(r"\s+", "-", ref_lbl.lower())
            target_missing = (
                (
                    "annexure-i" in norm_lbl
                    and "list of key plant" not in full_lower
                    and "annexure-i" not in available_headings
                )
                or (
                    "annexure-ii" in norm_lbl
                    and "personnel" not in full_lower
                    and "annexure-ii" not in available_headings
                )
                or (
                    "appendix" in norm_lbl
                    and "appendix to itb" not in full_lower
                    and "appendix to itb" not in available_headings
                )
            )
            if target_missing and norm_lbl not in seen_incomplete:
                seen_incomplete.add(norm_lbl)
                criteria.append(
                    EvaluationCriterion(
                        criterion_id=f"xref_{len(seen_incomplete)}",
                        category="other",
                        title=f"Cross-Referenced Section ({ref_lbl})",
                        description=(
                            f"Clause references '{ref_lbl}', which was not found in the uploaded "
                            "tender documents; verify completeness before evaluation."
                        ),
                        mandatory=True,
                        criterion_type="complex",
                        comparison_operator="manual_review",
                        referenced_section=ref_lbl,
                        is_incomplete_reference=True,
                        source_references=[seg.source],
                        review_status="draft",
                    )
                )

    equip = summary.equipment_requirements or _extract_equipment_from_segments(all_segments)
    pers = summary.personnel_requirements or _extract_personnel_from_segments(all_segments)

    return summary.model_copy(
        update={
            "tender_conflicts": conflicts,
            "formulas": formulas,
            "pricing_rules": pricing_rules,
            "evaluation_stages": stages,
            "equipment_requirements": equip,
            "personnel_requirements": pers,
            "criteria": criteria,
        }
    )
