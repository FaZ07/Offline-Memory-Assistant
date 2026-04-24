"""
Clipboard tracker - polls the system clipboard and indexes new text.
Uses pyperclip for cross-platform access.
"""
import logging
import time

from config import CLIPBOARD_POLL_INTERVAL
from ingestion.base import BaseIngester

log = logging.getLogger(__name__)


class ClipboardTracker(BaseIngester):
    name = "clipboard"

    def __init__(self) -> None:
        super().__init__()
        self._last_text = ""

    def _run(self) -> None:
        try:
            import pyperclip
        except ImportError:
            log.warning("pyperclip not installed - clipboard tracking disabled. Run: pip install pyperclip")
            return

        log.info("Clipboard tracking active (poll every %ds)", CLIPBOARD_POLL_INTERVAL)
        while not self._stop_event.is_set():
            try:
                text = pyperclip.paste()
                if text and text != self._last_text:
                    self._last_text = text
                    self._ingest(
                        timestamp=time.time(),
                        source="clipboard",
                        raw_content=text,
                        title="Clipboard",
                    )
            except Exception as e:
                log.debug("Clipboard read error: %s", e)
            self._stop_event.wait(CLIPBOARD_POLL_INTERVAL)
