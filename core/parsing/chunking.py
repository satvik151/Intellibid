"""Page-aware and row-aware chunking plus deterministic segment retrieval."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

from core.contracts_v2 import ParsedDocument, ParsedSegment

_TOKEN_RE = re.compile(r"[a-z0-9]+")


@dataclass(slots=True)
class DocumentChunk:
    """Bounded chunk of ParsedSegments preserving exact PDF page or Excel row provenance."""

    chunk_id: str
    document_id: str
    filename: str
    content_hash: str
    segments: list[ParsedSegment]
    text: str
    char_count: int
    estimated_tokens: int
    page_numbers: list[int] = field(default_factory=list)
    sheet_names: list[str] = field(default_factory=list)
    row_range: tuple[int, int] | None = None


@dataclass(slots=True)
class ChunkingPlan:
    """Result of chunking documents with explicit tracking of processed vs unprocessed chunks."""

    chunks: list[DocumentChunk]
    processed_chunk_ids: list[str]
    unprocessed_chunk_ids: list[str]
    warnings: list[str] = field(default_factory=list)


def _format_segment_line(seg: ParsedSegment) -> str:
    """Format a segment with its exact source locator tag for prompt grounding."""
    src = seg.source
    if src.page_no is not None:
        loc = f"[doc={src.document_id} file={src.filename} page={src.page_no}]"
    elif src.sheet_name is not None:
        loc = (
            f"[doc={src.document_id} file={src.filename} "
            f"sheet={src.sheet_name} row={src.row_start}]"
        )
    else:
        loc = f"[doc={src.document_id} file={src.filename} row={src.row_start}]"
    return f"{loc} {seg.text}"


def build_context_chunks(
    parsed_docs: list[ParsedDocument],
    *,
    context_size: int = 8192,
    system_tokens: int = 800,
    schema_tokens: int = 1200,
    output_tokens: int = 1500,
    max_chunks: int | None = None,
    max_chunk_chars: int | None = None,
) -> ChunkingPlan:
    """Split parsed documents into context-budgeted chunks without silent truncation."""
    available_tokens = max(512, context_size - system_tokens - schema_tokens - output_tokens)
    char_budget = available_tokens * 3
    if max_chunk_chars is not None and max_chunk_chars > 0:
        char_budget = min(char_budget, max_chunk_chars)

    all_chunks: list[DocumentChunk] = []
    warnings: list[str] = []

    for doc in parsed_docs:
        if not doc.text_segments:
            continue

        current_segments: list[ParsedSegment] = []
        current_lines: list[str] = []
        current_chars = 0
        chunk_idx = 0

        def _flush_chunk() -> None:
            nonlocal chunk_idx, current_segments, current_lines, current_chars
            if not current_segments:
                return
            chunk_idx += 1
            joined = "\n".join(current_lines)
            pages = sorted(
                {s.source.page_no for s in current_segments if s.source.page_no is not None}
            )
            sheets = list(
                dict.fromkeys(
                    s.source.sheet_name for s in current_segments if s.source.sheet_name is not None
                )
            )
            rows = [s.source.row_start for s in current_segments if s.source.row_start is not None]
            row_ends = [s.source.row_end for s in current_segments if s.source.row_end is not None]
            row_range: tuple[int, int] | None = None
            if rows:
                min_r = min(rows)
                max_r = max(row_ends) if row_ends else max(rows)
                row_range = (min_r, max_r)

            chunk_hash = hashlib.sha256(joined.encode("utf-8")).hexdigest()[:16]
            all_chunks.append(
                DocumentChunk(
                    chunk_id=f"{doc.document_id}_chk_{chunk_idx}_{chunk_hash}",
                    document_id=doc.document_id,
                    filename=current_segments[0].source.filename,
                    content_hash=doc.content_hash,
                    segments=list(current_segments),
                    text=joined,
                    char_count=len(joined),
                    estimated_tokens=max(1, len(joined) // 3),
                    page_numbers=pages,
                    sheet_names=sheets,
                    row_range=row_range,
                )
            )
            current_segments = []
            current_lines = []
            current_chars = 0

        for seg in doc.text_segments:
            line = _format_segment_line(seg)
            if len(line) > char_budget:
                # Never drop oversized individual segments; isolate into their own chunk and warn.
                _flush_chunk()
                warnings.append(
                    f"Segment '{seg.segment_id}' in '{seg.source.filename}' exceeds chunk budget "
                    f"({len(line)} chars > {char_budget}); isolated into dedicated chunk."
                )
                current_segments = [seg]
                current_lines = [line]
                current_chars = len(line)
                _flush_chunk()
                continue

            if current_segments and (current_chars + len(line) + 1) > char_budget:
                _flush_chunk()

            current_segments.append(seg)
            current_lines.append(line)
            current_chars += len(line) + 1

        _flush_chunk()

    if max_chunks is not None and len(all_chunks) > max_chunks:
        processed = [c.chunk_id for c in all_chunks[:max_chunks]]
        unprocessed = [c.chunk_id for c in all_chunks[max_chunks:]]
        warnings.append(
            f"Chunk cap ({max_chunks}) reached: {len(unprocessed)} chunk(s) remain unprocessed."
        )
    else:
        processed = [c.chunk_id for c in all_chunks]
        unprocessed = []

    return ChunkingPlan(
        chunks=all_chunks,
        processed_chunk_ids=processed,
        unprocessed_chunk_ids=unprocessed,
        warnings=warnings,
    )


def select_relevant_segments(
    segments: list[ParsedSegment],
    query_text: str,
    *,
    top_k: int = 12,
) -> list[ParsedSegment]:
    """Select the top-k segments matching query tokens using deterministic keyword overlap."""
    query_tokens = set(_TOKEN_RE.findall(query_text.lower()))
    if not query_tokens or not segments:
        return segments[:top_k]

    scored: list[tuple[int, int, ParsedSegment]] = []
    for idx, seg in enumerate(segments):
        seg_tokens = set(_TOKEN_RE.findall(seg.text.lower()))
        overlap = len(query_tokens & seg_tokens)
        if overlap > 0:
            scored.append((overlap, -idx, seg))

    if not scored:
        return segments[:top_k]

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item[2] for item in scored[:top_k]]
