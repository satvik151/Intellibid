"""Evidence grounding validation against parsed PDF pages and Excel/CSV rows."""

from __future__ import annotations

import re

from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference

_SPACE_RE = re.compile(r"\s+")
_WORD_RE = re.compile(r"[a-z0-9]+")


def _norm_text(text: str) -> str:
    """Normalize whitespace and case for conservative evidence matching."""
    return _SPACE_RE.sub(" ", text.strip().lower())


def _text_supported(quote: str, corpus: str) -> bool:
    """Return True when quote is substring-matched or strongly token-supported in corpus."""
    norm_q = _norm_text(quote)
    norm_c = _norm_text(corpus)
    if not norm_q:
        return True
    if norm_q in norm_c:
        return True

    q_tokens = set(_WORD_RE.findall(norm_q))
    c_tokens = set(_WORD_RE.findall(norm_c))
    if not q_tokens:
        return False
    overlap = len(q_tokens & c_tokens) / len(q_tokens)
    return overlap >= 0.8


def validate_source_references(
    refs: list[SourceReference],
    parsed_docs: list[ParsedDocument],
) -> tuple[list[SourceReference], list[str]]:
    """Verify every SourceReference against parsed documents and remove fabricated citations."""
    docs_by_id: dict[str, list[ParsedSegment]] = {
        doc.document_id: doc.text_segments for doc in parsed_docs
    }
    valid_refs: list[SourceReference] = []
    warnings: list[str] = []

    for ref in refs:
        segments = docs_by_id.get(ref.document_id)
        if segments is None:
            warnings.append(
                f"Removed ungrounded reference: unknown document_id '{ref.document_id}'."
            )
            continue

        if ref.page_no is not None:
            page_segs = [s for s in segments if s.source.page_no == ref.page_no]
            if not page_segs:
                warnings.append(
                    f"Removed ungrounded reference: page {ref.page_no} not found in "
                    f"document '{ref.document_id}'."
                )
                continue
            corpus = " ".join(s.text for s in page_segs)
            if ref.source_text and not _text_supported(ref.source_text, corpus):
                warnings.append(
                    f"Removed ungrounded reference: quoted text not found on page {ref.page_no} "
                    f"of '{ref.document_id}'."
                )
                continue
            valid_refs.append(ref)
            continue

        if ref.sheet_name is not None or ref.row_start is not None:
            matching_rows = [
                s
                for s in segments
                if (ref.sheet_name is None or s.source.sheet_name == ref.sheet_name)
                and (
                    ref.row_start is None
                    or (
                        s.source.row_start is not None
                        and ref.row_start <= s.source.row_start <= (ref.row_end or ref.row_start)
                    )
                )
            ]
            if not matching_rows:
                warnings.append(
                    f"Removed ungrounded Excel/CSV reference: sheet='{ref.sheet_name}' "
                    f"row={ref.row_start} not found in '{ref.document_id}'."
                )
                continue
            corpus = " ".join(f"{s.text} {s.source.source_text or ''}" for s in matching_rows)
            if ref.source_text and not _text_supported(ref.source_text, corpus):
                warnings.append(
                    f"Removed ungrounded Excel/CSV reference: quoted text not found at "
                    f"sheet='{ref.sheet_name}' row={ref.row_start}."
                )
                continue
            valid_refs.append(ref)
            continue

        # Document-level reference without page or row coordinates: validate against full doc.
        corpus = " ".join(s.text for s in segments)
        if ref.source_text and not _text_supported(ref.source_text, corpus):
            warnings.append(
                f"Removed ungrounded reference: quoted text not found in '{ref.document_id}'."
            )
            continue
        valid_refs.append(ref)

    return valid_refs, warnings
