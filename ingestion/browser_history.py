"""
Browser history ingester.
Reads Chrome/Edge local SQLite databases (after copying to avoid lock conflicts).
Runs once at startup and then periodically re-imports recent history.
"""
import logging
import shutil
import sqlite3
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from config import (
    CHROME_HISTORY_PATH,
    EDGE_HISTORY_PATH,
    BROWSER_HISTORY_LOOKBACK_DAYS,
)
from ingestion.base import BaseIngester

log = logging.getLogger(__name__)

# Chrome/Edge time: microseconds since 1601-01-01
_CHROME_EPOCH_OFFSET = 11644473600 * 1_000_000


def chrome_time_to_unix(t: int) -> float:
    return (t - _CHROME_EPOCH_OFFSET) / 1_000_000


class BrowserHistoryIngester(BaseIngester):
    name = "browser"
    _INTERVAL = 300   # re-import every 5 minutes

    def _run(self) -> None:
        while not self._stop_event.is_set():
            for label, path in [("chrome", CHROME_HISTORY_PATH), ("edge", EDGE_HISTORY_PATH)]:
                if path.exists():
                    self._import_browser(label, path)
            self._stop_event.wait(self._INTERVAL)

    def _import_browser(self, browser: str, db_path: Path) -> None:
        cutoff = time.time() - BROWSER_HISTORY_LOOKBACK_DAYS * 86400
        cutoff_chrome = int((cutoff + 11644473600) * 1_000_000)

        try:
            with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
                tmp_path = tmp.name
            shutil.copy2(str(db_path), tmp_path)

            conn = sqlite3.connect(tmp_path)
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """SELECT url, title, last_visit_time, visit_count
                   FROM urls
                   WHERE last_visit_time > ?
                   ORDER BY last_visit_time DESC""",
                (cutoff_chrome,),
            ).fetchall()
            conn.close()
            Path(tmp_path).unlink(missing_ok=True)

            imported = 0
            for row in rows:
                ts = chrome_time_to_unix(row["last_visit_time"])
                url = row["url"] or ""
                title = row["title"] or url[:80]
                content = f"{title}\n{url}"
                self._ingest(
                    timestamp=ts,
                    source="browser",
                    raw_content=content,
                    url=url,
                    title=title,
                )
                imported += 1

            if imported:
                log.info("Imported %d %s history entries", imported, browser)

        except Exception as e:
            log.debug("Browser history import failed for %s: %s", browser, e)
