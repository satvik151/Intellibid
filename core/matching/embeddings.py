"""Local Sentence Transformers embedding service with token-aware splitting and disk cache."""

from __future__ import annotations

import hashlib
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from core.contracts_v2 import ParsedSegment

DEFAULT_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
_SPACE_RE = re.compile(r"\s+")
_MODEL_REGISTRY: dict[tuple[str, str], object] = {}
_REGISTRY_LOCK = threading.Lock()


class EmbeddingError(Exception):
    """Raised when embedding model loading or encoding fails."""


@dataclass(slots=True)
class EmbeddableSegment:
    """Segment window mapped back to its original ParsedSegment without silent truncation."""

    parent_segment: ParsedSegment
    window_index: int
    text: str


class EmbedderProtocol(Protocol):
    """Protocol implemented by both SentenceTransformerEmbedder and FakeEmbedder."""

    model_name: str
    model_revision: str
    dimension: int

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        """Return L2-normalized float32 embeddings of shape (len(texts), dimension)."""
        ...

    def split_segments(self, segments: list[ParsedSegment]) -> list[EmbeddableSegment]:
        """Split long segments cleanly without truncating or stripping negation words."""
        ...


def _normalize_preserve_negation(text: str) -> str:
    """Normalize whitespace only; strictly preserve negations (not, excluded, unless, etc.)."""
    return _SPACE_RE.sub(" ", text.strip())


