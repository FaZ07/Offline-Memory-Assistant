"""
Auto-tagger - assigns semantic tags to events using keyword rules
and optional clustering.

Tags are stored as JSON arrays in the events.tags column.
"""
import json
import logging
import re
from typing import Optional

from config import KEYWORD_TAG_RULES
from storage.database import query_events, update_event_tags

log = logging.getLogger(__name__)


def tag_event(event_id: int, content: str, existing_tags: Optional[list[str]] = None) -> list[str]:
    """Compute and persist tags for a single event."""
    tags = set(existing_tags or [])
    content_lower = content.lower()

    for tag, keywords in KEYWORD_TAG_RULES.items():
        if any(kw in content_lower for kw in keywords):
            tags.add(tag)

    tags = list(tags)
    update_event_tags(event_id, tags)
    return tags


def tag_all_untagged(limit: int = 1000) -> int:
    """Tag all events that currently have no tags. Returns count tagged."""
    events = query_events(limit=limit)
    tagged = 0
    for event in events:
        existing = json.loads(event.get("tags") or "[]")
        if existing:
            continue
        content = event.get("content") or ""
        new_tags = _compute_tags(content)
        if new_tags:
            update_event_tags(event["id"], new_tags)
            tagged += 1
    return tagged


def retag_all(limit: int = 10_000) -> int:
    """Re-apply tag rules to all events (useful after updating KEYWORD_TAG_RULES)."""
    events = query_events(limit=limit)
    for event in events:
        existing = json.loads(event.get("tags") or "[]")
        content = event.get("content") or ""
        url = event.get("url") or ""
        combined = f"{content} {url}"
        new_tags = _compute_tags(combined)
        if set(new_tags) != set(existing):
            update_event_tags(event["id"], new_tags)
    return len(events)


def _compute_tags(text: str) -> list[str]:
    text_lower = text.lower()
    tags = set()
    for tag, keywords in KEYWORD_TAG_RULES.items():
        if any(kw in text_lower for kw in keywords):
            tags.add(tag)
    return sorted(tags)


def suggest_tags(content: str) -> list[str]:
    """Return candidate tags for content without persisting."""
    return _compute_tags(content)
