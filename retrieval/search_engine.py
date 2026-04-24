"""
Retrieval engine — combines FAISS similarity search with SQLite metadata filters
and a blended ranking function (similarity + recency + frequency).
"""
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

from config import DEFAULT_TOP_K, SIMILARITY_THRESHOLD, RECENCY_WEIGHT
from processing.embeddings import embed
from storage.database import get_event_by_faiss_id, query_events, count_events
from storage.vector_store import get_store

log = logging.getLogger(__name__)


@dataclass
class SearchResult:
    event_id: int
    score: float
    source: str
    timestamp: float
    content: str
    file_path: Optional[str]
    url: Optional[str]
    title: Optional[str]
    tags: list[str]
    session_id: Optional[int]

    @property
    def datetime_str(self) -> str:
        return datetime.fromtimestamp(self.timestamp).strftime("%Y-%m-%d %H:%M")


@dataclass
class SearchQuery:
    text: str
    top_k: int = DEFAULT_TOP_K
    source: Optional[str] = None         # file|browser|clipboard|screenshot
    since: Optional[float] = None        # unix timestamp
    until: Optional[float] = None        # unix timestamp
    tags: Optional[list[str]] = None
    min_score: float = SIMILARITY_THRESHOLD


def search(query: SearchQuery) -> list[SearchResult]:
    """
    Full semantic search pipeline:
      1. Embed query
      2. FAISS similarity search
      3. SQLite metadata filter
      4. Blend + re-rank
    """
    store = get_store()
    if store.size() == 0:
        log.debug("Index is empty")
        return []

    # Fetch extra candidates to allow for post-filter attrition
    vec = embed(query.text)
    candidates = store.search(vec, top_k=query.top_k * 5)

    results = []
    total_events = max(count_events(), 1)
    now = time.time()

    for event_id, sim_score in candidates:
        if sim_score < query.min_score:
            continue
        event = get_event_by_faiss_id(
            # faiss_id is the index in the store; event_id maps back
            _get_faiss_id_for_event(event_id, store)
        )
        if event is None:
            # Fallback: look up by event_id
            from storage.database import get_event_by_id
            event = get_event_by_id(event_id)
        if event is None:
            continue

        # Metadata filters
        if query.source and event.get("source") != query.source:
            continue
        if query.since and event["timestamp"] < query.since:
            continue
        if query.until and event["timestamp"] > query.until:
            continue

        tags = json.loads(event.get("tags") or "[]")
        if query.tags:
            if not any(t in tags for t in query.tags):
                continue

        # Blended score: similarity + recency decay
        age_days = (now - event["timestamp"]) / 86400
        recency = 1.0 / (1.0 + age_days * 0.1)
        blended = (1 - RECENCY_WEIGHT) * sim_score + RECENCY_WEIGHT * recency

        results.append(
            SearchResult(
                event_id=event["id"],
                score=round(blended, 4),
                source=event["source"],
                timestamp=event["timestamp"],
                content=event.get("content") or "",
                file_path=event.get("file_path"),
                url=event.get("url"),
                title=event.get("title"),
                tags=tags,
                session_id=event.get("session_id"),
            )
        )

    results.sort(key=lambda r: r.score, reverse=True)
    return results[: query.top_k]


def _get_faiss_id_for_event(event_id: int, store) -> int:
    """Return the faiss_id stored in the event row (fallback: linear scan)."""
    from storage.database import get_event_by_id
    event = get_event_by_id(event_id)
    if event and event.get("faiss_id") is not None:
        return event["faiss_id"]
    return -1


# ── Convenience query builders ─────────────────────────────────────────────────

def search_text(
    text: str,
    *,
    top_k: int = DEFAULT_TOP_K,
    source: Optional[str] = None,
    since_hours: Optional[float] = None,
    since_days: Optional[float] = None,
    tags: Optional[list[str]] = None,
) -> list[SearchResult]:
    since = None
    if since_hours:
        since = time.time() - since_hours * 3600
    elif since_days:
        since = time.time() - since_days * 86400
    return search(
        SearchQuery(
            text=text,
            top_k=top_k,
            source=source,
            since=since,
            tags=tags,
        )
    )


def search_yesterday_evening(query: str) -> list[SearchResult]:
    now = datetime.now()
    yesterday = now - timedelta(days=1)
    since = yesterday.replace(hour=17, minute=0, second=0).timestamp()
    until = yesterday.replace(hour=23, minute=59, second=59).timestamp()
    return search(SearchQuery(text=query, since=since, until=until))


def search_today(query: str, top_k: int = DEFAULT_TOP_K) -> list[SearchResult]:
    today = datetime.now().replace(hour=0, minute=0, second=0)
    return search(SearchQuery(text=query, since=today.timestamp(), top_k=top_k))
