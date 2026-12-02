"""Pure deterministic Decimal financial, unit, and timeline calculations."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from core.contracts_v2_eval import TaxInclusion

_MULTIPLIERS: dict[str, Decimal] = {
    "crore": Decimal("10000000"),
    "crores": Decimal("10000000"),
    "cr": Decimal("10000000"),
    "lakh": Decimal("100000"),
    "lakhs": Decimal("100000"),
    "lac": Decimal("100000"),
    "lacs": Decimal("100000"),
    "million": Decimal("1000000"),
    "mn": Decimal("1000000"),
    "thousand": Decimal("1000"),
    "k": Decimal("1000"),
}

_UNIT_SYNONYMS: dict[str, str] = {
    "m": "m",
    "mtr": "m",
    "mtrs": "m",
    "meter": "m",
    "meters": "m",
    "metre": "m",
    "metres": "m",
    "rmt": "m",
    "rm": "m",
    "sqm": "sqm",
    "sq.m": "sqm",
    "m2": "sqm",
    "m²": "sqm",
    "sqmtr": "sqm",
    "cum": "cum",
    "cu.m": "cum",
    "m3": "cum",
    "m³": "cum",
    "cumtr": "cum",
    "nos": "nos",
    "no": "nos",
    "ea": "nos",
    "each": "nos",
    "unit": "nos",
    "units": "nos",
    "pc": "nos",
    "pcs": "nos",
    "kg": "kg",
    "kgs": "kg",
    "mt": "mt",
    "tonne": "mt",
    "tonnes": "mt",
    "ton": "mt",
    "tons": "mt",
    "ls": "ls",
    "lumpsum": "ls",
    "lump sum": "ls",
    "day": "days",
    "days": "days",
    "week": "weeks",
    "weeks": "weeks",
    "wk": "weeks",
    "wks": "weeks",
    "month": "months",
    "months": "months",
    "mo": "months",
    "mos": "months",
    "year": "years",
    "years": "years",
    "yr": "years",
    "yrs": "years",
}

_NUMBER_RE = re.compile(r"[-+]?\d[\d,]*(?:\.\d+)?")
_SUFFIX_RE = re.compile(
    r"\b(crores?|cr|lakhs?|lacs?|million|mn|thousand|k)\b",
    re.IGNORECASE,
)


def parse_decimal_amount(raw: str | int | float | Decimal | None) -> Decimal | None:
    """Parse standard and Indian-formatted currency/numeric values into Decimal."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, Decimal):
        return raw if raw.is_finite() else None
    if isinstance(raw, int):
        return Decimal(raw)
    if isinstance(raw, float):
        return Decimal(str(raw))

    text = str(raw).strip()
    if not text:
        return None

    # Ignore formula strings cleanly so unresolved formulas never masquerade as numbers.
    if text.startswith("="):
        return None

    cleaned = (
        text.replace("₹", "")
        .replace("Rs.", "")
        .replace("Rs", "")
        .replace("INR", "")
        .replace("/-", "")
        .strip()
    )
    match = _NUMBER_RE.search(cleaned)
    if not match:
        return None

    num_str = match.group(0).replace(",", "")
    try:
        value = Decimal(num_str)
    except InvalidOperation:
        return None

    suffix_match = _SUFFIX_RE.search(cleaned[match.end() :])
    if suffix_match:
        mult = _MULTIPLIERS.get(suffix_match.group(1).lower())
        if mult is not None:
            value = value * mult
    return value


def normalize_unit(unit: str | None) -> str | None:
    """Normalize equivalent construction measurement units without unsafe conversions."""
    if unit is None:
        return None
    cleaned = " ".join(unit.strip().lower().split())
    if not cleaned:
        return None
    return _UNIT_SYNONYMS.get(cleaned, cleaned)


def are_units_compatible(unit_a: str | None, unit_b: str | None) -> bool:
    """Return True only when two units are identical after safe synonym normalization."""
    norm_a = normalize_unit(unit_a)
    norm_b = normalize_unit(unit_b)
    if norm_a is None or norm_b is None:
        return False
    return norm_a == norm_b


def compute_budget_deviation(
    quoted_amount: Decimal | None,
    estimated_budget: Decimal | None,
) -> tuple[Decimal | None, Decimal | None]:
    """Return (budget_deviation, budget_deviation_percent) or (None, None) if unavailable."""
    if quoted_amount is None or estimated_budget is None or estimated_budget <= Decimal("0"):
        return None, None
    deviation = quoted_amount - estimated_budget
    pct = ((deviation / estimated_budget) * Decimal("100")).quantize(Decimal("0.01"))
    return deviation, pct


def check_line_amount(
    quantity: Decimal | None,
    rate: Decimal | None,
    submitted_amount: Decimal | None,
    tolerance: Decimal = Decimal("1.00"),
) -> tuple[Decimal | None, Decimal | None, bool]:
    """Compute quantity * rate and compare against submitted_amount within tolerance."""
    if quantity is None or rate is None:
        return None, None, False
    computed = (quantity * rate).quantize(Decimal("0.01"))
    if submitted_amount is None:
        return computed, None, False
    discrepancy = (submitted_amount - computed).quantize(Decimal("0.01"))
    return computed, discrepancy, abs(discrepancy) > tolerance


def compute_rate_deviation(
    contractor_rate: Decimal | None,
    estimated_rate: Decimal | None,
) -> tuple[Decimal | None, Decimal | None]:
    """Compute (rate_difference, rate_difference_percent) when rates are comparable."""
    if contractor_rate is None or estimated_rate is None:
        return None, None
    diff = contractor_rate - estimated_rate
    if estimated_rate <= Decimal("0"):
        return diff, None
    pct = ((diff / estimated_rate) * Decimal("100")).quantize(Decimal("0.01"))
    return diff, pct


