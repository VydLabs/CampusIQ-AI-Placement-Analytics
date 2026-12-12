"""Local embedding service using Sentence Transformers (never sends student PII externally)."""

from __future__ import annotations

import logging
import threading
from typing import Protocol

import numpy as np

from backend.config import settings

logger = logging.getLogger(__name__)


class TextEmbedder(Protocol):
    """Protocol allowing clean testing with deterministic local embedders."""

    dimension: int

    def encode(self, texts: list[str]) -> np.ndarray:
        ...


class LocalSentenceEmbedder:
    """Lazy-loading local SentenceTransformer embedder."""

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name or settings.EMBEDDING_MODEL
        self._model = None
        self._lock = threading.Lock()
        self.dimension = 384

    def _load_model(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer

                    logger.info("Loading local embedding model", extra={"extra_fields": {"model": self.model_name}})
                    try:
                        self._model = SentenceTransformer(self.model_name, local_files_only=True)
                    except Exception:
                        self._model = SentenceTransformer(self.model_name)
                    dim_fn = getattr(self._model, "get_embedding_dimension", None) or getattr(
                        self._model, "get_sentence_embedding_dimension", None
                    )
                    dim = dim_fn() if dim_fn else None
                    if dim:
                        self.dimension = int(dim)
        return self._model

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dimension), dtype="float32")
        model = self._load_model()
        vecs = model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
        return np.asarray(vecs, dtype="float32")


_default_embedder: LocalSentenceEmbedder | None = None


def get_default_embedder() -> LocalSentenceEmbedder:
    global _default_embedder
    if _default_embedder is None:
        _default_embedder = LocalSentenceEmbedder()
    return _default_embedder
