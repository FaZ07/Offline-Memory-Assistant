"""
Predictive Suggestions - suggest what the user is likely to work on next
based on time-of-day patterns and historical activity sequences.
"""
import json
import logging
from collections import Counter, defaultdict
from datetime import datetime
from typing import Optional

from storage.database import query_events

log = logging.getLogger(__name__)


def suggest_next(top_k: int = 5) -> list[dict]:
    """
    Predict the next likely activity based on:
    1. Current time-of-day pattern (what happens at this hour?)
    2. Recent activity continuity (what follows the last event type?)
    """
    now = datetime.now()
    current_hour = now.hour

    recent = query_events(limit=20)
    last_source = recent[0]["source"] if recent else None

    # Time-of-day heuristic: look at historical events at this hour
    all_events = query_events(limit=5000)
    hour_events = [
        e for e in all_events
        if datetime.fromtimestamp(e["timestamp"]).hour == current_hour
    ]

    # Gather candidate files/URLs by frequency
    candidates: dict[str, dict] = {}
    for e in hour_events:
        key = e.get("file_path") or e.get("url") or e.get("title") or ""
        if not key:
            continue
        if key not in candidates:
            candidates[key] = {
                "key": key,
                "source": e["source"],
                "title": e.get("title") or key[:60],
                "count": 0,
                "tags": json.loads(e.get("tags") or "[]"),
                "last_seen": e["timestamp"],
            }
        candidates[key]["count"] += 1
        candidates[key]["last_seen"] = max(
            candidates[key]["last_seen"], e["timestamp"]
        )

    sorted_candidates = sorted(
        candidates.values(),
        key=lambda c: (c["count"], c["last_seen"]),
        reverse=True,
    )

    suggestions = []
    for c in sorted_candidates[:top_k]:
        suggestions.append({
            "title": c["title"],
            "source": c["source"],
            "confidence": min(c["count"] / max(len(hour_events), 1), 1.0),
            "tags": c["tags"],
            "reason": f"You often work on this at {current_hour:02d}:00",
        })

    if not suggestions and last_source:
        # Fallback: most recent events of the same source
        similar = [e for e in recent if e["source"] == last_source][:top_k]
        for e in similar:
            suggestions.append({
                "title": e.get("title") or e.get("file_path") or "Recent item",
                "source": e["source"],
                "confidence": 0.3,
                "tags": json.loads(e.get("tags") or "[]"),
                "reason": "Continuation of recent activity",
            })

    return suggestions


def activity_pattern_by_hour() -> dict[int, dict[str, int]]:
    """Return {hour: {source: count}} for the last 14 days."""
    import time
    since = time.time() - 14 * 86400
    events = query_events(since=since, limit=50_000)
    pattern: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for e in events:
        hour = datetime.fromtimestamp(e["timestamp"]).hour
        pattern[hour][e["source"]] += 1
    return {h: dict(v) for h, v in pattern.items()}
