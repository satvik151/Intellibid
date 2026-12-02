"""Tests for deterministic Decimal financial and timeline calculations."""

from __future__ import annotations

from decimal import Decimal

from core.financial.calculations import (
    check_line_amount,
    compare_durations,
    compute_budget_deviation,
    compute_leveled_cost,
    compute_rate_deviation,
    compute_tax_and_grand_total,
    parse_decimal_amount,
)


def test_parse_decimal_amount_handles_indian_and_currency_formats() -> None:
    """Verify Indian lakh/crore comma formatting and currency parsing."""
    assert parse_decimal_amount("₹1,00,000.50") == Decimal("100000.50")
    assert parse_decimal_amount("1,000.00") == Decimal("1000.00")
    assert parse_decimal_amount("Rs. 10 crore") == Decimal("100000000")
    assert parse_decimal_amount("8.5 lakh") == Decimal("850000")
    assert parse_decimal_amount(None) is None


def test_budget_deviation_and_zero_budget_handling() -> None:
    """Verify exact Decimal budget deviation and safe zero/missing budget handling."""
    dev, pct = compute_budget_deviation(Decimal("11500000.00"), Decimal("10000000.00"))
    assert dev == Decimal("1500000.00")
    assert pct == Decimal("15.00")

    assert compute_budget_deviation(Decimal("500000"), Decimal("0")) == (None, None)
    assert compute_budget_deviation(Decimal("500000"), None) == (None, None)


def test_boq_line_amount_and_discrepancy_detection() -> None:
    """Verify qty * rate calculation and arithmetic discrepancy flagging."""
    computed, diff, is_disc = check_line_amount(
        Decimal("100"), Decimal("450.50"), Decimal("45050.00")
    )
    assert computed == Decimal("45050.00")
    assert diff == Decimal("0.00")
    assert is_disc is False

    computed2, diff2, is_disc2 = check_line_amount(
        Decimal("100"), Decimal("450.50"), Decimal("48000.00")
    )
    assert computed2 == Decimal("45050.00")
    assert diff2 == Decimal("2950.00")
    assert is_disc2 is True


def test_rate_deviation_calculation() -> None:
    """Verify rate difference and percentage deviation."""
    diff, pct = compute_rate_deviation(Decimal("5500"), Decimal("5000"))
    assert diff == Decimal("500")
    assert pct == Decimal("10.00")
    assert compute_rate_deviation(Decimal("5500"), Decimal("0")) == (Decimal("5500"), None)


def test_tax_inclusive_vs_missing_tax_and_leveled_cost() -> None:
    """Verify taxes are never double-counted and unknown adjustments remain unresolved."""
    inc = compute_tax_and_grand_total(
        quoted_amount=Decimal("1180000.00"),
        tax_inclusion="included",
        tax_amount=Decimal("180000.00"),
        discount_amount=Decimal("0"),
        additional_charges=Decimal("0"),
    )
    assert inc["grand_total"] == Decimal("1180000.00")
    assert not inc["warnings"]

    unclear = compute_tax_and_grand_total(
        quoted_amount=Decimal("1000000.00"),
        tax_inclusion="unclear",
        tax_amount=None,
        discount_amount=None,
        additional_charges=None,
    )
    assert unclear["grand_total"] is None
    assert any("tax" in w.lower() for w in unclear["warnings"])

    leveled, unresolved = compute_leveled_cost(
        Decimal("1000000.00"),
        approved_additions=Decimal("50000.00"),
        approved_deductions=Decimal("10000.00"),
        has_unknown_adjustments=False,
    )
    assert leveled == Decimal("1040000.00")
    assert unresolved is False

    leveled_unknown, unresolved_unknown = compute_leveled_cost(
        Decimal("1000000.00"),
        approved_additions=Decimal("50000.00"),
        approved_deductions=None,
        has_unknown_adjustments=True,
    )
    assert leveled_unknown is None
    assert unresolved_unknown is True


def test_timeline_duration_comparisons() -> None:
    """Verify same-unit, excess, missing, and ambiguous month/day timeline comparisons."""
    ok = compare_durations(18, "months", 18, "months")
    assert ok["status"] == "Meets Requirement"

    excess = compare_durations(18, "months", 24, "months")
    assert excess["status"] == "Deviation"
    assert excess["deviation_value"] == 6

    missing = compare_durations(18, "months", None, None)
    assert missing["status"] == "Insufficient Evidence"

    ambiguous = compare_durations(18, "months", 540, "days")
    assert ambiguous["status"] == "Requires Review"
