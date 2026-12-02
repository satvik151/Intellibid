"""Deterministic Indian & international monetary normalization and source grounding."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, Field

from core.contracts_v2 import ParsedDocument, SourceReference
from core.extraction.evidence import validate_source_references

MonetaryConcept = Literal[
    "estimated_budget",
    "quoted_total",
    "annual_turnover",
    "earnest_money_deposit",
    "bid_security",
    "security_deposit",
    "liquid_assets",
    "retention",
    "taxes",
    "discounts",
    "item_rates",
    "additional_charges",
]

_CONCEPT_KEYWORDS: dict[MonetaryConcept, tuple[str, ...]] = {
    "estimated_budget": (
        "estimated",
        "estimate",
        "budget",
        "put to tender",
        "pac",
        "tender value",
        "cost",
    ),
    "quoted_total": ("quoted", "bid amount", "total price", "offer price", "lump sum", "total"),
    "annual_turnover": ("turnover", "annual", "financial standing", "revenue"),
    "earnest_money_deposit": ("emd", "earnest money"),
    "bid_security": ("bid security", "bid bond"),
    "security_deposit": ("security deposit", "performance security", "performance guarantee"),
    "liquid_assets": ("liquid asset", "solvency", "credit facility", "working capital"),
    "retention": ("retention", "defect liability"),
    "taxes": ("gst", "tax", "duties", "cgst", "sgst", "igst"),
    "discounts": ("discount", "rebate"),
    "item_rates": ("rate", "unit rate"),
    "additional_charges": ("additional", "extra charge", "freight", "handling"),
}

_MULTIPLIERS: dict[str, Decimal] = {
    "billion": Decimal("1000000000"),
    "bn": Decimal("1000000000"),
    "crore": Decimal("10000000"),
    "crores": Decimal("10000000"),
    "cr": Decimal("10000000"),
    "million": Decimal("1000000"),
    "mn": Decimal("1000000"),
    "lakh": Decimal("100000"),
    "lakhs": Decimal("100000"),
    "lac": Decimal("100000"),
    "lacs": Decimal("100000"),
    "thousand": Decimal("1000"),
    "k": Decimal("1000"),
}

_UNFORMATTED_RE = re.compile(r"^[-+]?\d+(?:\.\d+)?$")
_INTL_GROUPED_RE = re.compile(r"^[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?$")
_INDIAN_GROUPED_RE = re.compile(
    r"^[-+]?(?:\d{1,2},\d{2}(?:,\d{2})*,\d{3}|\d{1,2},\d{3}|\d{1,5}(?:,\d{2}){2,},\d{3})(?:\.\d+)?$"
)

# Matches optional currency prefix, number token (grouped or ungrouped), and optional scale word.
_MONETARY_CANDIDATE_RE = re.compile(
    r"(?P<prefix>(?:₹|INR|Rs\.?|USD|\$)\s*)?"
    r"(?P<num>[-+]?\d[\d,]*(?:\.\d+)?)"
    r"(?:\s*(?P<scale>billions?|bn|crores?|cr\.?|millions?|mn|lakhs?|lacs?|thousands?|k))?"
    r"(?:\s*/-)?",
    re.IGNORECASE,
)

_MATERIAL_GRADE_RE = re.compile(r"\b[MG]\d{1,3}\b", re.IGNORECASE)


class NormalizedMoneyValue(BaseModel):
    """Normalized monetary result preserving source provenance and correction audit."""

    value: Decimal | None = None
    currency: str = "INR"
    original_source_string: str | None = None
    raw_model_value: str | None = None
    was_corrected: bool = False
    needs_review: bool = False
    source_references: list[SourceReference] = Field(default_factory=list)
    correction_warnings: list[str] = Field(default_factory=list)


def parse_grouped_number(token: str) -> Decimal | None:
    """Validate Indian or international comma grouping before parsing into Decimal."""
    cleaned = token.strip()
    if not cleaned:
        return None
    # Reject material grades like M30, G40, etc.
    if _MATERIAL_GRADE_RE.fullmatch(cleaned):
        return None
    if "," in cleaned:
        if not (_INDIAN_GROUPED_RE.fullmatch(cleaned) or _INTL_GROUPED_RE.fullmatch(cleaned)):
            return None
        cleaned = cleaned.replace(",", "")
    elif not _UNFORMATTED_RE.fullmatch(cleaned):
        return None

    try:
        dec = Decimal(cleaned)
    except InvalidOperation:
        return None
    return dec if dec.is_finite() else None


def _detect_currency(text: str, default_currency: str = "INR") -> str:
    """Detect explicit currency symbol/code in monetary text."""
    if "₹" in text or re.search(r"\b(?:INR|Rs\.?)\b", text, re.IGNORECASE):
        return "INR"
    if "$" in text or re.search(r"\bUSD\b", text, re.IGNORECASE):
        return "USD"
    return default_currency


def normalize_monetary_text(
    raw: str,
    *,
    default_currency: str = "INR",
) -> NormalizedMoneyValue:
    """Normalize a single monetary expression supporting Indian and international notation."""
    text = raw.strip()
    if not text:
        return NormalizedMoneyValue(
            value=None,
            currency=default_currency,
            original_source_string=raw,
            needs_review=True,
            correction_warnings=["Empty monetary expression."],
        )

    # Strip currency tokens to isolate the numeric + scale expression cleanly.
    stripped = re.sub(r"\b(?:INR|Rs\.|Rs|USD)\b\.?", "", text, flags=re.IGNORECASE)
    stripped = stripped.replace("₹", "").replace("$", "").replace("/-", "").strip()
    if not stripped:
        return NormalizedMoneyValue(
            value=None,
            currency=_detect_currency(text, default_currency),
            original_source_string=raw,
            needs_review=True,
            correction_warnings=[f"No numeric token found in '{raw}'."],
        )

    parts = stripped.split(None, 1)
    num_token = parts[0]
    scale_token = parts[1].strip().rstrip(".").lower() if len(parts) > 1 else ""

    base = parse_grouped_number(num_token)
    if base is None:
        return NormalizedMoneyValue(
            value=None,
            currency=_detect_currency(text, default_currency),
            original_source_string=raw,
            needs_review=True,
            correction_warnings=[f"Malformed monetary grouping or token '{raw}'."],
        )

    if scale_token:
        scale_word = scale_token.split()[0].rstrip(".")
        mult = _MULTIPLIERS.get(scale_word)
        if mult is None:
            return NormalizedMoneyValue(
                value=None,
                currency=_detect_currency(text, default_currency),
                original_source_string=raw,
                needs_review=True,
                correction_warnings=[
                    f"Unrecognized monetary unit/scale '{scale_token}' in '{raw}'."
                ],
            )
        base = base * mult

    return NormalizedMoneyValue(
        value=base,
        currency=_detect_currency(text, default_currency),
        original_source_string=raw,
        needs_review=False,
    )


def _extract_candidates_from_text(
    text: str,
    *,
    default_currency: str = "INR",
) -> list[tuple[int, int, NormalizedMoneyValue]]:
    """Find valid monetary candidates and their character spans inside a source excerpt."""
    candidates: list[tuple[int, int, NormalizedMoneyValue]] = []
    for match in _MONETARY_CANDIDATE_RE.finditer(text):
        start, end = match.span()
        # Ensure we didn't match digits inside a material grade like 'M30' or clause '4.2.1'
        if start > 0 and text[start - 1].isalpha():
            continue
        if end < len(text) and text[end] == "%":
            continue
        num_str = match.group("num")
        scale_str = (match.group("scale") or "").rstrip(".").lower()
        prefix_str = match.group("prefix") or ""

        base = parse_grouped_number(num_str)
        if base is None:
            continue
        if scale_str:
            mult = _MULTIPLIERS.get(scale_str)
            if mult is None:
                continue
            val = base * mult
        else:
            # Without currency prefix or scale word or grouping, require >= 3 digits to avoid
            # confusing page/clause numbers ('1', '2') with monetary values.
            if not prefix_str and "," not in num_str and "." not in num_str and len(num_str) < 3:
                continue
            val = base

        candidates.append(
            (
                start,
                end,
                NormalizedMoneyValue(
                    value=val,
                    currency=_detect_currency(prefix_str or text, default_currency),
                    original_source_string=match.group(0).strip(),
                ),
            )
        )
    return candidates


def _score_candidate_for_concept(
    concept: MonetaryConcept,
    text: str,
    cand_start: int,
    cand_end: int,
) -> int:
    """Score concept keyword proximity around a candidate, rejecting closer other labels."""
    window_start = max(0, cand_start - 70)
    window_end = min(len(text), cand_end + 30)
    preceding = text[window_start:cand_start].lower()
    trailing = text[cand_end:window_end].lower()

    last_own_pos = -1
    for kw in _CONCEPT_KEYWORDS.get(concept, ()):
        pos = preceding.rfind(kw)
        if pos > last_own_pos:
            last_own_pos = pos

    last_other_pos = -1
    for other_concept, other_kws in _CONCEPT_KEYWORDS.items():
        if other_concept == concept:
            continue
        for kw in other_kws:
            pos = preceding.rfind(kw)
            if pos > last_other_pos:
                last_other_pos = pos

    # If a competing concept label is closer immediately before the number, do not claim it.
    if last_other_pos > last_own_pos:
        return 0

    if last_own_pos >= 0:
        distance = len(preceding) - last_own_pos
        return 100 - min(distance, 70)

    for kw in _CONCEPT_KEYWORDS.get(concept, ()):
        if kw in trailing:
            return 10
    return 0


def _claimed_by_other_concept(
    concept: MonetaryConcept,
    text: str,
    cand_start: int,
    cand_end: int,
) -> bool:
    """Return True if a candidate is clearly labeled as a different monetary concept."""
    window_start = max(0, cand_start - 70)
    window_end = min(len(text), cand_end + 30)
    window = text[window_start:window_end].lower()
    for other_concept, kws in _CONCEPT_KEYWORDS.items():
        if other_concept == concept:
            continue
        if any(kw in window for kw in kws):
            return True
    return False


def _collect_evidence_text(
    valid_refs: list[SourceReference],
    parsed_docs: list[ParsedDocument],
    *,
    default_currency: str = "INR",
) -> list[tuple[SourceReference, str]]:
    """Retrieve actual parsed text corresponding to each validated SourceReference."""
    docs_by_id = {d.document_id: d for d in parsed_docs}
    collected: list[tuple[SourceReference, str]] = []
    for ref in valid_refs:
        if ref.source_text and _extract_candidates_from_text(
            ref.source_text, default_currency=default_currency
        ):
            collected.append((ref, ref.source_text))
            continue
        doc = docs_by_id.get(ref.document_id)
        if doc is None:
            if ref.source_text:
                collected.append((ref, ref.source_text))
            continue
        segs = doc.text_segments
        if ref.page_no is not None:
            segs = [s for s in segs if s.source.page_no == ref.page_no]
        elif ref.sheet_name is not None or ref.row_start is not None:
            segs = [
                s
                for s in segs
                if (ref.sheet_name is None or s.source.sheet_name == ref.sheet_name)
                and (ref.row_start is None or s.source.row_start == ref.row_start)
            ]
        if ref.source_text:
            needle = ref.source_text.strip().lower()
            matching_segs = [s for s in segs if needle in s.text.lower()]
            if matching_segs:
                segs = matching_segs
        joined = " ".join(s.text for s in segs)
        if joined:
            collected.append((ref, joined))
        elif ref.source_text:
            collected.append((ref, ref.source_text))
    return collected


def ground_monetary_field(
    *,
    concept: MonetaryConcept,
    raw_model_value: str | float | Decimal | None,
    source_references: list[SourceReference],
    parsed_docs: list[ParsedDocument],
    default_currency: str = "INR",
    allow_omission_recovery: bool = False,
) -> NormalizedMoneyValue:
    """Deterministically normalize and verify an LLM monetary value against source text."""
    raw_str = str(raw_model_value).strip() if raw_model_value is not None else None
    valid_refs, ref_warnings = validate_source_references(source_references, parsed_docs)

    if not valid_refs:
        if raw_str is not None:
            return NormalizedMoneyValue(
                value=None,
                currency=default_currency,
                raw_model_value=raw_str,
                needs_review=True,
                source_references=[],
                correction_warnings=[
                    *ref_warnings,
                    (
                        f"Rejected unverified LLM value '{raw_str}' for {concept}: "
                        "no valid source reference."
                    ),
                ],
            )
        return NormalizedMoneyValue(
            value=None,
            currency=default_currency,
            raw_model_value=None,
            needs_review=False,
            source_references=[],
            correction_warnings=ref_warnings,
        )

    evidence_texts = _collect_evidence_text(
        valid_refs, parsed_docs, default_currency=default_currency
    )
    matched_candidates: list[tuple[int, NormalizedMoneyValue, SourceReference]] = []

    for ref, excerpt in evidence_texts:
        cands = _extract_candidates_from_text(excerpt, default_currency=default_currency)
        if not cands:
            continue
        scored = [
            (_score_candidate_for_concept(concept, excerpt, start, end), cand)
            for start, end, cand in cands
        ]
        positive = [(s, cand) for s, cand in scored if s > 0]
        if positive:
            for s, cand in positive:
                matched_candidates.append((s, cand, ref))
        elif len(cands) == 1 and not (raw_str is None and allow_omission_recovery):
            start, end, cand = cands[0]
            if not _claimed_by_other_concept(concept, excerpt, start, end):
                matched_candidates.append((0, cand, ref))

    if not matched_candidates:
        if raw_str is None and allow_omission_recovery:
            return NormalizedMoneyValue(
                value=None,
                currency=default_currency,
                raw_model_value=None,
                needs_review=False,
                source_references=[],
                correction_warnings=ref_warnings,
            )
        return NormalizedMoneyValue(
            value=None,
            currency=default_currency,
            raw_model_value=raw_str,
            needs_review=True,
            source_references=valid_refs,
            correction_warnings=[
                *ref_warnings,
                f"Could not unambiguously identify a verified source number for {concept}.",
            ],
        )

    unique_values = {
        cand.value: cand for _, cand, _ in matched_candidates if cand.value is not None
    }
    if len(unique_values) > 1:
        vals_str = ", ".join(str(v) for v in sorted(unique_values))
        return NormalizedMoneyValue(
            value=None,
            currency=default_currency,
            raw_model_value=raw_str,
            needs_review=True,
            source_references=valid_refs,
            correction_warnings=[
                *ref_warnings,
                f"Conflicting values found for {concept}: {vals_str}. Human review required.",
            ],
        )

    verified = next(iter(unique_values.values()))
    parsed_raw = normalize_monetary_text(raw_str).value if raw_str else None
    was_corrected = parsed_raw is not None and parsed_raw != verified.value
    warnings = list(ref_warnings)
    if was_corrected:
        warnings.append(
            f"Corrected {concept} from LLM value '{raw_str}' to verified source value "
            f"'{verified.value}' ({verified.original_source_string})."
        )
    elif raw_str is None and allow_omission_recovery:
        warnings.append(
            f"Recovered {concept} directly from verified source text "
            f"'{verified.original_source_string}' ({verified.value})."
        )

    matched_refs = [ref for _, _, ref in matched_candidates]
    return NormalizedMoneyValue(
        value=verified.value,
        currency=verified.currency,
        original_source_string=verified.original_source_string,
        raw_model_value=raw_str,
        was_corrected=was_corrected,
        needs_review=False,
        source_references=list(dict.fromkeys(r.document_id for r in matched_refs))
        and matched_refs
        or valid_refs,
        correction_warnings=warnings,
    )
