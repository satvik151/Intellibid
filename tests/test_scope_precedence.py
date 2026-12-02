"""Regression tests for binding scope-coverage precedence: Excluded > Partial > Unclear > Included."""

from __future__ import annotations

import pytest

from core.contracts_v2 import SourceReference
from core.evaluation.scope_precedence import ScopeSignal, resolve_scope_precedence


@pytest.mark.parametrize(
    ("statuses", "expected"),
    [
        (["Included", "Excluded"], "Excluded"),
        (["Partial", "Excluded"], "Excluded"),
        (["Unclear", "Excluded"], "Excluded"),
        (["Included", "Partial"], "Partial"),
        (["Unclear", "Partial"], "Partial"),
        (["Included", "Unclear"], "Unclear"),
        (["Included", "Included"], "Included"),
        (["Included", "Partial", "Unclear", "Excluded"], "Excluded"),
    ],
)
def test_all_pairwise_and_combined_precedence_rules(statuses: list[str], expected: str) -> None:
    """Verify strict precedence Excluded > Partial > Unclear > Included across combinations."""
    signals = [
        ScopeSignal(
            status=st,  # type: ignore[arg-type]
            reason=f"Signal {idx} is {st}",
            source=SourceReference(document_id="d1", filename="bid.pdf", page_no=idx + 1),
            is_relevant=True,
        )
        for idx, st in enumerate(statuses)
    ]
    res = resolve_scope_precedence(signals, incomplete_processing=False)
    assert res.status == expected


def test_unrelated_exclusions_do_not_override_relevant_inclusion() -> None:
    """Verify an exclusion for an unrelated item never flips a relevant Included finding."""
    signals = [
        ScopeSignal(
            status="Included",
            reason="RCC bridge deck concrete included.",
            source=SourceReference(document_id="d1", filename="bid.pdf", page_no=1),
            is_relevant=True,
        ),
        ScopeSignal(
            status="Excluded",
            reason="Landscaping and horticulture excluded by others.",
            source=SourceReference(document_id="d1", filename="bid.pdf", page_no=3),
            is_relevant=False,
        ),
    ]
    res = resolve_scope_precedence(signals, incomplete_processing=False)
    assert res.status == "Included"
    assert len(res.evidence) == 1
    assert res.evidence[0].page_no == 1


def test_contradictory_pages_and_incomplete_processing_never_return_not_found() -> None:
    """Verify cross-page contradictions preserve references and incomplete processing avoids Not Found."""
    contradictory = [
        ScopeSignal(
            status="Included",
            reason="Page 1 includes road signage.",
            source=SourceReference(document_id="d1", filename="bid.pdf", page_no=1),
            is_relevant=True,
        ),
        ScopeSignal(
            status="Excluded",
            reason="Page 5 excludes road signage.",
            source=SourceReference(document_id="d1", filename="bid.pdf", page_no=5),
            is_relevant=True,
        ),
    ]
    res = resolve_scope_precedence(contradictory, incomplete_processing=False)
    assert res.status == "Excluded"
    assert res.requires_human_review is True
    assert {r.page_no for r in res.evidence} == {1, 5}
    assert "CONTRADICTORY_STATEMENTS" in res.rule_flags

    incomplete = resolve_scope_precedence([], incomplete_processing=True)
    assert incomplete.status != "Not Found"
    assert incomplete.status == "Unclear"
    assert incomplete.requires_human_review is True

    valid_missing = resolve_scope_precedence([], incomplete_processing=False)
    assert valid_missing.status == "Not Found"
