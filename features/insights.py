"""
Daily / Weekly Insights - generates reports on productivity patterns,
topic distribution, and activity summaries.
"""
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

from config import INSIGHTS_TOP_TAGS, INSIGHTS_TOP_SOURCES
from storage.database import (
    source_counts,
    tag_counts,
    query_events,
    get_sessions,
)
from features.timeline import replay_last_n_days


@dataclass
class InsightReport:
    period: str
    since: float
    until: float
    total_events: int
    source_breakdown: dict[str, int]
    top_tags: list[tuple[str, int]]
    active_days: int
    avg_events_per_day: float
    session_count: int
    busiest_hour: Optional[int]
    busiest_source: Optional[str]
    highlights: list[str] = field(default_factory=list)


def daily_report(date_str: Optional[str] = None) -> InsightReport:
    if date_str is None:
        date_str = datetime.now().strftime("%Y-%m-%d")
    dt = datetime.strptime(date_str, "%Y-%m-%d")
    since = dt.timestamp()
    until = (dt + timedelta(days=1)).timestamp()
    return _build_report(f"Daily Report - {date_str}", since, until)


def weekly_report(weeks_ago: int = 0) -> InsightReport:
    now = datetime.now()
    end = now - timedelta(weeks=weeks_ago)
    start = end - timedelta(weeks=1)
    label = f"Weekly Report - {start.strftime('%b %d')} to {end.strftime('%b %d, %Y')}"
    return _build_report(label, start.timestamp(), end.timestamp())


def _build_report(label: str, since: float, until: float) -> InsightReport:
    events = query_events(since=since, until=until, limit=100_000)
    sessions = get_sessions(since=since, until=until, limit=1000)

    source_map: dict[str, int] = {}
    hour_map: dict[int, int] = {}
    all_tags: dict[str, int] = {}

    for e in events:
        src = e.get("source", "unknown")
        source_map[src] = source_map.get(src, 0) + 1

        hour = datetime.fromtimestamp(e["timestamp"]).hour
        hour_map[hour] = hour_map.get(hour, 0) + 1

        for t in json.loads(e.get("tags") or "[]"):
            all_tags[t] = all_tags.get(t, 0) + 1

    active_dates = {
        datetime.fromtimestamp(e["timestamp"]).date()
        for e in events
    }

    top_tags = sorted(all_tags.items(), key=lambda x: x[1], reverse=True)[:INSIGHTS_TOP_TAGS]
    busiest_hour = max(hour_map, key=hour_map.get) if hour_map else None
    busiest_source = max(source_map, key=source_map.get) if source_map else None
    n_days = max((until - since) / 86400, 1)
    avg = len(events) / n_days

    highlights = _build_highlights(events, top_tags, busiest_hour, sessions)

    return InsightReport(
        period=label,
        since=since,
        until=until,
        total_events=len(events),
        source_breakdown=source_map,
        top_tags=top_tags,
        active_days=len(active_dates),
        avg_events_per_day=round(avg, 1),
        session_count=len(sessions),
        busiest_hour=busiest_hour,
        busiest_source=busiest_source,
        highlights=highlights,
    )


def _build_highlights(
    events: list[dict],
    top_tags: list,
    busiest_hour: Optional[int],
    sessions: list[dict],
) -> list[str]:
    h = []
    if top_tags:
        h.append(f"Most worked topic: {top_tags[0][0]} ({top_tags[0][1]} events)")
    if busiest_hour is not None:
        period = "morning" if busiest_hour < 12 else ("afternoon" if busiest_hour < 18 else "evening")
        h.append(f"Most productive time: {busiest_hour:02d}:00 ({period})")
    if sessions:
        total_mins = sum(
            ((s.get("end_time") or s["start_time"]) - s["start_time"]) / 60
            for s in sessions
        )
        h.append(f"Total focused work: {total_mins:.0f} minutes across {len(sessions)} sessions")
    return h


def format_report(report: InsightReport) -> str:
    lines = [
        f"\n{'='*60}",
        f"  {report.period}",
        f"{'='*60}",
        f"  Total events captured  : {report.total_events}",
        f"  Active days            : {report.active_days}",
        f"  Avg events/day         : {report.avg_events_per_day}",
        f"  Work sessions          : {report.session_count}",
        "",
        "  Source breakdown:",
    ]
    for src, cnt in sorted(report.source_breakdown.items(), key=lambda x: -x[1]):
        lines.append(f"    {src:<15} {cnt}")

    if report.top_tags:
        lines += ["", "  Top topics:"]
        for tag, cnt in report.top_tags:
            lines.append(f"    #{tag:<15} {cnt} events")

    if report.highlights:
        lines += ["", "  Highlights:"]
        for h in report.highlights:
            lines.append(f"    - {h}")

    lines.append(f"{'='*60}\n")
    return "\n".join(lines)
