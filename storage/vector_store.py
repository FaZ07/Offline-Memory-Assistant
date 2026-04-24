"""
FAISS vector store — manages the embedding index with a parallel ID→event map.

The FAISS index stores dense vectors and assigns sequential integer IDs.
We keep a JSON sidecar that maps faiss_id → sqlite event_id so we can
retrieve full metadata after nearest-neighbour search.
"""
import json
import logging
import threading
from pathlib import Path
from typing import Optional

import numpy as np

from config import (
    EMBEDDING_DIM,
    FAISS_INDEX_PATH,
    FAISS_ID_MAP_PATH,
)

log = logging.getLogger(__name__)
_lock = threading.Lock()


class VectorStore:
    def __init__(self) -> None:
        self._index = None          # faiss.IndexFlatIP
        self._id_map: dict[int, int] = {}   # faiss_id → event_id
        self._next_id: int = 0
        self._dirty = False
        self._load()

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    def _load(self) -> None:
        try:
            import faiss  # noqa: F401
        except ImportError:
            raise ImportError(
                "faiss-cpu is required: pip install faiss-cpu"
            )
        import faiss

        if FAISS_INDEX_PATH.exists() and FAISS_ID_MAP_PATH.exists():
            self._index = faiss.read_index(str(FAISS_INDEX_PATH))
            self._id_map = {
                int(k): v
                for k, v in json.loads(FAISS_ID_MAP_PATH.read_text()).items()
            }
            self._next_id = self._index.ntotal
            log.info("Loaded FAISS index with %d vectors", self._index.ntotal)
        else:
            # Inner product on L2-normalised vectors == cosine similarity
            self._index = faiss.IndexFlatIP(EMBEDDING_DIM)
            log.info("Created new FAISS index (dim=%d)", EMBEDDING_DIM)

    def save(self) -> None:
        if not self._dirty:
            return
        import faiss
        with _lock:
            faiss.write_index(self._index, str(FAISS_INDEX_PATH))
            FAISS_ID_MAP_PATH.write_text(json.dumps(self._id_map))
            self._dirty = False
        log.debug("FAISS index saved (%d vectors)", self._index.ntotal)

    # ── Write ─────────────────────────────────────────────────────────────────

    def add(self, embedding: np.ndarray, event_id: int) -> int:
        """Add a single vector, return assigned faiss_id."""
        vec = _normalize(embedding).reshape(1, -1).astype("float32")
        with _lock:
            faiss_id = self._next_id
            self._index.add(vec)
            self._id_map[faiss_id] = event_id
            self._next_id += 1
            self._dirty = True
        return faiss_id

    def add_batch(
        self, embeddings: np.ndarray, event_ids: list[int]
    ) -> list[int]:
        """Add multiple vectors; returns list of faiss_ids."""
        assert len(embeddings) == len(event_ids)
        vecs = np.array([_normalize(e) for e in embeddings], dtype="float32")
        with _lock:
            start = self._next_id
            self._index.add(vecs)
            faiss_ids = list(range(start, start + len(event_ids)))
            for fid, eid in zip(faiss_ids, event_ids):
                self._id_map[fid] = eid
            self._next_id += len(event_ids)
            self._dirty = True
        return faiss_ids

    # ── Read ──────────────────────────────────────────────────────────────────

    def search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 10,
    ) -> list[tuple[int, float]]:
        """
        Return [(event_id, cosine_score), ...] sorted by score descending.
        Scores are in [0, 1] (inner product of unit vectors).
        """
        if self._index.ntotal == 0:
            return []
        vec = _normalize(query_embedding).reshape(1, -1).astype("float32")
        k = min(top_k, self._index.ntotal)
        scores, faiss_ids = self._index.search(vec, k)
        results = []
        for score, fid in zip(scores[0], faiss_ids[0]):
            if fid < 0:
                continue
            event_id = self._id_map.get(int(fid))
            if event_id is not None:
                results.append((event_id, float(score)))
        return results

    def size(self) -> int:
        return self._index.ntotal if self._index else 0

    def event_id_to_faiss_id(self, event_id: int) -> Optional[int]:
        for fid, eid in self._id_map.items():
            if eid == event_id:
                return fid
        return None


# ── Singleton ─────────────────────────────────────────────────────────────────

_store: Optional[VectorStore] = None


def get_store() -> VectorStore:
    global _store
    if _store is None:
        _store = VectorStore()
    return _store


# ── Helpers ───────────────────────────────────────────────────────────────────

def _normalize(vec: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(vec)
    if norm == 0:
        return vec
    return vec / norm