def compute_quantity_deviation(
    contractor_quantity: Decimal | None,
    tender_quantity: Decimal | None,
    compatible_units: bool,
) -> Decimal | None:
    """Compute quantity difference only when units are compatible."""
    if not compatible_units or contractor_quantity is None or tender_quantity is None:
        return None
    return contractor_quantity - tender_quantity


def compute_tax_and_grand_total(
    *,
    quoted_amount: Decimal | None,
    tax_inclusion: TaxInclusion,
    tax_amount: Decimal | None,
    discount_amount: Decimal | None,
    additional_charges: Decimal | None,
) -> dict[str, Any]:
    """Separate base, tax, discount, and charges without double-adding inclusive taxes."""
    warnings: list[str] = []
    if quoted_amount is None:
        return {
            "base_amount": None,
            "grand_total": None,
            "warnings": ["Quoted total amount is unavailable."],
        }

    discount = discount_amount or Decimal("0")
    charges = additional_charges or Decimal("0")

    if tax_inclusion == "included":
        base_amount = (quoted_amount - tax_amount) if tax_amount is not None else None
        grand_total = (quoted_amount - discount + charges).quantize(Decimal("0.01"))
        return {
            "base_amount": base_amount,
            "grand_total": grand_total,
            "warnings": warnings,
        }

    if tax_inclusion == "excluded":
        base_amount = quoted_amount
        if tax_amount is None:
            warnings.append(
                "Taxes are excluded from quoted total and tax amount is unspecified; "
                "grand total cannot be finalized without assuming tax rates."
            )
            return {
                "base_amount": base_amount,
                "grand_total": None,
                "warnings": warnings,
            }
        grand_total = (quoted_amount + tax_amount - discount + charges).quantize(Decimal("0.01"))
        return {
            "base_amount": base_amount,
            "grand_total": grand_total,
            "warnings": warnings,
        }

    warnings.append(
        "Tax inclusion status is unclear/unavailable; verify whether GST/taxes are included."
    )
    return {
        "base_amount": None,
        "grand_total": None,
        "warnings": warnings,
    }


def compute_leveled_cost(
    comparable_quoted_amount: Decimal | None,
    *,
    approved_additions: Decimal | None,
    approved_deductions: Decimal | None,
    has_unknown_adjustments: bool = False,
) -> tuple[Decimal | None, bool]:
    """Compute leveled cost only when all approved adjustments are resolved."""
    if (
        comparable_quoted_amount is None
        or has_unknown_adjustments
        or approved_additions is None
        or approved_deductions is None
    ):
        return None, True
    leveled = (comparable_quoted_amount + approved_additions - approved_deductions).quantize(
        Decimal("0.01")
    )
    return leveled, False


def compare_durations(
    required_value: float | None,
    required_unit: str | None,
    proposed_value: float | None,
    proposed_unit: str | None,
) -> dict[str, Any]:
    """Conservatively compare completion durations across compatible units only."""
    if required_value is None or required_unit is None:
        return {
            "status": "Not Applicable",
            "deviation_value": None,
            "unit": None,
            "reason": "No completion duration requirement was specified in the tender.",
            "requires_human_review": False,
        }

    if proposed_value is None or proposed_unit is None:
        return {
            "status": "Insufficient Evidence",
            "deviation_value": None,
            "unit": normalize_unit(required_unit),
            "reason": "Contractor proposed completion duration was not located in submission.",
            "requires_human_review": True,
        }

    req_norm = normalize_unit(required_unit)
    prop_norm = normalize_unit(proposed_unit)

    # Exact deterministic conversions only: weeks<->days (7), years<->months (12).
    # Never assume 30 days == 1 month for contractual deadlines.
    if req_norm == "weeks" and prop_norm == "days":
        req_cmp, prop_cmp, cmp_unit = required_value * 7.0, proposed_value, "days"
    elif req_norm == "days" and prop_norm == "weeks":
        req_cmp, prop_cmp, cmp_unit = required_value, proposed_value * 7.0, "days"
    elif req_norm == "years" and prop_norm == "months":
        req_cmp, prop_cmp, cmp_unit = required_value * 12.0, proposed_value, "months"
    elif req_norm == "months" and prop_norm == "years":
        req_cmp, prop_cmp, cmp_unit = required_value, proposed_value * 12.0, "months"
    elif req_norm == prop_norm:
        req_cmp, prop_cmp, cmp_unit = required_value, proposed_value, req_norm
    else:
        return {
            "status": "Requires Review",
            "deviation_value": None,
            "unit": None,
            "reason": (
                f"Incompatible or ambiguous duration bases: tender specifies "
                f"{required_value:g} {required_unit} while contractor proposes "
                f"{proposed_value:g} {proposed_unit}."
            ),
            "requires_human_review": True,
        }

    diff = round(prop_cmp - req_cmp, 4)
    if diff > 0:
        return {
            "status": "Deviation",
            "deviation_value": int(diff) if diff.is_integer() else diff,
            "unit": cmp_unit,
            "reason": (
                f"Proposed duration ({prop_cmp:g} {cmp_unit}) exceeds required duration "
                f"({req_cmp:g} {cmp_unit}) by {diff:g} {cmp_unit}."
            ),
            "requires_human_review": True,
        }

    return {
        "status": "Meets Requirement",
        "deviation_value": int(diff) if diff.is_integer() else diff,
        "unit": cmp_unit,
        "reason": (
            f"Proposed duration ({prop_cmp:g} {cmp_unit}) satisfies required duration "
            f"({req_cmp:g} {cmp_unit})."
        ),
        "requires_human_review": False,
    }
