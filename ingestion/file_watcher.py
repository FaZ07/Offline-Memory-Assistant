"""
File-system watcher using watchdog.
Tracks file create/modify events in configured WATCH_DIRS.
Reads and indexes supported text-based file types.
"""
import logging
import time
from pathlib import Path
from typing import Optional

from config import WATCH_DIRS, INDEXABLE_EXTENSIONS, FILE_WATCHER_DEBOUNCE
from ingestion.base import BaseIngester

log = logging.getLogger(__name__)


class FileWatcher(BaseIngester):
    name = "file"

    def __init__(self) -> None:
        super().__init__()
        self._pending: dict[str, float] = {}   # path - last-modified time

    def _run(self) -> None:
        try:
            from watchdog.observers import Observer
            from watchdog.events import FileSystemEventHandler
        except ImportError:
            log.warning(
                "watchdog not installed - falling back to polling. "
                "Run: pip install watchdog"
            )
            self._run_polling()
            return

        handler = _WatchdogHandler(self)
        observer = Observer()
        for d in WATCH_DIRS:
            p = Path(d)
            if p.exists():
                observer.schedule(handler, str(p), recursive=True)
                log.info("Watching directory: %s", p)
        observer.start()
        try:
            while not self._stop_event.is_set():
                time.sleep(1)
        finally:
            observer.stop()
            observer.join()

    def _run_polling(self) -> None:
        """Fallback: scan dirs every 30 s for changed files."""
        seen: dict[str, float] = {}
        while not self._stop_event.is_set():
            for d in WATCH_DIRS:
                p = Path(d)
                if not p.exists():
                    continue
                for f in p.rglob("*"):
                    if not f.is_file():
                        continue
                    mtime = f.stat().st_mtime
                    if seen.get(str(f)) != mtime:
                        seen[str(f)] = mtime
                        self._handle_file(str(f), mtime)
            self._stop_event.wait(30)

    def _handle_file(self, path: str, mtime: Optional[float] = None) -> None:
        p = Path(path)
        if p.suffix.lower() not in INDEXABLE_EXTENSIONS:
            return
        if not p.exists() or not p.is_file():
            return
        # Debounce: skip if file was recently processed
        last = self._pending.get(path, 0)
        ts = mtime or p.stat().st_mtime
        if ts - last < FILE_WATCHER_DEBOUNCE:
            return
        self._pending[path] = ts

        content = _read_file(p)
        if content:
            self._ingest(
                timestamp=ts,
                source="file",
                raw_content=content,
                file_path=path,
                title=p.stem,
            )


class _WatchdogHandler:
    def __init__(self, watcher: FileWatcher) -> None:
        self._watcher = watcher

    def dispatch(self, event) -> None:
        if event.is_directory:
            return
        if hasattr(event, "src_path"):
            self._watcher._handle_file(event.src_path)

    # watchdog calls these
    def on_created(self, event): self.dispatch(event)
    def on_modified(self, event): self.dispatch(event)
    def on_moved(self, event):
        if hasattr(event, "dest_path"):
            self._watcher._handle_file(event.dest_path)


def _read_file(path: Path) -> Optional[str]:
    suffix = path.suffix.lower()
    try:
        if suffix == ".pdf":
            return _read_pdf(path)
        if suffix == ".docx":
            return _read_docx(path)
        if suffix in {".pptx"}:
            return _read_pptx(path)
        # Plain text
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        log.debug("Could not read %s: %s", path, e)
        return None


def _read_pdf(path: Path) -> Optional[str]:
    try:
        import pdfplumber
        with pdfplumber.open(str(path)) as pdf:
            return "\n".join(
                page.extract_text() or "" for page in pdf.pages
            )
    except ImportError:
        try:
            import PyPDF2
            with open(path, "rb") as f:
                reader = PyPDF2.PdfReader(f)
                return "\n".join(
                    page.extract_text() or "" for page in reader.pages
                )
        except ImportError:
            log.debug("No PDF library available (install pdfplumber or PyPDF2)")
            return None


def _read_docx(path: Path) -> Optional[str]:
    try:
        import docx
        doc = docx.Document(str(path))
        return "\n".join(p.text for p in doc.paragraphs)
    except ImportError:
        log.debug("python-docx not installed")
        return None


def _read_pptx(path: Path) -> Optional[str]:
    try:
        from pptx import Presentation
        prs = Presentation(str(path))
        texts = []
        for slide in prs.slides:
            for shape in slide.shapes:
                if hasattr(shape, "text"):
                    texts.append(shape.text)
        return "\n".join(texts)
    except ImportError:
        log.debug("python-pptx not installed")
        return None
