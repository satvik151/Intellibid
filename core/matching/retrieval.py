"""Unified hybrid retrieval fusing exact, lexical, FAISS semantic, and exclusion signals."""

from __future__ import annotations

import re
from collections import defaultdict

from pydantic import BaseModel, Field

from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference
from core.matching.vector_store import ContractorVectorStore

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_TECH_ID_RE = re.compile(
    r"\b(?:M\d{2,3}|Fe\s?\d{3}[A-Z]?|OPC\s?\d{2}|\d+(?:\.\d+)?\s*(?:mm|cm|m|kv|kva|kw|mt|cum|sqm)"
    r"|clause\s*\d+(?:\.\d+)*)\b",
    re.IGNORECASE,
)

QUALIFICATION_PHRASES: tuple[str, ...] = (
    "excluded",
    "not included",
    "by others",
    "n.i.c.",
    "unless otherwise stated",
    "subject to",
    "conditional",
    "allowance",
    "alternate",
)

_STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "shall",
    "will",
    "are",
    "from",
    "all",
    "any",
    "per",
    "into",
    "supply",
    "install",
    "work",
    "works",
}


class RetrievedCandidate(BaseModel):
    """Candidate evidence segment returned by hybrid retrieval."""

    segment_id: str
    source: SourceReference
    text: str
    retrieval_method: str
    rank: int
    lexical_score: float | None = None
    semantic_score: float | None = None
    qualification_indicators: list[str] = Field(default_factory=list)


def detect_qualification_indicators(text: str) -> list[str]:
    """Identify explicit exclusion or qualification phrases in a segment."""
    lowered = text.lower()
    return [phrase for phrase in QUALIFICATION_PHRASES if phrase in lowered]


def _content_tokens(text: str) -> set[str]:
    return {t for t in _TOKEN_RE.findall(text.lower()) if len(t) >= 2 and t not in _STOPWORDS}


class HybridRetriever:
    """Combines exact, lexical, FAISS semantic, and exclusion retrieval via rank fusion."""

    def __init__(self, *, vector_store: ContractorVectorStore | None = None) -> None:
        self.vector_store = vector_store

    def retrieve(
        self,
        *,
        project_id: str,
        contractor_id: str | None,
        docs: list[ParsedDocument],
        query: str,
        top_k: int = 5,
    ) -> list[RetrievedCandidate]:
        """Retrieve ranked, deduplicated evidence segments for a requirement query."""
        all_segments = [seg for doc in docs for seg in doc.text_segments]
        if not all_segments:
            return []

        seg_by_id: dict[str, ParsedSegment] = {s.segment_id: s for s in all_segments}
        query_tokens = _content_tokens(query)
        query_tech_ids = {m.lower().replace(" ", "") for m in _TECH_ID_RE.findall(query)}
        norm_query = " ".join(query.lower().split())

        # 1. Exact matching (technical IDs, clause references, exact substring).
        exact_scored: list[tuple[float, str]] = []
        for seg in all_segments:
            seg_tech_ids = {m.lower().replace(" ", "") for m in _TECH_ID_RE.findall(seg.text)}
            tech_hits = len(query_tech_ids & seg_tech_ids)
            norm_seg = " ".join(seg.text.lower().split())
            sub_hit = 1 if norm_query and norm_query in norm_seg else 0
            if tech_hits > 0 or sub_hit > 0:
                exact_scored.append((float(tech_hits * 2 + sub_hit), seg.segment_id))
        exact_scored.sort(key=lambda x: x[0], reverse=True)

        # 2. Lexical matching (normalized-token overlap retaining numbers & negations).
        lexical_scores: dict[str, float] = {}
        lexical_ranked: list[str] = []
        for seg in all_segments:
            seg_tokens = _content_tokens(seg.text)
            if not query_tokens or not seg_tokens:
                continue
            overlap = len(query_tokens & seg_tokens)
            if overlap > 0:
                score = overlap / max(1, len(query_tokens))
                lexical_scores[seg.segment_id] = round(score, 4)
        lexical_ranked = [
            sid for sid, _ in sorted(lexical_scores.items(), key=lambda kv: kv[1], reverse=True)
        ]

        # 3. Semantic matching via isolated FAISS IndexFlatIP.
        semantic_scores: dict[str, float] = {}
        semantic_ranked: list[str] = []
        if self.vector_store is not None:
            loaded = self.vector_store.build_or_load(
                project_id=project_id,
                contractor_id=contractor_id,
                docs=docs,
            )
            sem_hits = self.vector_store.search(loaded, query, top_k=max(top_k * 2, 10))
            for hit in sem_hits:
                semantic_scores[hit.segment.segment_id] = round(hit.score, 4)
                semantic_ranked.append(hit.segment.segment_id)

        # 4. Explicit exclusion / qualification scan for topic-related clauses.
        exclusion_ranked: list[str] = []
        indicators_by_id: dict[str, list[str]] = {}
        for seg in all_segments:
            indicators = detect_qualification_indicators(seg.text)
            if indicators:
                indicators_by_id[seg.segment_id] = indicators
                seg_tokens = _content_tokens(seg.text)
                if query_tokens & seg_tokens:
                    exclusion_ranked.append(seg.segment_id)

        # 5. Rank-based fusion (Reciprocal Rank Fusion, k=60).
        rrf_scores: dict[str, float] = defaultdict(float)
        methods_hit: dict[str, set[str]] = defaultdict(set)

        for rank, (_, sid) in enumerate(exact_scored, start=1):
            rrf_scores[sid] += 1.5 / (60 + rank)
            methods_hit[sid].add("exact")
        for rank, sid in enumerate(lexical_ranked, start=1):
            rrf_scores[sid] += 1.0 / (60 + rank)
            methods_hit[sid].add("lexical")
        for rank, sid in enumerate(semantic_ranked, start=1):
            rrf_scores[sid] += 1.0 / (60 + rank)
            methods_hit[sid].add("semantic")
        for rank, sid in enumerate(exclusion_ranked, start=1):
            rrf_scores[sid] += 1.2 / (60 + rank)
            methods_hit[sid].add("exclusion_scan")

        # If nothing matched at all, fall back to leading segments so caller sees context.
        if not rrf_scores:
            return [
                RetrievedCandidate(
                    segment_id=seg.segment_id,
                    source=seg.source,
                    text=seg.text,
                    retrieval_method="fallback",
                    rank=idx,
                    lexical_score=0.0,
                    semantic_score=None,
                    qualification_indicators=detect_qualification_indicators(seg.text),
                )
                for idx, seg in enumerate(all_segments[:top_k], start=1)
            ]

        sorted_ids = [
            sid for sid, _ in sorted(rrf_scores.items(), key=lambda kv: kv[1], reverse=True)
        ]

        # Guarantee all relevant exclusion statements remain in candidate pool.
        selected_ids = list(sorted_ids[:top_k])
        for excl_id in exclusion_ranked:
            if excl_id not in selected_ids:
                selected_ids.append(excl_id)

        candidates: list[RetrievedCandidate] = []
        for rank_idx, sid in enumerate(selected_ids, start=1):
            seg = seg_by_id[sid]
            methods = methods_hit.get(sid, set())
            method_label = next(iter(methods)) if len(methods) == 1 else "hybrid"
            candidates.append(
                RetrievedCandidate(
                    segment_id=sid,
                    source=seg.source,
                    text=seg.text,
                    retrieval_method=method_label,
                    rank=rank_idx,
                    lexical_score=lexical_scores.get(sid),
                    semantic_score=semantic_scores.get(sid),
                    qualification_indicators=indicators_by_id.get(sid, []),
                )
            )
        return candidates
