"""Development evaluation harness comparing lexical, semantic, and hybrid retrieval."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from core.config import get_settings
from core.matching.embeddings import EmbedderProtocol, FakeEmbedder, SentenceTransformerEmbedder
from core.matching.retrieval import HybridRetriever
from core.matching.vector_store import ContractorVectorStore
from core.parsing.chunking import select_relevant_segments
from eval.dev_fixtures import build_retrieval_dev_cases


def _compute_retrieval_metrics(
    ranked_ids_per_case: list[tuple[list[str], set[str]]],
) -> dict[str, float]:
    """Compute Recall@1, Recall@3, Recall@5, and Mean Reciprocal Rank (MRR)."""
    if not ranked_ids_per_case:
        return {"recall_at_1": 0.0, "recall_at_3": 0.0, "recall_at_5": 0.0, "mrr": 0.0}

    r1 = r3 = r5 = 0
    rr_sum = 0.0
    for ranked_ids, relevant in ranked_ids_per_case:
        if any(rid in relevant for rid in ranked_ids[:1]):
            r1 += 1
        if any(rid in relevant for rid in ranked_ids[:3]):
            r3 += 1
        if any(rid in relevant for rid in ranked_ids[:5]):
            r5 += 1
        for rank, rid in enumerate(ranked_ids, start=1):
            if rid in relevant:
                rr_sum += 1.0 / rank
                break

    n = len(ranked_ids_per_case)
    return {
        "recall_at_1": round(r1 / n, 4),
        "recall_at_3": round(r3 / n, 4),
        "recall_at_5": round(r5 / n, 4),
        "mrr": round(rr_sum / n, 4),
    }


def evaluate_retrieval_pipelines(
    *,
    storage_root: Path,
    embedder: EmbedderProtocol,
) -> dict[str, Any]:
    """Compare lexical baseline, semantic-only FAISS, and hybrid retrieval on dev cases."""
    cases = build_retrieval_dev_cases()
    store = ContractorVectorStore(storage_root=storage_root, embedder=embedder)
    hybrid = HybridRetriever(vector_store=store)

    # 1. Lexical baseline
    t0 = time.perf_counter()
    lexical_pairs: list[tuple[list[str], set[str]]] = []
    for case in cases:
        segs = [s for d in case.docs for s in d.text_segments]
        top = select_relevant_segments(segs, case.query, top_k=5)
        lexical_pairs.append(([s.segment_id for s in top], case.relevant_segment_ids))
    lexical_time = time.perf_counter() - t0

    # 2. Semantic retrieval (FAISS IndexFlatIP)
    t1 = time.perf_counter()
    semantic_pairs: list[tuple[list[str], set[str]]] = []
    for case in cases:
        loaded = store.build_or_load(
            project_id="eval_dev", contractor_id=case.case_id, docs=case.docs
        )
        hits = store.search(loaded, case.query, top_k=5)
        semantic_pairs.append(([h.segment.segment_id for h in hits], case.relevant_segment_ids))
    semantic_time = time.perf_counter() - t1

    # 3. Hybrid retrieval
    t2 = time.perf_counter()
    hybrid_pairs: list[tuple[list[str], set[str]]] = []
    for case in cases:
        hits = hybrid.retrieve(
            project_id="eval_dev",
            contractor_id=case.case_id,
            docs=case.docs,
            query=case.query,
            top_k=5,
        )
        hybrid_pairs.append(([h.segment_id for h in hits], case.relevant_segment_ids))
    hybrid_time = time.perf_counter() - t2

    return {
        "sample_count": len(cases),
        "embedder_model": embedder.model_name,
        "lexical_baseline": {
            **_compute_retrieval_metrics(lexical_pairs),
            "duration_seconds": round(lexical_time, 4),
        },
        "semantic_faiss": {
            **_compute_retrieval_metrics(semantic_pairs),
            "duration_seconds": round(semantic_time, 4),
        },
        "hybrid_retrieval": {
            **_compute_retrieval_metrics(hybrid_pairs),
            "duration_seconds": round(hybrid_time, 4),
        },
    }


def main() -> None:
    """Run retrieval evaluation using real SentenceTransformer if available else FakeEmbedder."""
    settings = get_settings()
    try:
        embedder: EmbedderProtocol = SentenceTransformerEmbedder(
            device="cpu", cache_dir=settings.cache_dir
        )
    except Exception:
        embedder = FakeEmbedder(dim=32, cache_dir=settings.cache_dir)

    report = evaluate_retrieval_pipelines(
        storage_root=settings.storage_root / "eval_tmp",
        embedder=embedder,
    )
    out_dir = settings.storage_root / "benchmarks"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "retrieval_eval.json"
    out_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
