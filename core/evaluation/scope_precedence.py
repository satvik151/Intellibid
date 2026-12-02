"""Binding scope-coverage precedence resolver: Excluded > Partial > Unclear > Included."""

from __future__ import annotations

from dataclasses import dataclass, field

from core.contracts import Status as FrozenScopeStatus
from core.contracts_v2 import SourceReference

PRECEDENCE_RANK: dict[FrozenScopeStatus, int] = {
    "Excluded": 4,
    "Partial": 3,
    "Unclear": 2,
    "Included": 1,
    "Not Found": 0,
}


@dataclass(slots=True)
class ScopeSignal:
    """Individual scope-coverage evidence signal associated with a source location."""

    status: FrozenScopeStatus
    reason: str
    source: SourceReference | None = None
    is_relevant: bool = True


@dataclass(slots=True)
class ScopeResolution:
    """Resolved scope-coverage finding applying strict binding precedence."""

    status: FrozenScopeStatus
    reason: str
    evidence: list[SourceReference] = field(default_factory=list)
    rule_flags: list[str] = field(default_factory=list)
    requires_human_review: bool = False


def resolve_scope_precedence(
    signals: list[ScopeSignal],
    *,
    incomplete_processing: bool = False,
) -> ScopeResolution:
    """Resolve multiple scope signals using Excluded > Partial > Unclear > Included.

    Rules:
    - Unrelated exclusions (is_relevant=False) never affect the outcome.
    - Relevant evidence prevents assigning Not Found.
    - Incomplete processing never collapses to a valid Not Found.
    """
    relevant = [sig for sig in signals if sig.is_relevant]
    if not relevant:
        if incomplete_processing:
            return ScopeResolution(
                status="Unclear",
                reason=(
                    "Submission processing or retrieval was incomplete; cannot conclude Not Found."
                ),
                evidence=[],
                rule_flags=["INCOMPLETE_PROCESSING"],
                requires_human_review=True,
            )
        return ScopeResolution(
            status="Not Found",
            reason="No relevant statement exists in the successfully processed submission.",
            evidence=[],
            rule_flags=[],
            requires_human_review=False,
        )

    # Filter out Not Found placeholders if any actual relevant statement exists.
    substantive = [sig for sig in relevant if sig.status != "Not Found"]
    if not substantive:
        if incomplete_processing:
            return ScopeResolution(
                status="Unclear",
                reason="Submission processing was incomplete; cannot confirm Not Found.",
                evidence=[sig.source for sig in relevant if sig.source is not None],
                rule_flags=["INCOMPLETE_PROCESSING"],
                requires_human_review=True,
            )
        return ScopeResolution(
            status="Not Found",
            reason=relevant[0].reason,
            evidence=[sig.source for sig in relevant if sig.source is not None],
            rule_flags=[],
            requires_human_review=False,
        )

    distinct_statuses = {sig.status for sig in substantive}
    ordered = sorted(substantive, key=lambda s: PRECEDENCE_RANK[s.status], reverse=True)
    winning_status = ordered[0].status
    all_evidence = [sig.source for sig in substantive if sig.source is not None]

    rule_flags: list[str] = []
    if len(distinct_statuses) > 1:
        rule_flags.append("PRECEDENCE_APPLIED")
        if "Included" in distinct_statuses and (
            "Excluded" in distinct_statuses or "Unclear" in distinct_statuses
        ):
            rule_flags.append("CONTRADICTORY_STATEMENTS")

    reasons = list(dict.fromkeys(sig.reason for sig in ordered if sig.reason))
    combined_reason = " | ".join(reasons)
    needs_review = (
        winning_status in {"Excluded", "Partial", "Unclear"}
        or len(distinct_statuses) > 1
        or incomplete_processing
    )

    return ScopeResolution(
        status=winning_status,
        reason=combined_reason,
        evidence=all_evidence,
        rule_flags=rule_flags,
        requires_human_review=needs_review,
    )
