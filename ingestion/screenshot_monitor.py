"""
Screenshot monitor with OCR.
Watches the screenshots folder for new PNG/JPG files and extracts text
via Tesseract (pytesseract). Falls back gracefully if Tesseract is absent.
"""
import logging
import time
from pathlib import Path
from typing import Optional

from config import SCREENSHOTS_DIR, SCREENSHOT_POLL_INTERVAL
from ingestion.base import BaseIngester

log = logging.getLogger(__name__)

_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".gif", ".webp"}


class ScreenshotMonitor(BaseIngester):
    name = "screenshot"

    def __init__(self, watch_dir: Path = SCREENSHOTS_DIR) -> None:
        super().__init__()
        self._watch_dir = watch_dir
        self._seen: set[str] = set()

    def _run(self) -> None:
        # Pre-populate seen set so we don't re-process old screenshots
        if self._watch_dir.exists():
            for f in self._watch_dir.iterdir():
                if f.suffix.lower() in _IMAGE_EXTS:
                    self._seen.add(str(f))

        log.info("Screenshot monitor watching: %s", self._watch_dir)
        while not self._stop_event.is_set():
            if self._watch_dir.exists():
                for img_path in self._watch_dir.iterdir():
                    if img_path.suffix.lower() not in _IMAGE_EXTS:
                        continue
                    key = str(img_path)
                    if key in self._seen:
                        continue
                    self._seen.add(key)
                    text = _ocr(img_path)
                    if text:
                        ts = img_path.stat().st_mtime
                        self._ingest(
                            timestamp=ts,
                            source="screenshot",
                            raw_content=text,
                            file_path=key,
                            title=img_path.stem,
                        )
            self._stop_event.wait(SCREENSHOT_POLL_INTERVAL)

    def ingest_image(self, image_path: Path) -> Optional[str]:
        """Public API: OCR a specific image and ingest it. Returns extracted text."""
        text = _ocr(image_path)
        if text:
            ts = image_path.stat().st_mtime
            self._ingest(
                timestamp=ts,
                source="screenshot",
                raw_content=text,
                file_path=str(image_path),
                title=image_path.stem,
            )
        return text


def _ocr(path: Path) -> Optional[str]:
    try:
        import pytesseract
        from PIL import Image
        img = Image.open(str(path))
        text = pytesseract.image_to_string(img, lang="eng")
        return text.strip() or None
    except ImportError:
        log.debug("pytesseract/Pillow not installed - OCR skipped for %s", path)
        return None
    except Exception as e:
        log.debug("OCR failed for %s: %s", path, e)
        return None
