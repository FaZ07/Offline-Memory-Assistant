"""
Base class and shared helpers for all ingestion sources.
Each source implements `start()` / `stop()` and emits events via `_ingest()`.
"""
import hashlib
import logging
import threading
import time
from abc import ABC, abstractmethod
from typing import Optional

from config import NO_TRACK_ZONES, NO_TRACK_EXTENSIONS
from processing.text_cleaner import clean, is_meaningful
from processing.embeddings import embed
from processing.chunker import chunk_text, should_chunk
from processing.keyword_extractor import extract_keywords
from storage.database import (
    insert_event,
    update_event_faiss_id,
    event_exists,
)
from storage.vector_store import get_store

log = logging.getLogger(__name__)


class BaseIngester(ABC):
    name: str = "base"

    def __init__(self) -> None:
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

    def start(self) -> None:
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run, daemon=True, name=f"ingester-{self.name}"
        )
        self._thread.start()
        log.info("%s ingester started", self.name)

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)
        log.info("%s ingester stopped", self.name)

    @abstractmethod
    def _run(self) -> None: ...

    # -- Shared ingestion pipeline ---------------------------------------------

    def _ingest(
        self,
        *,
        timestamp: float,
        source: str,
        raw_content: str,
        file_path: Optional[str] = None,
        url: Optional[str] = None,
        title: Optional[str] = None,
    ) -> None:
        """Clean, embed, and store a captured event."""
        if self._is_blocked(file_path):
            return

        content = clean(raw_content)
        if not is_meaningful(content):
            return

        checksum = _checksum(content)
        if event_exists(checksum):
            return  # deduplicate

        store = get_store()

        if should_chunk(content):
            chunks = chunk_text(content)
            for chunk in chunks:
                csum = _checksum(chunk.text)
                if event_exists(csum):
                    continue
                event_id = insert_event(
                    timestamp=timestamp,
                    source=source,
                    content=chunk.text,
                    file_path=file_path,
                    url=url,
                    title=title,
                    checksum=csum,
                )
                embedding = embed(chunk.text)
                faiss_id = store.add(embedding, event_id)
                update_event_faiss_id(event_id, faiss_id)
        else:
            event_id = insert_event(
                timestamp=timestamp,
                source=source,
                content=content,
                file_path=file_path,
                url=url,
                title=title,
                checksum=checksum,
            )
            embedding = embed(content)
            faiss_id = store.add(embedding, event_id)
            update_event_faiss_id(event_id, faiss_id)

        store.save()

    @staticmethod
    def _is_blocked(path: Optional[str]) -> bool:
        if not path:
            return False
        from pathlib import Path
        p = Path(path)
        if p.suffix.lower() in NO_TRACK_EXTENSIONS:
            return True
        for zone in NO_TRACK_ZONES:
            try:
                p.relative_to(zone)
                return True
            except ValueError:
                pass
        return False


def _checksum(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()[:16]
