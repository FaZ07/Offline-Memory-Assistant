"""
Memory Replay / Timeline — generate chronological activity timelines
grouped by hour, day, or session.
"""
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

from storage.database import get_events_in_range, query_events, get_sessions, get_session_events


@dataclass
class TimelineEntry:
    timestamp: float
    source: str
    title: str
    content_preview: str
    file_path: Optional[str]
    url: Optional[str]
    tags: list[str]
    session_id: Optional[int]

    @property
    def dt(self) -> datetime:
        return datetime.fromtimestamp(self.timestamp)

    @property
    def time_str(self) -> str:
        return self.dt.strftime("%H:%M")

    @property
    def date_str(self) -> str:
        return self.dt.strftime("%Y-%m-%d")


@dataclass
class TimelineDay:
    date: str
    entries: list[TimelineEntry] = field(default_factory=list)

    @property
    def event_count(self) -> int:
        return len(self.entries)

    @property
    def source_summary(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for e in self.entries:
            counts[e.source] = counts.get(e.source, 0) + 1
        return counts


def build_timeline(
    since: Optional[float] = None,
    until: Optional[float] = None,
    source: Optional[str] = None,
    limit: int = 500,
) -> list[TimelineDay]:
    """Return day-grouped timeline for the given range."""
    events = query_events(source=source, since=since, until=until, limit=limit)
    events.sort(key=lambda e: e["timestamp"])

    days: dict[str, TimelineDay] = {}
    for event in events:
        entry = _event_to_entry(event)
        date = entry.date_str
        if date not in days:
            days[date] = TimelineDay(date=date)
        days[date].entries.append(entry)

    return sorted(days.values(), key=lambda d: d.date)


def build_session_timeline(session_id: int) -> list[TimelineEntry]:
    """Return all events in a session as ordered timeline entries."""
    events = get_session_events(session_id)
    return [_event_to_entry(e) for e in events]


def replay_day(date_str: str) -> TimelineDay:
    """Get complete activity timeline for a specific date (YYYY-MM-DD)."""
    dt = datetime.strptime(date_str, "%Y-%m-%d")
    since = dt.timestamp()
    until = (dt + timedelta(days=1)).timestamp()
    days = build_timeline(since=since, until=until)
    return days[0] if days else TimelineDay(date=date_str)


def replay_yesterday() -> TimelineDay:
    yesterday = datetime.now() - timedelta(days=1)
    return replay_day(yesterday.strftime("%Y-%m-%d"))


def replay_last_n_days(n: int = 7) -> list[TimelineDay]:
    since = (datetime.now() - timedelta(days=n)).timestamp()
    return build_timeline(since=since)


def _event_to_entry(event: dict) -> TimelineEntry:
    content = event.get("content") or ""
    preview = content[:200].replace("\n", " ")
    tags = json.loads(event.get("tags") or "[]")
    return TimelineEntry(
        timestamp=event["timestamp"],
        source=event["source"],
        title=event.get("title") or _source_icon(event["source"]),
        content_preview=preview,
        file_path=event.get("file_path"),
        url=event.get("url"),
        tags=tags,
        session_id=event.get("session_id"),
    )


def _source_icon(source: str) -> str:
    return {
        "file": "File",
        "browser": "Browser",
        "clipboard": "Clipboard",
        "screenshot": "Screenshot",
    }.get(source, source.title())
