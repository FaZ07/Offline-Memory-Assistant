"""
"Forgot Something" Detector - identifies interrupted workflows.

An interrupted workflow is detected when:
  - A file/URL was accessed but not revisited within the session
  - A session ended without a natural completion pattern
  - Related content was accessed across sources without an obvious resolution
"""
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

from config import SESSION_GAP_MINUTES
from storage.database import query_events, get_sessions, get_session_events

log = logging.getLogger(__name__)

_INTERRUPTION_THRESHOLD = 0.4    # fraction of session without revisit


@dataclass
class InterruptedTask:
    event_id: int
    title: str
    source: str
    started_at: float
    last_seen_at: float
    session_id: Optional[int]
    tags: list[str]

    @property
    def age_hours(self) -> float:
        return (time.time() - self.last_seen_at) / 3600

    @property
    def started_str(self) -> str:
        return datetime.fromtimestamp(self.started_at).strftime("%Y-%m-%d %H:%M")

    def describe(self) -> str:
        h = self.age_hours
        age_str = f"{h:.0f}h ago" if h < 24 else f"{h/24:.0f}d ago"
        return (
            f"[{self.source.upper()}] {self.title}  "
            f"(started {self.started_str}, last seen {age_str})"
        )


def detect_interrupted_tasks(lookback_hours: float = 72) -> list[InterruptedTask]:
    """
    Return a list of likely interrupted tasks from the last N hours.
    """
    since = time.time() - lookback_hours * 3600
    events = query_events(since=since, limit=10_000)
    if not events:
        return []

    # Group events by file/URL key
    activity: dict[str, list[dict]] = {}
    for e in events:
        key = e.get("file_path") or e.get("url") or ""
        if not key:
            continue
        activity.setdefault(key, []).append(e)

    interrupted: list[InterruptedTask] = []
    gap = SESSION_GAP_MINUTES * 60

    for key, evs in activity.items():
        evs_sorted = sorted(evs, key=lambda e: e["timestamp"])
        first = evs_sorted[0]
        last = evs_sorted[-1]

        # Single-visit item: accessed once and never returned to
        if len(evs_sorted) == 1:
            age = time.time() - last["timestamp"]
            # Only flag if it was recent enough to be relevant
            if age < lookback_hours * 3600 * 0.5:
                interrupted.append(
                    InterruptedTask(
                        event_id=first["id"],
                        title=first.get("title") or key[:80],
                        source=first["source"],
                        started_at=first["timestamp"],
                        last_seen_at=last["timestamp"],
                        session_id=first.get("session_id"),
                        tags=json.loads(first.get("tags") or "[]"),
                    )
                )
        else:
            # Multi-visit: check if there was a long gap at the end
            last_gap = time.time() - last["timestamp"]
            if last_gap > gap * 3:
                interrupted.append(
                    InterruptedTask(
                        event_id=last["id"],
                        title=last.get("title") or key[:80],
                        source=last["source"],
                        started_at=first["timestamp"],
                        last_seen_at=last["timestamp"],
                        session_id=last.get("session_id"),
                        tags=json.loads(last.get("tags") or "[]"),
                    )
                )

    # Sort by recency (most recently interrupted first)
    interrupted.sort(key=lambda t: t.last_seen_at, reverse=True)
    return interrupted[:10]


def format_interrupted_tasks(tasks: list[InterruptedTask]) -> str:
    if not tasks:
        return "No interrupted tasks detected."
    lines = ["\n  Possibly unfinished tasks:"]
    for i, t in enumerate(tasks, 1):
        lines.append(f"  {i}. {t.describe()}")
        if t.tags:
            lines.append(f"     Tags: {', '.join(t.tags)}")
    return "\n".join(lines)
