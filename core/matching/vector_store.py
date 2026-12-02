"""Isolated FAISS IndexFlatIP vector store with atomic persistence and integrity checks."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import faiss
import numpy as np
from pydantic import BaseModel, Field

from core.contracts_v2 import ParsedDocument, ParsedSegment
from core.matching.embeddings import EmbedderProtocol


class VectorIndexMetadata(BaseModel):
    """Persisted provenance & integrity metadata alongside a FAISS IndexFlatIP file."""

    project_id: str
    contractor_id: str | None = None
    embedding_model: str
    model_revision: str
    embedding_dim: int
    source_hashes: dict[str, str] = Field(default_factory=dict)
    segment_ids: list[str] = Field(default_factory=list)
    segment_records: list[dict[str, Any]] = Field(default_factory=list)
    index_sha256: str
    created_at: datetime


@dataclass(slots=True)
class LoadedVectorIndex:
    """In-memory handle pairing a validated FAISS index with its segment mapping."""

    index: faiss.IndexFlatIP
    metadata: VectorIndexMetadata
    segments: list[ParsedSegment]


@dataclass(slots=True)
class VectorSearchHit:
    """Single semantic retrieval hit with cosine similarity score."""

    segment: ParsedSegment
    score: float
    rank: int


def _compute_source_hashes(docs: list[ParsedDocument]) -> dict[str, str]:
    """Build deterministic mapping of document_id -> content_hash."""
    return {doc.document_id: doc.content_hash for doc in sorted(docs, key=lambda d: d.document_id)}


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ContractorVectorStore:
    """Project- and contractor-isolated FAISS IndexFlatIP persistence & search."""

    def __init__(self, *, storage_root: Path, embedder: EmbedderProtocol) -> None:
        self.storage_root = storage_root
        self.embedder = embedder

    def index_dir(self, project_id: str, contractor_id: str | None) -> Path:
        """Return isolated directory path inside storage_root for tender or one contractor."""
        scope = f"contractor_{contractor_id}" if contractor_id else "tender"
        safe_proj = os.path.basename(project_id)
        safe_scope = os.path.basename(scope)
        return self.storage_root / "projects" / safe_proj / "indexes" / safe_scope

    def load(
        self,
        *,
        project_id: str,
        contractor_id: str | None,
        docs: list[ParsedDocument],
    ) -> LoadedVectorIndex | None:
        """Load and validate an existing FAISS index; return None if missing, stale, or corrupt."""
        target_dir = self.index_dir(project_id, contractor_id)
        idx_path = target_dir / "index.faiss"
        meta_path = target_dir / "metadata.json"
        if not idx_path.is_file() or not meta_path.is_file():
            return None

        try:
            metadata = VectorIndexMetadata.model_validate_json(
                meta_path.read_text(encoding="utf-8")
            )
        except Exception:
            return None

        if metadata.project_id != project_id or metadata.contractor_id != contractor_id:
            return None
        if metadata.embedding_model != self.embedder.model_name:
            return None
        if metadata.model_revision != self.embedder.model_revision:
            return None
        if metadata.embedding_dim != self.embedder.dimension:
            return None
        if metadata.source_hashes != _compute_source_hashes(docs):
            return None

        try:
            actual_sha = _sha256_file(idx_path)
            if actual_sha != metadata.index_sha256:
                return None
            index = faiss.read_index(str(idx_path))
        except Exception:
            return None

        if index.d != metadata.embedding_dim or index.ntotal != len(metadata.segment_ids):
            return None
        if len(metadata.segment_records) != len(metadata.segment_ids):
            return None

        try:
            segments = [ParsedSegment.model_validate(rec) for rec in metadata.segment_records]
        except Exception:
            return None

        return LoadedVectorIndex(index=index, metadata=metadata, segments=segments)

    def build_or_load(
        self,
        *,
        project_id: str,
        contractor_id: str | None,
        docs: list[ParsedDocument],
    ) -> LoadedVectorIndex:
        """Load valid cached FAISS index or rebuild atomically from ParsedDocuments."""
        existing = self.load(project_id=project_id, contractor_id=contractor_id, docs=docs)
        if existing is not None:
            return existing

        raw_segments = [seg for doc in docs for seg in doc.text_segments]
        windows = self.embedder.split_segments(raw_segments)

        dim = self.embedder.dimension
        index = faiss.IndexFlatIP(dim)
        if windows:
            vectors = self.embedder.embed_texts([w.text for w in windows])
            if vectors.shape[1] != dim:
                raise ValueError(
                    f"Embedding dimension mismatch: expected {dim}, got {vectors.shape[1]}"
                )
            index.add(np.ascontiguousarray(vectors, dtype=np.float32))

        mapped_segments = [w.parent_segment for w in windows]
        segment_ids = [f"{w.parent_segment.segment_id}#w{w.window_index}" for w in windows]
        segment_records = [seg.model_dump(mode="json") for seg in mapped_segments]

        target_dir = self.index_dir(project_id, contractor_id)
        target_dir.mkdir(parents=True, exist_ok=True)
        idx_path = target_dir / "index.faiss"
        tmp_idx = target_dir / "index.faiss.tmp"
        faiss.write_index(index, str(tmp_idx))
        os.replace(tmp_idx, idx_path)

        idx_sha = _sha256_file(idx_path)
        metadata = VectorIndexMetadata(
            project_id=project_id,
            contractor_id=contractor_id,
            embedding_model=self.embedder.model_name,
            model_revision=self.embedder.model_revision,
            embedding_dim=dim,
            source_hashes=_compute_source_hashes(docs),
            segment_ids=segment_ids,
            segment_records=segment_records,
            index_sha256=idx_sha,
            created_at=datetime.now(UTC),
        )
        meta_path = target_dir / "metadata.json"
        tmp_meta = target_dir / "metadata.json.tmp"
        tmp_meta.write_text(
            json.dumps(metadata.model_dump(mode="json"), indent=2),
            encoding="utf-8",
        )
        os.replace(tmp_meta, meta_path)

        return LoadedVectorIndex(index=index, metadata=metadata, segments=mapped_segments)

    def search(
        self,
        loaded: LoadedVectorIndex,
        query: str,
        *,
        top_k: int = 5,
    ) -> list[VectorSearchHit]:
        """Retrieve top-k deduplicated segments ranked by cosine similarity (IndexFlatIP)."""
        if loaded.index.ntotal == 0 or not query.strip():
            return []

        q_vec = self.embedder.embed_texts([query])
        fetch_k = min(loaded.index.ntotal, max(top_k * 2, top_k))
        query_vec = np.ascontiguousarray(q_vec, dtype=np.float32)
        scores, indices = loaded.index.search(query_vec, fetch_k)

        hits: list[VectorSearchHit] = []
        seen_seg_ids: set[str] = set()
        rank = 0
        for score, idx in zip(scores[0], indices[0], strict=False):
            if idx < 0 or idx >= len(loaded.segments):
                continue
            seg = loaded.segments[idx]
            if seg.segment_id in seen_seg_ids:
                continue
            seen_seg_ids.add(seg.segment_id)
            rank += 1
            hits.append(VectorSearchHit(segment=seg, score=float(score), rank=rank))
            if rank >= top_k:
                break
        return hits
