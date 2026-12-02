"""Evidence-quality and uncalibrated confidence assessment for V2 findings."""

from __future__ import annotations

from typing import Literal

from core.contracts_v2_eval import CriterionFinding


def assess_finding_evidence(
    finding: CriterionFinding,
    *,
    has_deterministic_rule_agreement: bool = False,
    incomplete_processing: bool = False,
) -> CriterionFinding:
    """Annotate finding rule_flags honestly without fabricating calibrated probabilities.

    For uncalibrated V2 LLM findings, confidence remains None and explicit
    evidence-quality / calibration indicators are appended to rule_flags.
    """
    flags = list(finding.rule_flags)
    flags.append("UNCALIBRATED_CONFIDENCE")

    if finding.evidence:
        flags.append("EVIDENCE_GROUNDED")
        if len(finding.evidence) >= 2:
            flags.append("MULTI_SOURCE_EVIDENCE")
    else:
        flags.append("NO_DIRECT_EVIDENCE")
        if finding.status == "Meets Requirement" and not has_deterministic_rule_agreement:
            finding.requires_human_review = True
            flags.append("UNSUPPORTED_COMPLIANCE_FLAGGED")

    if has_deterministic_rule_agreement:
        flags.append("DETERMINISTIC_RULE_AGREEMENT")

    if incomplete_processing:
        flags.append("INCOMPLETE_PROCESSING")
        finding.requires_human_review = True

    finding.rule_flags = list(dict.fromkeys(flags))
    return finding


def summarize_evidence_quality(
    finding: CriterionFinding,
) -> Literal["strong", "moderate", "weak", "none"]:
    """Categorize qualitative evidence support without claiming probabilistic calibration."""
    if "INCOMPLETE_PROCESSING" in finding.rule_flags and not finding.evidence:
        return "none"
    if finding.evidence and "DETERMINISTIC_RULE_AGREEMENT" in finding.rule_flags:
        return "strong"
    if len(finding.evidence) >= 2:
        return "strong"
    if len(finding.evidence) == 1 or "DETERMINISTIC_RULE_AGREEMENT" in finding.rule_flags:
        return "moderate"
    return "none" if not finding.evidence else "weak"
