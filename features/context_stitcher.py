"""
Cross-App Context Stitcher - finds related events across different sources
using temporal proximity and semantic similarity.

Example: given a file event, find browser tabs open around the same time
and clipboard items that shared keywords.
"""
import json
import logging
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from config import SESSION_GAP_MINUTES, SIMILARITY_THRESHOLD
from processing.embeddings import embed
from storage.database import get_event_by_id, query_events
from storage.vector_store import get_store

log = logging.getLogger(__name__)

_STITCH_WINDOW = SESSION_GAP_MINUTES * 60  # seconds around the anchor event


@dataclass
class ContextChain:
    anchor: dict
    before: list[dict] = field(default_factory=list)
    after: list[dict] = field(default_factory=list)
    semantic_neighbors: list[tuple[dict, float]] = field(default_factory=list)

    @property
    def all_events(self) -> list[dict]:
        return self.before + [self.anchor] + self.after

    def summarize(self) -> str:
        lines = [f"Context for: [{self.anchor['source'].upper()}] {self.anchor.get('title') or ''}"]
        if self.before:
            lines.append(f"\n  BEFORE ({len(self.before)} events):")
            for e in self.before[-3:]:
                lines.append(f"    [{e['source']}] {_preview(e)}")
        if self.after:
            lines.append(f"\n  AFTER ({len(self.after)} events):")
            for e in self.after[:3]:
                lines.append(f"    [{e['source']}] {_preview(e)}")
        if self.semantic_neighbors:
            lines.append(f"\n  RELATED (semantic):")
            for e, score in self.semantic_neighbors[:3]:
                lines.append(f"    [{e['source']}] {_preview(e)}  (score={score:.2f})")
        return "\n".join(lines)


def get_context_chain(event_id: int) -> Optional[ContextChain]:
    anchor = get_event_by_id(event_id)
    if not anchor:
        return None

    ts = anchor["timestamp"]
    window_events = query_events(
        since=ts - _STITCH_WINDOW,
        until=ts + _STITCH_WINDOW,
        limit=200,
    )

    before = [e for e in window_events if e["timestamp"] < ts and e["id"] != event_id]
    after = [e for e in window_events if e["timestamp"] > ts and e["id"] != event_id]

    # Semantic neighbours
    neighbors = _semantic_neighbors(anchor, top_k=5)

    return ContextChain(
        anchor=anchor,
        before=sorted(before, key=lambda e: e["timestamp"]),
        after=sorted(after, key=lambda e: e["timestamp"]),
        semantic_neighbors=neighbors,
    )


def stitch_related(events: list[dict], top_k: int = 5) -> list[tuple[dict, dict, float]]:
    """
    For a list of events, find cross-source pairs that are semantically related.
    Returns [(event_a, event_b, score)] sorted by score desc.
    """
    if len(events) < 2:
        return []

    texts = [e.get("content") or "" for e in events]
    store = get_store()
    pairs = []

    for i, event in enumerate(events):
        content = event.get("content") or ""
        if not content:
            continue
        vec = embed(content)
        candidates = store.search(vec, top_k=top_k + 1)
        for eid, score in candidates:
            if score < SIMILARITY_THRESHOLD:
                continue
            from storage.database import get_event_by_id
            other = get_event_by_id(eid)
            if other and other["id"] != event["id"] and other["source"] != event["source"]:
                pairs.append((event, other, score))

    # Deduplicate
    seen = set()
    unique = []
    for a, b, s in sorted(pairs, key=lambda x: -x[2]):
        key = tuple(sorted([a["id"], b["id"]]))
        if key not in seen:
            seen.add(key)
            unique.append((a, b, s))

    return unique[:top_k]


def _semantic_neighbors(anchor: dict, top_k: int = 5) -> list[tuple[dict, float]]:
    content = anchor.get("content") or ""
    if not content:
        return []
    store = get_store()
    vec = embed(content)
    candidates = store.search(vec, top_k=top_k + 1)
    results = []
    for eid, score in candidates:
        if score < SIMILARITY_THRESHOLD:
            continue
        from storage.database import get_event_by_id
        e = get_event_by_id(eid)
        if e and e["id"] != anchor["id"]:
            results.append((e, score))
    return results[:top_k]


def _preview(event: dict, length: int = 60) -> str:
    content = event.get("content") or event.get("title") or ""
    preview = content[:length].replace("\n", " ")
    return f"{preview}..." if len(content) > length else preview
