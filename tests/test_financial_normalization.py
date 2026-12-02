"""Tests for deterministic Indian/international numerical grounding and correction."""

from __future__ import annotations

from decimal import Decimal

import pytest

from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference
from core.financial.normalization import (
    NormalizedMoneyValue,
    ground_monetary_field,
    normalize_monetary_text,
    parse_grouped_number,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("₹1,00,00,000", Decimal("10000000")),
        ("₹1,00,000", Decimal("100000")),
        ("₹12,50,000", Decimal("1250000")),
        ("2.5 crore", Decimal("25000000")),
        ("75 lakh", Decimal("7500000")),
        ("Rs. 5 crores", Decimal("50000000")),
        ("INR 1,250,000.50", Decimal("1250000.50")),
        ("1.25 Cr", Decimal("12500000")),
        ("2 million", Decimal("2000000")),
        ("1.5 billion", Decimal("1500000000")),
        ("450 thousand", Decimal("450000")),
        ("Rs 25 lac", Decimal("2500000")),
        ("1000.50", Decimal("1000.50")),
    ],
)
def test_normalize_monetary_text_required_cases(raw: str, expected: Decimal) -> None:
    """Verify exact Decimal normalization across Indian and international formats."""
    result = normalize_monetary_text(raw)
    assert isinstance(result, NormalizedMoneyValue)
    assert result.value == expected


@pytest.mark.parametrize(
    "malformed",
    [
        "1,23,45",
        "1,2345,000",
        "12,34,5678",
        "₹",
        "",
        "M30",
        "1,23.45.67",
    ],
)
def test_malformed_monetary_grouping_rejected(malformed: str) -> None:
    """Verify malformed comma groupings and non-monetary designations like M30 are rejected."""
    assert parse_grouped_number(malformed) is None


def test_ground_monetary_field_corrects_wrong_llm_value_from_source() -> None:
    """Verify wrong LLM crore extraction (100000) is corrected to 10000000 from source."""
    doc = ParsedDocument(
        document_id="doc_tender",
        content_hash="h_t",
        parser_version="1.0",
        processing_status="completed",
        text_segments=[
            ParsedSegment(
                segment_id="seg_1",
                text=(
                    "Earnest Money Deposit: Rs. 2,00,000. "
                    "Estimated Budget: ₹1,00,00,000 for two-lane bridge construction."
                ),
                kind="paragraph",
                source=SourceReference(
                    document_id="doc_tender",
                    filename="tender.pdf",
                    page_no=1,
                    source_text="Estimated Budget: ₹1,00,00,000",
                ),
            )
        ],
    )
    ref = SourceReference(
        document_id="doc_tender",
        filename="tender.pdf",
        page_no=1,
        source_text="Estimated Budget: ₹1,00,00,000",
    )

    grounded = ground_monetary_field(
        concept="estimated_budget",
        raw_model_value="100000",
        source_references=[ref],
        parsed_docs=[doc],
        default_currency="INR",
    )
    assert grounded.value == Decimal("10000000")
    assert grounded.was_corrected is True
    assert grounded.raw_model_value == "100000"
    assert grounded.correction_warnings


def test_ground_monetary_field_rejects_unsupported_llm_number_and_flags_conflict() -> None:
    """Verify unsupported LLM numbers are rejected and conflicting numbers flagged."""
    doc = ParsedDocument(
        document_id="doc_tender",
        content_hash="h_t",
        parser_version="1.0",
        processing_status="completed",
        text_segments=[
            ParsedSegment(
                segment_id="seg_1",
                text="Estimated Budget: ₹1,00,00,000 (revised estimate ₹1,20,00,000).",
                kind="paragraph",
                source=SourceReference(
                    document_id="doc_tender",
                    filename="tender.pdf",
                    page_no=1,
                ),
            )
        ],
    )

    # Unsupported value with fabricated document_id -> rejected (value=None, needs review)
    bad_ref = SourceReference(
        document_id="doc_missing",
        filename="fake.pdf",
        page_no=1,
        source_text="Estimated Budget: ₹5,00,00,000",
    )
    unsupported = ground_monetary_field(
        concept="estimated_budget",
        raw_model_value="50000000",
        source_references=[bad_ref],
        parsed_docs=[doc],
    )
    assert unsupported.value is None
    assert unsupported.needs_review is True

    # Conflicting values on same page for estimated_budget -> unresolved.
    conflict_ref = SourceReference(
        document_id="doc_tender",
        filename="tender.pdf",
        page_no=1,
        source_text="Estimated Budget: ₹1,00,00,000 (revised estimate ₹1,20,00,000).",
    )
    conflicting = ground_monetary_field(
        concept="estimated_budget",
        raw_model_value="10000000",
        source_references=[conflict_ref],
        parsed_docs=[doc],
    )
    assert conflicting.value is None
    assert conflicting.needs_review is True
    assert any("conflicting" in w.lower() for w in conflicting.correction_warnings)


def test_ground_monetary_field_recovers_explicit_concept_on_llm_omission() -> None:
    """Verify explicit concept-anchored Indian amounts recover safely when LLM returns None."""
    doc = ParsedDocument(
        document_id="doc_ctr",
        content_hash="h_c",
        parser_version="1.0",
        processing_status="completed",
        text_segments=[
            ParsedSegment(
                segment_id="seg_turn",
                text="Certified annual turnover for last FY: 75 lakh.",
                kind="paragraph",
                source=SourceReference(
                    document_id="doc_ctr",
                    filename="bid.pdf",
                    page_no=1,
                    source_text="Certified annual turnover for last FY: 75 lakh.",
                ),
            )
        ],
    )
    ref = SourceReference(
        document_id="doc_ctr",
        filename="bid.pdf",
        page_no=1,
        source_text="Certified annual turnover for last FY: 75 lakh.",
    )
    recovered = ground_monetary_field(
        concept="annual_turnover",
        raw_model_value=None,
        source_references=[ref],
        parsed_docs=[doc],
        allow_omission_recovery=True,
    )
    assert recovered.value == Decimal("7500000")
    assert any("recovered" in w.lower() for w in recovered.correction_warnings)

    # Without an anchored concept keyword, omission recovery must stay None.
    unanchored = ground_monetary_field(
        concept="estimated_budget",
        raw_model_value=None,
        source_references=[ref],
        parsed_docs=[doc],
        allow_omission_recovery=True,
    )
    assert unanchored.value is None


def test_ground_monetary_field_widens_label_only_source_text_to_verified_page() -> None:
    """Verify grounding succeeds when LLM quotes only the label in field_evidence source_text."""
    doc = ParsedDocument(
        document_id="doc_ctr2",
        content_hash="h_c2",
        parser_version="1.0",
        processing_status="completed",
        text_segments=[
            ParsedSegment(
                segment_id="seg_turn2",
                text="Certified annual turnover for last FY: 75 lakh.",
                kind="paragraph",
                source=SourceReference(
                    document_id="doc_ctr2",
                    filename="bid.pdf",
                    page_no=1,
                    source_text="Certified annual turnover for last FY: 75 lakh.",
                ),
            )
        ],
    )
    label_only_ref = SourceReference(
        document_id="doc_ctr2",
        filename="bid.pdf",
        page_no=1,
        source_text="Certified annual turnover for last FY",
    )
    grounded = ground_monetary_field(
        concept="annual_turnover",
        raw_model_value="7500000",
        source_references=[label_only_ref],
        parsed_docs=[doc],
    )
    assert grounded.value == Decimal("7500000")
    assert grounded.needs_review is False