def _l2_normalize(vectors: np.ndarray) -> np.ndarray:
    """L2-normalize float32 vectors safely without dividing by zero."""
    arr = np.asarray(vectors, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms = np.where(norms == 0.0, 1.0, norms)
    return (arr / norms).astype(np.float32)


class _DiskEmbeddingCache:
    """Atomic float32 vector cache keyed by normalized text hash and model identity."""

    def __init__(self, cache_dir: Path | None, enabled: bool = True) -> None:
        self.cache_dir = (cache_dir / "embeddings") if cache_dir is not None else None
        self.enabled = enabled and self.cache_dir is not None

    def _path(self, model_name: str, model_revision: str, text: str) -> Path:
        assert self.cache_dir is not None
        raw = f"{model_name}::{model_revision}::{text}".encode("utf-8")
        digest = hashlib.sha256(raw).hexdigest()
        return self.cache_dir / f"{digest}.npy"

    def get(self, model_name: str, model_revision: str, text: str) -> np.ndarray | None:
        if not self.enabled:
            return None
        path = self._path(model_name, model_revision, text)
        if not path.is_file():
            return None
        try:
            vec = np.load(path, allow_pickle=False)
            return np.asarray(vec, dtype=np.float32)
        except Exception:
            return None

    def set(self, model_name: str, model_revision: str, text: str, vec: np.ndarray) -> None:
        if not self.enabled or self.cache_dir is None:
            return
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        target = self._path(model_name, model_revision, text)
        tmp = target.with_suffix(".tmp.npy")
        with open(tmp, "wb") as handle:
            np.save(handle, np.asarray(vec, dtype=np.float32), allow_pickle=False)
        os.replace(tmp, target)


class _TokenizersCompatWrapper:
    """Expose HuggingFace PreTrainedTokenizer-like encode/decode over tokenizers.Tokenizer."""

    def __init__(self, tokenizer: object) -> None:
        """Wrap a tokenizers.Tokenizer without truncation or padding for window splitting."""
        self._tok = tokenizer

    def encode(self, text: str, add_special_tokens: bool = False) -> list[int]:
        """Return token IDs for segment window splitting."""
        return list(self._tok.encode(text, add_special_tokens=add_special_tokens).ids)

    def decode(self, ids: list[int], skip_special_tokens: bool = True) -> str:
        """Decode token IDs back into text."""
        return str(self._tok.decode(ids, skip_special_tokens=skip_special_tokens))


class _OnnxSentenceTransformerAdapter:
    """CPU ONNX Runtime adapter for SentenceTransformer weights (mean pooling + L2 norm)."""

    def __init__(
        self,
        *,
        model_name: str,
        model_path: str,
        tokenizer_path: str,
        max_seq_length: int = 256,
        revision: str = "local",
    ) -> None:
        """Initialize an ONNX Runtime CPU session and matching HuggingFace tokenizer."""
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.model_name = model_name
        self.max_seq_length = max_seq_length
        self.revision = revision

        split_tok = Tokenizer.from_file(tokenizer_path)
        split_tok.no_truncation()
        split_tok.no_padding()
        self.tokenizer = _TokenizersCompatWrapper(split_tok)

        encode_tok = Tokenizer.from_file(tokenizer_path)
        encode_tok.enable_truncation(max_length=max_seq_length)
        encode_tok.no_padding()
        self._encode_tok = encode_tok

        self._session = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])
        self._input_names = {inp.name for inp in self._session.get_inputs()}
        self._dimension = int(self._infer_dimension())

    def _infer_dimension(self) -> int:
        out_shape = self._session.get_outputs()[0].shape
        if out_shape and isinstance(out_shape[-1], int) and out_shape[-1] > 0:
            return int(out_shape[-1])
        sample = self.encode(["dimension probe"], batch_size=1, normalize_embeddings=False)
        return int(sample.shape[1])

    def get_sentence_embedding_dimension(self) -> int:
        """Return embedding output dimensionality."""
        return self._dimension

    def encode(
        self,
        texts: list[str],
        *,
        batch_size: int = 32,
        normalize_embeddings: bool = True,
        convert_to_numpy: bool = True,
        show_progress_bar: bool = False,
    ) -> np.ndarray:
        """Encode texts in batches via ONNX mean pooling over active attention tokens."""
        del convert_to_numpy, show_progress_bar
        if not texts:
            return np.zeros((0, self._dimension), dtype=np.float32)

        batches: list[np.ndarray] = []
        for start in range(0, len(texts), max(1, batch_size)):
            chunk = texts[start : start + max(1, batch_size)]
            encodings = self._encode_tok.encode_batch(chunk)
            max_len = max((len(enc.ids) for enc in encodings), default=1)
            batch_len = len(encodings)

            input_ids = np.zeros((batch_len, max_len), dtype=np.int64)
            attention_mask = np.zeros((batch_len, max_len), dtype=np.int64)
            token_type_ids = np.zeros((batch_len, max_len), dtype=np.int64)

            for row, enc in enumerate(encodings):
                seq_len = len(enc.ids)
                if seq_len == 0:
                    continue
                input_ids[row, :seq_len] = enc.ids
                attention_mask[row, :seq_len] = enc.attention_mask
                token_type_ids[row, :seq_len] = enc.type_ids

            feeds: dict[str, np.ndarray] = {}
            if "input_ids" in self._input_names:
                feeds["input_ids"] = input_ids
            if "attention_mask" in self._input_names:
                feeds["attention_mask"] = attention_mask
            if "token_type_ids" in self._input_names:
                feeds["token_type_ids"] = token_type_ids

            token_embeddings = self._session.run(None, feeds)[0].astype(np.float32)
            mask = attention_mask[:, :, None].astype(np.float32)
            sum_embeddings = (token_embeddings * mask).sum(axis=1)
            sum_mask = np.clip(mask.sum(axis=1), a_min=1e-9, a_max=None)
            pooled = (sum_embeddings / sum_mask).astype(np.float32)
            batches.append(_l2_normalize(pooled) if normalize_embeddings else pooled)

        return np.vstack(batches).astype(np.float32)


def _extract_hf_snapshot_revision(file_path: str) -> str:
    """Extract HuggingFace snapshot revision hash from cached file path if present."""
    parts = Path(file_path).parts
    for idx, part in enumerate(parts):
        if part == "snapshots" and idx + 1 < len(parts):
            return parts[idx + 1]
    return "local"


