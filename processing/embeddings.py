"""
Embedding generation via sentence-transformers.
Single model instance (lazy-loaded) with batched inference.
"""
import logging
import threading
from typing import Optional

import numpy as np

from config import EMBEDDING_MODEL, EMBEDDING_DIM, EMBEDDING_BATCH_SIZE

log = logging.getLogger(__name__)
_lock = threading.Lock()
_model = None


def _get_model():
    global _model
    if _model is None:
        with _lock:
            if _model is None:
                try:
                    import os
                    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
                    os.environ.setdefault("HF_DATASETS_OFFLINE", "1")
                    from sentence_transformers import SentenceTransformer
                    log.info("Loading embedding model: %s", EMBEDDING_MODEL)
                    _model = SentenceTransformer(EMBEDDING_MODEL, local_files_only=True)
                    log.info("Embedding model loaded (dim=%d)", EMBEDDING_DIM)
                except (ImportError, OSError):
                    # Model not cached yet — allow one-time download
                    os.environ.pop("TRANSFORMERS_OFFLINE", None)
                    from sentence_transformers import SentenceTransformer
                    log.info("Downloading embedding model: %s (one-time)", EMBEDDING_MODEL)
                    _model = SentenceTransformer(EMBEDDING_MODEL)
                except ImportError:
                    raise ImportError(
                        "sentence-transformers is required: "
                        "pip install sentence-transformers"
                    )
    return _model


def embed(text: str) -> np.ndarray:
    """Return a 1-D float32 numpy array of shape (EMBEDDING_DIM,)."""
    if not text or not text.strip():
        return np.zeros(EMBEDDING_DIM, dtype="float32")
    model = _get_model()
    vec = model.encode(text, normalize_embeddings=True, show_progress_bar=False)
    return np.array(vec, dtype="float32")


def embed_batch(texts: list[str]) -> np.ndarray:
    """Return array of shape (N, EMBEDDING_DIM)."""
    if not texts:
        return np.empty((0, EMBEDDING_DIM), dtype="float32")
    model = _get_model()
    vecs = model.encode(
        texts,
        batch_size=EMBEDDING_BATCH_SIZE,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    return np.array(vecs, dtype="float32")


def model_dim() -> int:
    """Return embedding dimension (without loading model if possible)."""
    return EMBEDDING_DIM
