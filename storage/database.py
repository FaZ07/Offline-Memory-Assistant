"""
SQLite storage layer — schema creation, CRUD, and query helpers.
Single connection pool via thread-local storage for concurrency safety.
"""
import sqlite3
import threading
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Optional
from pathlib import Path

from config import DB_PATH

log = logging.getLogger(__name__)

_local = threading.local()


def _get_conn() -> sqlite3.Connection:
    if not hasattr(_local, "conn") or _local.conn is None:
        _local.conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        _local.conn.row_factory = sqlite3.Row
        _local.conn.execute("PRAGMA journal_mode=WAL")
        _local.conn.execute("PRAGMA synchronous=NORMAL")
        _local.conn.execute("PRAGMA foreign_keys=ON")
    return _local.conn


def init_db() -> None:
    conn = _get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS events (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp   REAL    NOT NULL,
            source      TEXT    NOT NULL,   -- file|browser|clipboard|screenshot
            content     TEXT,
            file_path   TEXT,
            url         TEXT,
            title       TEXT,
            tags        TEXT    DEFAULT '[]',
            session_id  INTEGER,
            faiss_id    INTEGER UNIQUE,
            checksum    TEXT,
            created_at  REAL    DEFAULT (unixepoch('now'))
        );

        CREATE TABLE IF NOT EXISTS sessions (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            start_time  REAL    NOT NULL,
            end_time    REAL,
            label       TEXT,
            tags        TEXT    DEFAULT '[]',
            event_count INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS no_track_zones (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            pattern TEXT UNIQUE NOT NULL,
            kind    TEXT NOT NULL   -- path|extension|app
        );

        CREATE INDEX IF NOT EXISTS idx_events_timestamp  ON events(timestamp);
        CREATE INDEX IF NOT EXISTS idx_events_source     ON events(source);
        CREATE INDEX IF NOT EXISTS idx_events_session_id ON events(session_id);
        CREATE INDEX IF NOT EXISTS idx_events_faiss_id   ON events(faiss_id);
        CREATE INDEX IF NOT EXISTS idx_events_checksum   ON events(checksum);
    """)
    conn.commit()
    log.info("Database initialised at %s", DB_PATH)


# ── Event CRUD ────────────────────────────────────────────────────────────────

def insert_event(
    *,
    timestamp: float,
    source: str,
    content: Optional[str] = None,
    file_path: Optional[str] = None,
    url: Optional[str] = None,
    title: Optional[str] = None,
    tags: Optional[list[str]] = None,
    session_id: Optional[int] = None,
    faiss_id: Optional[int] = None,
    checksum: Optional[str] = None,
) -> int:
    conn = _get_conn()
    cur = conn.execute(
        """INSERT INTO events
           (timestamp, source, content, file_path, url, title, tags,
            session_id, faiss_id, checksum)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (
            timestamp, source, content, file_path, url, title,
            json.dumps(tags or []),
            session_id, faiss_id, checksum,
        ),
    )
    conn.commit()
    return cur.lastrowid


def update_event_faiss_id(event_id: int, faiss_id: int) -> None:
    conn = _get_conn()
    conn.execute("UPDATE events SET faiss_id=? WHERE id=?", (faiss_id, event_id))
    conn.commit()


def update_event_tags(event_id: int, tags: list[str]) -> None:
    conn = _get_conn()
    conn.execute(
        "UPDATE events SET tags=? WHERE id=?",
        (json.dumps(tags), event_id),
    )
    conn.commit()


def update_event_session(event_id: int, session_id: int) -> None:
    conn = _get_conn()
    conn.execute(
        "UPDATE events SET session_id=? WHERE id=?",
        (session_id, event_id),
    )
    conn.commit()


def get_event_by_id(event_id: int) -> Optional[dict]:
    conn = _get_conn()
    row = conn.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
    return dict(row) if row else None


def get_event_by_faiss_id(faiss_id: int) -> Optional[dict]:
    conn = _get_conn()
    row = conn.execute(
        "SELECT * FROM events WHERE faiss_id=?", (faiss_id,)
    ).fetchone()
    return dict(row) if row else None


def event_exists(checksum: str) -> bool:
    conn = _get_conn()
    row = conn.execute(
        "SELECT 1 FROM events WHERE checksum=?", (checksum,)
    ).fetchone()
    return row is not None