def _load_onnx_adapter(
    model_name: str, *, local_files_only: bool
) -> _OnnxSentenceTransformerAdapter:
    """Load official HuggingFace ONNX weights and tokenizer without PyTorch/SciPy."""
    from huggingface_hub import hf_hub_download

    def _download(local_only: bool) -> tuple[str, str]:
        tok_path = hf_hub_download(model_name, "tokenizer.json", local_files_only=local_only)
        mdl_path = hf_hub_download(model_name, "onnx/model.onnx", local_files_only=local_only)
        return tok_path, mdl_path

    try:
        tok_path, mdl_path = _download(local_only=True)
    except Exception as local_exc:
        if local_files_only:
            raise EmbeddingError(
                f"Local ONNX embedding model '{model_name}' unavailable: {local_exc}"
            ) from local_exc
        try:
            tok_path, mdl_path = _download(local_only=False)
        except Exception as dl_exc:
            raise EmbeddingError(
                f"Failed to load ONNX embedding model '{model_name}': {dl_exc}"
            ) from dl_exc

    return _OnnxSentenceTransformerAdapter(
        model_name=model_name,
        model_path=mdl_path,
        tokenizer_path=tok_path,
        revision=_extract_hf_snapshot_revision(mdl_path),
    )


class SentenceTransformerEmbedder:
    """CPU-friendly singleton SentenceTransformer wrapper for all-MiniLM-L6-v2."""

    def __init__(
        self,
        *,
        model_name: str = DEFAULT_EMBEDDING_MODEL,
        device: str = "cpu",
        cache_dir: Path | None = None,
        batch_size: int = 32,
        local_files_only: bool = False,
    ) -> None:
        """Configure embedder; defers heavy model load until first use or explicit warmup."""
        self.model_name = model_name
        self.device = device
        self.batch_size = batch_size
        self.local_files_only = local_files_only
        self._cache = _DiskEmbeddingCache(cache_dir=cache_dir, enabled=cache_dir is not None)
        self._model = self._load_or_get_model()
        self.backend_name = (
            "onnxruntime"
            if isinstance(self._model, _OnnxSentenceTransformerAdapter)
            else "sentence_transformers"
        )
        self.dimension = int(self._model.get_sentence_embedding_dimension())
        self.model_revision = f"{self._extract_revision(self._model)}:{self.backend_name}"

    def _load_or_get_model(self):
        key = (self.model_name, self.device)
        with _REGISTRY_LOCK:
            if key in _MODEL_REGISTRY:
                return _MODEL_REGISTRY[key]

            model: object | None = None
            st_error: Exception | None = None
            try:
                from sentence_transformers import SentenceTransformer

                try:
                    # Prefer already-cached local weights so startup stays offline-capable.
                    model = SentenceTransformer(
                        self.model_name,
                        device=self.device,
                        local_files_only=True,
                    )
                except Exception as local_exc:
                    if not self.local_files_only:
                        model = SentenceTransformer(
                            self.model_name,
                            device=self.device,
                            local_files_only=False,
                        )
                    else:
                        st_error = local_exc
            except (ImportError, OSError, Exception) as exc:
                st_error = exc

            if model is None:
                try:
                    model = _load_onnx_adapter(
                        self.model_name,
                        local_files_only=self.local_files_only,
                    )
                except Exception as onnx_exc:
                    raise EmbeddingError(
                        f"Failed to load embedding model '{self.model_name}': "
                        f"SentenceTransformer error ({st_error}); ONNX fallback error ({onnx_exc})"
                    ) from onnx_exc

            _MODEL_REGISTRY[key] = model
            return model

    @staticmethod
    def _extract_revision(model: object) -> str:
        """Best-effort extraction of local model snapshot/commit revision."""
        onnx_rev = getattr(model, "revision", None)
        if onnx_rev:
            return str(onnx_rev)
        try:
            first_mod = model[0]  # type: ignore[index]
            cfg = getattr(getattr(first_mod, "auto_model", None), "config", None)
            commit = getattr(cfg, "_commit_hash", None)
            if commit:
                return str(commit)
        except Exception:
            pass
        return "local"

    def split_segments(self, segments: list[ParsedSegment]) -> list[EmbeddableSegment]:
        """Split segments exceeding tokenizer max_seq_length into overlapping windows."""
        tokenizer = getattr(self._model, "tokenizer", None)
        max_len = int(getattr(self._model, "max_seq_length", 256))
        content_budget = max(32, max_len - 16)
        stride = max(16, content_budget // 4)

        windows: list[EmbeddableSegment] = []
        for seg in segments:
            cleaned = _normalize_preserve_negation(seg.text)
            if not cleaned:
                continue

            if tokenizer is None:
                windows.append(EmbeddableSegment(parent_segment=seg, window_index=0, text=cleaned))
                continue

            token_ids = tokenizer.encode(cleaned, add_special_tokens=False)
            if len(token_ids) <= content_budget:
                windows.append(EmbeddableSegment(parent_segment=seg, window_index=0, text=cleaned))
                continue

            step = max(1, content_budget - stride)
            win_idx = 0
            for start in range(0, len(token_ids), step):
                chunk_ids = token_ids[start : start + content_budget]
                chunk_text = _normalize_preserve_negation(
                    tokenizer.decode(chunk_ids, skip_special_tokens=True)
                )
                if chunk_text:
                    windows.append(
                        EmbeddableSegment(
                            parent_segment=seg,
                            window_index=win_idx,
                            text=chunk_text,
                        )
                    )
                    win_idx += 1
                if start + content_budget >= len(token_ids):
                    break
        return windows

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        """Generate normalized float32 embeddings in batches with content-hash caching."""
        if not texts:
            return np.zeros((0, self.dimension), dtype=np.float32)

        normalized_texts = [_normalize_preserve_negation(t) for t in texts]
        results: list[np.ndarray | None] = [
            self._cache.get(self.model_name, self.model_revision, txt) for txt in normalized_texts
        ]
        missing_indices = [idx for idx, vec in enumerate(results) if vec is None]

        if missing_indices:
            missing_texts = [normalized_texts[idx] for idx in missing_indices]
            encoded = self._model.encode(
                missing_texts,
                batch_size=self.batch_size,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
            encoded_norm = _l2_normalize(encoded)
            for pos, orig_idx in enumerate(missing_indices):
                vec = encoded_norm[pos]
                results[orig_idx] = vec
                self._cache.set(
                    self.model_name,
                    self.model_revision,
                    normalized_texts[orig_idx],
                    vec,
                )

        stacked = np.vstack([vec for vec in results if vec is not None]).astype(np.float32)
        return _l2_normalize(stacked)


class FakeEmbedder:
    """Deterministic unit-test embedder using hashed character/token n-grams."""

    def __init__(
        self,
        *,
        dim: int = 32,
        model_name: str = "fake-minilm",
        model_revision: str = "fake-1",
        cache_dir: Path | None = None,
    ) -> None:
        self.dimension = dim
        self.model_name = model_name
        self.model_revision = model_revision
        self.encode_calls = 0
        self._cache = _DiskEmbeddingCache(cache_dir=cache_dir, enabled=cache_dir is not None)

    def split_segments(self, segments: list[ParsedSegment]) -> list[EmbeddableSegment]:
        """Wrap non-empty segments into EmbeddableSegment records preserving negations."""
        return [
            EmbeddableSegment(
                parent_segment=seg,
                window_index=0,
                text=_normalize_preserve_negation(seg.text),
            )
            for seg in segments
            if _normalize_preserve_negation(seg.text)
        ]

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        """Compute deterministic normalized float32 vectors with optional disk cache."""
        if not texts:
            return np.zeros((0, self.dimension), dtype=np.float32)

        normalized_texts = [_normalize_preserve_negation(t) for t in texts]
        results: list[np.ndarray | None] = [
            self._cache.get(self.model_name, self.model_revision, txt) for txt in normalized_texts
        ]
        missing = [idx for idx, vec in enumerate(results) if vec is None]

        if missing:
            self.encode_calls += 1
            for idx in missing:
                vec = np.zeros(self.dimension, dtype=np.float32)
                tokens = re.findall(r"[a-z0-9]+", normalized_texts[idx].lower())
                for tok in tokens:
                    digest = int(hashlib.sha256(tok.encode("utf-8")).hexdigest(), 16)
                    bucket = digest % self.dimension
                    vec[bucket] += 1.0
                if not tokens:
                    vec[0] = 1.0
                vec_norm = _l2_normalize(vec)[0]
                results[idx] = vec_norm
                self._cache.set(
                    self.model_name,
                    self.model_revision,
                    normalized_texts[idx],
                    vec_norm,
                )

        return _l2_normalize(np.vstack([v for v in results if v is not None]))
