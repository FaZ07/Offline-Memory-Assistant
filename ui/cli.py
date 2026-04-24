"""
Interactive CLI for the Offline Digital Memory Assistant.
Supports natural-language queries, timeline replay, and all feature commands.
"""
import json
import logging
import sys
import time
from datetime import datetime
from typing import Optional

from config import DEFAULT_TOP_K

log = logging.getLogger(__name__)

# ANSI colours (degrade gracefully on Windows)
_USE_COLOR = sys.stdout.isatty()

def _c(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _USE_COLOR else text

BOLD   = lambda t: _c(t, "1")
DIM    = lambda t: _c(t, "2")
GREEN  = lambda t: _c(t, "32")
CYAN   = lambda t: _c(t, "36")
YELLOW = lambda t: _c(t, "33")
RED    = lambda t: _c(t, "31")
BLUE   = lambda t: _c(t, "34")

_SOURCE_COLOR = {
    "file":       BLUE,
    "browser":    GREEN,
    "clipboard":  YELLOW,
    "screenshot": CYAN,
}


def run_cli() -> None:
    """Entry point for the interactive CLI."""
    _print_banner()
    _ensure_db()
    print(GREEN("System ready. Type /help for commands.\n"))

    while True:
        try:
            raw = input(BOLD("memory> ")).strip()
        except (KeyboardInterrupt, EOFError):
            print("\nBye.")
            break

        if not raw:
            continue

        if raw.startswith("/"):
            _handle_command(raw)
        else:
            _handle_search(raw)


def _handle_command(raw: str) -> None:
    parts = raw.split(maxsplit=2)
    cmd = parts[0].lower()

    if cmd == "/help":
        _print_help()

    elif cmd == "/search":
        query = " ".join(parts[1:]) if len(parts) > 1 else ""
        _handle_search(query)

    elif cmd == "/timeline":
        days = int(parts[1]) if len(parts) > 1 else 3
        _cmd_timeline(days)

    elif cmd == "/today":
        _cmd_today()

    elif cmd == "/yesterday":
        _cmd_yesterday()

    elif cmd == "/sessions":
        _cmd_sessions()

    elif cmd == "/session":
        sid = int(parts[1]) if len(parts) > 1 else None
        if sid:
            _cmd_session_detail(sid)

    elif cmd == "/insights":
        mode = parts[1] if len(parts) > 1 else "daily"
        _cmd_insights(mode)

    elif cmd == "/context":
        eid = int(parts[1]) if len(parts) > 1 else None
        if eid:
            _cmd_context(eid)

    elif cmd == "/suggestions":
        _cmd_suggestions()

    elif cmd == "/forgot":
        _cmd_forgot()

    elif cmd == "/duplicates":
        _cmd_duplicates()

    elif cmd == "/tag":
        _cmd_retag()

    elif cmd == "/detect-sessions":
        _cmd_detect_sessions()

    elif cmd == "/stats":
        _cmd_stats()

    elif cmd == "/source":
        src = parts[1] if len(parts) > 1 else None
        query = parts[2] if len(parts) > 2 else ""
        _handle_search(query, source=src)

    elif cmd == "/since":
        hours = float(parts[1]) if len(parts) > 1 else 24
        query = parts[2] if len(parts) > 2 else ""
        _handle_search(query, since_hours=hours)

    elif cmd == "/quit" or cmd == "/exit":
        print("Bye.")
        sys.exit(0)

    else:
        print(RED(f"Unknown command: {cmd}. Type /help for usage."))


def _handle_search(
    query: str,
    source: Optional[str] = None,
    since_hours: Optional[float] = None,
    top_k: int = DEFAULT_TOP_K,
) -> None:
    if not query:
        print(YELLOW("Please enter a search query."))
        return

    from retrieval.search_engine import search_text
    t0 = time.time()
    results = search_text(
        query,
        top_k=top_k,
        source=source,
        since_hours=since_hours,
    )
    elapsed = (time.time() - t0) * 1000

    if not results:
        print(YELLOW("No results found."))
        return

    print(f"\n{BOLD(f'Results for: {query!r}')}  ({elapsed:.0f}ms)\n")
    for i, r in enumerate(results, 1):
        src_color = _SOURCE_COLOR.get(r.source, DIM)
        src_badge = src_color(f"[{r.source.upper()}]")
        score_str = DIM(f"score={r.score:.3f}")
        dt_str = DIM(r.datetime_str)
        title = BOLD(r.title or "—")

        print(f"  {i:2}. {src_badge} {title}  {dt_str}  {score_str}")

        if r.file_path:
            print(f"      {DIM('file:')} {r.file_path[-70:]}")
        if r.url:
            print(f"      {DIM('url:')}  {r.url[:70]}")
        if r.tags:
            print(f"      {DIM('tags:')} {', '.join(r.tags)}")

        preview = r.content[:180].replace("\n", " ")
        print(f"      {DIM(preview)}")
        print(f"      {DIM(f'event_id={r.event_id}  /context {r.event_id}')}\n")


def _cmd_timeline(days: int) -> None:
    from features.timeline import replay_last_n_days
    timeline = replay_last_n_days(days)

    print(f"\n{BOLD(f'Activity Timeline — last {days} days')}\n")
    for day in timeline:
        print(f"  {CYAN(day.date)}  ({day.event_count} events)")
        src_sum = "  ".join(
            f"{src}:{cnt}" for src, cnt in sorted(day.source_summary.items())
        )
        print(f"  {DIM(src_sum)}")
        for entry in day.entries[:5]:
            icon = _SOURCE_COLOR.get(entry.source, DIM)(f"• {entry.source[:4]}")
            print(f"    {DIM(entry.time_str)}  {icon}  {entry.title}")
        if day.event_count > 5:
            print(f"    {DIM(f'... and {day.event_count - 5} more')}")
        print()


def _cmd_today() -> None:
    today = datetime.now().strftime("%Y-%m-%d")
    from features.timeline import replay_day
    day = replay_day(today)
    print(f"\n{BOLD('Today — ' + today)}  ({day.event_count} events)\n")
    _print_day(day)


def _cmd_yesterday() -> None:
    from features.timeline import replay_yesterday
    day = replay_yesterday()
    print(f"\n{BOLD('Yesterday — ' + day.date)}  ({day.event_count} events)\n")
    _print_day(day)


def _print_day(day) -> None:
    for entry in day.entries:
        icon = _SOURCE_COLOR.get(entry.source, DIM)(f"[{entry.source[:4].upper()}]")
        print(f"  {DIM(entry.time_str)}  {icon}  {entry.title}")
        print(f"         {DIM(entry.content_preview[:100])}\n")


def _cmd_sessions() -> None:
    from storage.database import get_sessions
    sessions = get_sessions(limit=10)
    print(f"\n{BOLD('Recent work sessions:')}\n")
    for s in sessions:
        start = datetime.fromtimestamp(s["start_time"]).strftime("%Y-%m-%d %H:%M")
        end_ts = s.get("end_time")
        end = datetime.fromtimestamp(end_ts).strftime("%H:%M") if end_ts else "ongoing"
        label = s.get("label") or "Session"
        tags = json.loads(s.get("tags") or "[]")
        print(f"  #{s['id']:3}  {CYAN(start)} → {end}  {BOLD(label)}  "
              f"{DIM(str(s.get('event_count', '?')) + ' events')}")
        if tags:
            print(f"       Tags: {', '.join(tags)}")
    print()


def _cmd_session_detail(session_id: int) -> None:
    from features.timeline import build_session_timeline
    entries = build_session_timeline(session_id)
    print(f"\n{BOLD(f'Session #{session_id} — {len(entries)} events')}\n")
    for entry in entries:
        icon = _SOURCE_COLOR.get(entry.source, DIM)(f"[{entry.source[:4].upper()}]")
        print(f"  {DIM(entry.time_str)}  {icon}  {entry.title}")
        print(f"         {DIM(entry.content_preview[:100])}\n")


def _cmd_insights(mode: str) -> None:
    from features.insights import daily_report, weekly_report, format_report
    report = weekly_report() if mode == "weekly" else daily_report()
    print(format_report(report))


def _cmd_context(event_id: int) -> None:
    from features.context_stitcher import get_context_chain
    chain = get_context_chain(event_id)
    if not chain:
        print(RED(f"Event {event_id} not found."))
        return
    print(f"\n{BOLD('Why Did I Open This? — Context Chain')}\n")
    print(chain.summarize())
    print()


def _cmd_suggestions() -> None:
    from features.predictive import suggest_next
    suggestions = suggest_next()
    if not suggestions:
        print(YELLOW("No suggestions available yet (need more data)."))
        return
    print(f"\n{BOLD('Predicted next activities:')}\n")
    for i, s in enumerate(suggestions, 1):
        conf = f"{s['confidence']*100:.0f}%"
        print(f"  {i}. {BOLD(s['title'])}  {DIM('(' + s['source'] + ')')}  "
              f"{GREEN(conf + ' confidence')}")
        print(f"     {DIM(s['reason'])}\n")


def _cmd_forgot() -> None:
    from features.forgot_detector import detect_interrupted_tasks, format_interrupted_tasks
    tasks = detect_interrupted_tasks()
    print(format_interrupted_tasks(tasks))


def _cmd_duplicates() -> None:
    from features.duplicate_detector import detect_duplicate_work, format_duplicates
    groups = detect_duplicate_work()
    print(format_duplicates(groups))


def _cmd_retag() -> None:
    from features.auto_tagger import tag_all_untagged
    n = tag_all_untagged(limit=5000)
    print(GREEN(f"Tagged {n} events."))


def _cmd_detect_sessions() -> None:
    from features.session_detector import detect_and_store_sessions
    n = detect_and_store_sessions()
    print(GREEN(f"Detected {n} new sessions."))


def _cmd_stats() -> None:
    from storage.database import count_events, source_counts
    from storage.vector_store import get_store
    total = count_events()
    sources = source_counts()
    indexed = get_store().size()
    print(f"\n{BOLD('System Statistics')}\n")
    print(f"  Total events  : {total}")
    print(f"  Indexed vecs  : {indexed}")
    for src, cnt in sorted(sources.items(), key=lambda x: -x[1]):
        print(f"  {src:<15}: {cnt}")
    print()


def _ensure_db() -> None:
    from storage.database import init_db
    init_db()


def _print_banner() -> None:
    print(CYAN("""
  ╔══════════════════════════════════════════════════════╗
  ║      Offline Digital Memory Assistant  v1.0          ║
  ║      Privacy-first · Fully local · Semantic search   ║
  ╚══════════════════════════════════════════════════════╝
"""))


def _print_help() -> None:
    print(f"""
{BOLD('Commands:')}
  {CYAN('<query>')}               Semantic search across all memory
  {CYAN('/search <query>')}       Explicit search
  {CYAN('/source <src> <query>')} Search by source (file|browser|clipboard|screenshot)
  {CYAN('/since <hours> <q>')}    Search within last N hours
  {CYAN('/today')}                Show today's activity
  {CYAN('/yesterday')}            Show yesterday's activity
  {CYAN('/timeline [days]')}      Activity timeline (default: 3 days)
  {CYAN('/sessions')}             List recent work sessions
  {CYAN('/session <id>')}         Show events in a specific session
  {CYAN('/insights [daily|weekly]')} Productivity report
  {CYAN('/context <event_id>')}   Why did I open this? — context chain
  {CYAN('/suggestions')}          Predict next likely activity
  {CYAN('/forgot')}               Show interrupted/unfinished tasks
  {CYAN('/duplicates')}           Detect repeated work
  {CYAN('/detect-sessions')}      Re-run session detection
  {CYAN('/tag')}                  Re-apply auto-tags to all events
  {CYAN('/stats')}                System statistics
  {CYAN('/quit')}                 Exit

{BOLD('Tips:')}
  • Queries are natural language — no special syntax needed
  • Use /context <id> on any search result to see its full history
  • Run /detect-sessions after importing large history batches
""")
