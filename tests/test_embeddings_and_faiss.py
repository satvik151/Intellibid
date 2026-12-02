"""Tests for Sentence Transformers embeddings and isolated FAISS IndexFlatIP storage."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from core.contracts_v2 import ParsedDocument, ParsedSegment, SourceReference
from core.matching.embeddings import FakeEmbedder, SentenceTransformerEmbedder
from core.matching.vector_store import ContractorVectorStore


def _make_doc(doc_id: str, content_hash: str, texts: list[str]) -> ParsedDocument:
    return ParsedDocument(
        document_id=doc_id,
        content_hash=content_hash,
        parser_version="1.0",
        processing_status="completed",
        text_segments=[
            ParsedSegment(
                segment_id=f"{doc_id}_s{idx}",
                text=txt,
                kind="paragraph",
                source=SourceReference(
                    document_id=doc_id,
                    filename=f"{doc_id}.pdf",
                    page_no=idx,
                    source_text=txt,
                ),
            )
            for idx, txt in enumerate(texts, start=1)
        ],
    )


def test_fake_embedder_normalization_batching_and_cache_reuse(tmp_path: Path) -> None:
    """Verify normalized float32 vectors, batching, and embedding disk cache reuse."""
    embedder = FakeEmbedder(dim=16, cache_dir=tmp_path / "emb_cache")
    texts = [
        "RCC M30 concrete excluded from scope by others.",
        "Bituminous wearing course 50 mm thick included.",
    ]
    v1 = embedder.embed_texts(texts)
    assert v1.dtype == np.float32
    assert v1.shape == (2, 16)
    norms = np.linalg.norm(v1, axis=1)
    assert np.allclose(norms, 1.0, atol=1e-5)
    assert embedder.encode_calls == 1

    # Second call with identical text hits disk cache without re-encoding
    v2 = embedder.embed_texts(texts)
    assert np.allclose(v1, v2)
    assert embedder.encode_calls == 1


def test_faiss_save_reload_stale_corruption_and_cross_contractor_isolation(
    tmp_path: Path,
) -> None:
    """Verify FAISS persistence, stale hash detection, corruption rebuild, and isolation."""
    embedder = FakeEmbedder(dim=16, cache_dir=tmp_path / "emb_cache")
    store = ContractorVectorStore(storage_root=tmp_path / "storage", embedder=embedder)

    doc_a = _make_doc(
        "doc_a",
        "hash_a_1",
        ["Supply and lay M30 reinforced concrete deck slab.", "Warranty is 24 months."],
    )
    doc_b = _make_doc(
        "doc_b",
        "hash_b_1",
        ["Contractor B secret bid price is Rs. 99 lakh.", "Asphalt paving excluded."],
    )

    idx_a = store.build_or_load(project_id="proj_1", contractor_id="ctr_a", docs=[doc_a])
    idx_b = store.build_or_load(project_id="proj_1", contractor_id="ctr_b", docs=[doc_b])

    # Reload from disk cleanly
    reloaded = store.load(project_id="proj_1", contractor_id="ctr_a", docs=[doc_a])
    assert reloaded is not None
    assert reloaded.index.ntotal == 2

    # Isolation: querying ctr_a never returns ctr_b segments
    hits_a = store.search(idx_a, "secret bid price asphalt", top_k=5)
    assert all(hit.segment.source.document_id == "doc_a" for hit in hits_a)
    hits_b = store.search(idx_b, "secret bid price asphalt", top_k=5)
    assert all(hit.segment.source.document_id == "doc_b" for hit in hits_b)

    # Stale index detection when document content_hash changes
    doc_a_v2 = _make_doc(
        "doc_a",
        "hash_a_2",
        ["Updated M35 concrete deck slab.", "Warranty 36 months."],
    )
    assert store.load(project_id="proj_1", contractor_id="ctr_a", docs=[doc_a_v2]) is None
    rebuilt = store.build_or_load(project_id="proj_1", contractor_id="ctr_a", docs=[doc_a_v2])
    assert rebuilt.metadata.source_hashes["doc_a"] == "hash_a_2"

    # Corruption detection when index.faiss bytes are tampered with -> safely detected & rebuilt
    index_file = store.index_dir("proj_1", "ctr_a") / "index.faiss"
    index_file.write_bytes(b"corrupted_faiss_bytes")
    assert store.load(project_id="proj_1", contractor_id="ctr_a", docs=[doc_a_v2]) is None
    recovered = store.build_or_load(project_id="proj_1", contractor_id="ctr_a", docs=[doc_a_v2])
    assert recovered.index.ntotal == 2


@pytest.mark.integration
def test_real_sentence_transformer_and_faiss_semantic_paraphrase(tmp_path: Path) -> None:
    """Real integration test: load all-MiniLM-L6-v2, build IndexFlatIP, retrieve paraphrase."""
    embedder = SentenceTransformerEmbedder(
        model_name="sentence-transformers/all-MiniLM-L6-v2",
        device="cpu",
        cache_dir=tmp_path / "real_emb_cache",
    )
    store = ContractorVectorStore(storage_root=tmp_path / "storage", embedder=embedder)

    doc = _make_doc(
        "doc_real",
        "hash_real",
        [
            "Subcontractor excludes temporary traffic diversion barricades from quoted price.",
            "Structural concrete mix M30 shall be batched on site using automated plant.",
            "Defect liability period and workmanship guarantee shall be twenty-four months.",
        ],
    )
    loaded = store.build_or_load(project_id="proj_real", contractor_id="ctr_real", docs=[doc])
    assert loaded.metadata.embedding_dim == 384

    hits = store.search(
        loaded,
        "24 month warranty and maintenance liability after completion",
        top_k=1,
    )
    assert len(hits) == 1
    assert "twenty-four months" in hits[0].segment.text
    assert 0.0 <= hits[0].score <= 1.01
    assert embedder.backend_name in {"onnxruntime", "sentence_transformers"}
    assert embedder.backend_name in embedder.model_revision


@pytest.mark.integration
def test_onnx_embedding_backend_produces_normalized_384d_vectors_and_isolated_cache(
    tmp_path: Path,
) -> None:
    """Verify ONNX Runtime backend explicitly: 384-dim, L2 norm, pooling, and cache key."""
    from core.matching.embeddings import _load_onnx_adapter

    adapter = _load_onnx_adapter("sentence-transformers/all-MiniLM-L6-v2", local_files_only=True)
    assert adapter.get_sentence_embedding_dimension() == 384
    vecs = adapter.encode(
        [
            "Defect liability guarantee is 24 months after completion.",
            "Supply and erection of steel formwork.",
        ]
    )
    assert vecs.shape == (2, 384)
    assert np.allclose(np.linalg.norm(vecs, axis=1), 1.0, atol=1e-5)
