"""
Session Detector - groups temporally-close events into work sessions.

Algorithm:
  1. Sort all un-sessioned events by timestamp
  2. Split on gaps > SESSION_GAP_MINUTES
  3. For each candidate session with enough events:
     - insert/update sessions table
     - back-fill event.session_id
     - compute dominant tags for the session label
"""
import json
import logging
from collections import Counter
from typing import Optional

from config import SESSION_GAP_MINUTES, SESSION_MIN_EVENTS
from storage.database import (
    get_all_events_ordered,
    insert_session,
    update_session,
    update_event_session,
    get_sessions,
)
from processing.keyword_extractor import keywords_from_events

log = logging.getLogger(__name__)


def detect_and_store_sessions() -> int:
    """Detect sessions from all events; returns count of new sessions created."""
    events = get_all_events_ordered()
    if len(events) < SESSION_MIN_EVENTS:
        return 0

    groups = _split_into_groups(events)
    created = 0
    for group in groups:
        if len(group) < SESSION_MIN_EVENTS:
            continue
        session_id = _persist_session(group)
        if session_id:
            created += 1
    return created


def _split_into_groups(events: list[dict]) -> list[list[dict]]:
    gap = SESSION_GAP_MINUTES * 60
    groups: list[list[dict]] = []
    current: list[dict] = []

    for event in events:
        if not current:
            current.append(event)
        elif event["timestamp"] - current[-1]["timestamp"] <= gap:
            current.append(event)
        else:
            groups.append(current)
            current = [event]
    if current:
        groups.append(current)
    return groups


def _persist_session(events: list[dict]) -> Optional[int]:
    start = events[0]["timestamp"]
    end = events[-1]["timestamp"]

    # Check for existing session in this time range
    existing = get_sessions(since=start - 1, until=end + 1, limit=1)
    if existing:
        session_id = existing[0]["id"]
        update_session(session_id, end_time=end, event_count=len(events))
    else:
        tags = _dominant_tags(events)
        label = _label_from_tags(tags)
        session_id = insert_session(
            start_time=start,
            end_time=end,
            label=label,
            tags=tags,
            event_count=len(events),
        )

    # Back-fill events that lack a session_id
    for event in events:
        if not event.get("session_id"):
            update_event_session(event["id"], session_id)

    return session_id


def _dominant_tags(events: list[dict]) -> list[str]:
    counter: Counter = Counter()
    for e in events:
        for t in json.loads(e.get("tags") or "[]"):
            counter[t] += 1
    return [t for t, _ in counter.most_common(5)]


def _label_from_tags(tags: list[str]) -> str:
    if not tags:
        return "Work Session"
    return " / ".join(tags[:2]).title()


def get_active_session(timestamp: float) -> Optional[dict]:
    """Return the session that was active at the given timestamp."""
    sessions = get_sessions(limit=200)
    for s in sessions:
        start = s.get("start_time") or 0
        end = s.get("end_time") or float("inf")
        if start <= timestamp <= end:
            return s
    return None