def query_events(
    *,
    source: Optional[str] = None,
    since: Optional[float] = None,
    until: Optional[float] = None,
    session_id: Optional[int] = None,
    tag: Optional[str] = None,
    limit: int = 200,
    offset: int = 0,
) -> list[dict]:
    clauses, params = [], []
    if source:
        clauses.append("source = ?"); params.append(source)
    if since is not None:
        clauses.append("timestamp >= ?"); params.append(since)
    if until is not None:
        clauses.append("timestamp <= ?"); params.append(until)
    if session_id is not None:
        clauses.append("session_id = ?"); params.append(session_id)
    if tag:
        clauses.append("tags LIKE ?"); params.append(f'%"{tag}"%')

    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    params += [limit, offset]
    rows = _get_conn().execute(
        f"SELECT * FROM events {where} ORDER BY timestamp DESC LIMIT ? OFFSET ?",
        params,
    ).fetchall()
    return [dict(r) for r in rows]


def get_events_in_range(since: float, until: float) -> list[dict]:
    rows = _get_conn().execute(
        "SELECT * FROM events WHERE timestamp BETWEEN ? AND ? ORDER BY timestamp",
        (since, until),
    ).fetchall()
    return [dict(r) for r in rows]


def get_all_events_ordered() -> list[dict]:
    rows = _get_conn().execute(
        "SELECT * FROM events ORDER BY timestamp"
    ).fetchall()
    return [dict(r) for r in rows]


def count_events(source: Optional[str] = None) -> int:
    if source:
        row = _get_conn().execute(
            "SELECT COUNT(*) FROM events WHERE source=?", (source,)
        ).fetchone()
    else:
        row = _get_conn().execute("SELECT COUNT(*) FROM events").fetchone()
    return row[0]


# ── Session CRUD ──────────────────────────────────────────────────────────────

def insert_session(
    *,
    start_time: float,
    end_time: Optional[float] = None,
    label: Optional[str] = None,
    tags: Optional[list[str]] = None,
    event_count: int = 0,
) -> int:
    conn = _get_conn()
    cur = conn.execute(
        """INSERT INTO sessions (start_time, end_time, label, tags, event_count)
           VALUES (?,?,?,?,?)""",
        (start_time, end_time, label, json.dumps(tags or []), event_count),
    )
    conn.commit()
    return cur.lastrowid


def update_session(session_id: int, **kwargs) -> None:
    allowed = {"end_time", "label", "tags", "event_count"}
    sets, params = [], []
    for k, v in kwargs.items():
        if k not in allowed:
            continue
        sets.append(f"{k}=?")
        params.append(json.dumps(v) if k == "tags" else v)
    if not sets:
        return
    params.append(session_id)
    _get_conn().execute(
        f"UPDATE sessions SET {','.join(sets)} WHERE id=?", params
    )
    _get_conn().commit()


def get_sessions(
    since: Optional[float] = None,
    until: Optional[float] = None,
    limit: int = 50,
) -> list[dict]:
    clauses, params = [], []
    if since:
        clauses.append("start_time >= ?"); params.append(since)
    if until:
        clauses.append("end_time <= ?"); params.append(until)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    params.append(limit)
    rows = _get_conn().execute(
        f"SELECT * FROM sessions {where} ORDER BY start_time DESC LIMIT ?", params
    ).fetchall()
    return [dict(r) for r in rows]


def get_session_events(session_id: int) -> list[dict]:
    rows = _get_conn().execute(
        "SELECT * FROM events WHERE session_id=? ORDER BY timestamp",
        (session_id,),
    ).fetchall()
    return [dict(r) for r in rows]


# ── No-track zones ─────────────────────────────────────────────────────────────

def add_no_track_zone(pattern: str, kind: str = "path") -> None:
    try:
        _get_conn().execute(
            "INSERT OR IGNORE INTO no_track_zones (pattern, kind) VALUES (?,?)",
            (pattern, kind),
        )
        _get_conn().commit()
    except sqlite3.Error as e:
        log.error("add_no_track_zone: %s", e)


def get_no_track_zones() -> list[dict]:
    rows = _get_conn().execute("SELECT * FROM no_track_zones").fetchall()
    return [dict(r) for r in rows]


# ── Aggregate helpers ─────────────────────────────────────────────────────────

def source_counts(since: Optional[float] = None) -> dict[str, int]:
    clause = "WHERE timestamp >= ?" if since else ""
    params = [since] if since else []
    rows = _get_conn().execute(
        f"SELECT source, COUNT(*) as n FROM events {clause} GROUP BY source", params
    ).fetchall()
    return {r["source"]: r["n"] for r in rows}


def tag_counts(since: Optional[float] = None) -> dict[str, int]:
    """Return occurrence count per tag across all events."""
    events = query_events(since=since, limit=100_000)
    counts: dict[str, int] = {}
    for e in events:
        for t in json.loads(e.get("tags") or "[]"):
            counts[t] = counts.get(t, 0) + 1
    return counts


def close() -> None:
    if hasattr(_local, "conn") and _local.conn:
        _local.conn.close()
        _local.conn = None
