"""
Duplicate Thinking Detector — identifies repeated searches and redundant work.

Detects:
  1. Near-duplicate search queries (semantic similarity)
  2. Files opened/edited multiple times within a session
  3. Clipboard content that was pasted multiple times
"""
import json
import logging
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from config import SIMILARITY_THRESHOLD
from processing.embeddings import embed_batch
from storage.database import query_events

log = logging.getLogger(__name__)


@dataclass
class DuplicateGroup:
    kind: str                        # search|file|clipboard
    events: list[dict]
    similarity: float
    description: str


def detect_duplicate_work(lookback_hours: float = 168) -> list[DuplicateGroup]:
    """Return groups of duplicate/repeated work from the last N hours."""
    since = time.time() - lookback_hours * 3600
    events = query_events(since=since, limit=10_000)
    duplicates: list[DuplicateGroup] = []

    duplicates.extend(_detect_repeated_files(events))
    duplicates.extend(_detect_repeated_clipboard(events))
    duplicates.extend(_detect_semantic_duplicates(events))

    return duplicates


def _detect_repeated_files(events: list[dict]) -> list[DuplicateGroup]:
    path_events: dict[str, list[dict]] = {}
    for e in events:
        fp = e.get("file_path")
        if fp:
            path_events.setdefault(fp, []).append(e)

    groups = []
    for path, evs in path_events.items():
        if len(evs) >= 3:
            groups.append(DuplicateGroup(
                kind="file",
                events=evs,
                similarity=1.0,
                description=f"File opened {len(evs)}x: {path[-60:]}",
            ))
    return groups


def _detect_repeated_clipboard(events: list[dict]) -> list[DuplicateGroup]:
    clipboard_events = [e for e in events if e["source"] == "clipboard"]
    if len(clipboard_events) < 2:
        return []

    # Group exact duplicates by checksum
    seen: dict[str, list[dict]] = {}
    for e in clipboard_events:
        key = e.get("checksum") or (e.get("content") or "")[:50]
        seen.setdefault(key, []).append(e)

    groups = []
    for key, evs in seen.items():
        if len(evs) >= 2:
            preview = (evs[0].get("content") or "")[:50]
            groups.append(DuplicateGroup(
                kind="clipboard",
                events=evs,
                similarity=1.0,
                description=f"Clipboard copied {len(evs)}x: {preview!r}",
            ))
    return groups


def _detect_semantic_duplicates(events: list[dict], threshold: float = 0.92) -> list[DuplicateGroup]:
    """Find pairs of events with very high semantic similarity (different sources)."""
    candidates = [
        e for e in events
        if (e.get("content") or "")
        and e["source"] in ("browser", "file")
    ][:200]

    if len(candidates) < 2:
        return []

    texts = [e.get("content", "")[:300] for e in candidates]
    try:
        embeddings = embed_batch(texts)
    except Exception:
        return []

    # Pairwise cosine (already normalised from embed_batch)
    sim_matrix = embeddings @ embeddings.T
    groups = []
    seen_pairs: set[tuple] = set()

    for i in range(len(candidates)):
        for j in range(i + 1, len(candidates)):
            if sim_matrix[i, j] >= threshold:
                pair = (candidates[i]["id"], candidates[j]["id"])
                if pair not in seen_pairs:
                    seen_pairs.add(pair)
                    if candidates[i]["source"] != candidates[j]["source"]:
                        groups.append(DuplicateGroup(
                            kind="search",
                            events=[candidates[i], candidates[j]],
                            similarity=float(sim_matrix[i, j]),
                            description=(
                                f"Similar content across {candidates[i]['source']} + "
                                f"{candidates[j]['source']} (score={sim_matrix[i,j]:.2f})"
                            ),
                        ))

    return groups[:10]


def format_duplicates(groups: list[DuplicateGroup]) -> str:
    if not groups:
        return "No duplicate work detected."
    lines = ["\n  Repeated work detected:"]
    for i, g in enumerate(groups, 1):
        lines.append(f"  {i}. [{g.kind.upper()}] {g.description}")
    return "\n".join(lines)
