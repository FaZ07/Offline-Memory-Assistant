"""
Offline Digital Memory Assistant - main entry point.

Usage:
  python main.py              # Start full system (ingesters + CLI)
  python main.py --cli        # CLI only (no background ingesters)
  python main.py --ingest     # Run ingesters only (headless)
  python main.py --demo       # Run the demo script
"""
import argparse
import logging
import signal
import sys
import time
import threading

from config import LOG_LEVEL
from storage.database import init_db
from storage.vector_store import get_store
from features.session_detector import detect_and_store_sessions
from features.auto_tagger import tag_all_untagged

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("memory")

_ingesters = []


def start_ingesters() -> None:
    """Start all background ingestion services."""
    from ingestion import (
        FileWatcher,
        ClipboardTracker,
        BrowserHistoryIngester,
        ScreenshotMonitor,
    )
    services = [
        FileWatcher(),
        ClipboardTracker(),
        BrowserHistoryIngester(),
        ScreenshotMonitor(),
    ]
    for s in services:
        s.start()
        _ingesters.append(s)
    log.info("All ingesters started (%d services)", len(services))


def stop_ingesters() -> None:
    for s in _ingesters:
        try:
            s.stop()
        except Exception as e:
            log.error("Error stopping %s: %s", s.name, e)
    log.info("All ingesters stopped")


def _maintenance_loop() -> None:
    """Background thread: periodic session detection + tagging."""
    while True:
        time.sleep(300)   # every 5 minutes
        try:
            n_sessions = detect_and_store_sessions()
            n_tags = tag_all_untagged(limit=500)
            if n_sessions or n_tags:
                log.info(
                    "Maintenance: %d new sessions, %d events tagged",
                    n_sessions, n_tags,
                )
            # Persist FAISS index
            get_store().save()
        except Exception as e:
            log.error("Maintenance error: %s", e)


def _signal_handler(signum, frame) -> None:
    log.info("Shutdown signal received")
    stop_ingesters()
    get_store().save()
    sys.exit(0)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Offline Digital Memory Assistant"
    )
    parser.add_argument("--cli",    action="store_true", help="CLI only")
    parser.add_argument("--ingest", action="store_true", help="Ingesters only")
    parser.add_argument("--demo",   action="store_true", help="Run demo")
    args = parser.parse_args()

    # Initialise storage
    init_db()

    # Wire shutdown
    signal.signal(signal.SIGINT,  _signal_handler)
    signal.signal(signal.SIGTERM, _signal_handler)

    if args.demo:
        import demo
        demo.run()
        return

    if args.cli:
        from ui.cli import run_cli
        run_cli()
        return

    if args.ingest:
        start_ingesters()
        log.info("Running in headless ingestion mode. Press Ctrl+C to stop.")
        while True:
            time.sleep(60)
        return

    # Default: full system
    start_ingesters()

    # Initial maintenance pass
    n = detect_and_store_sessions()
    tag_all_untagged(limit=2000)
    log.info("Initial maintenance complete (%d sessions detected)", n)

    # Background maintenance thread
    maint = threading.Thread(target=_maintenance_loop, daemon=True, name="maintenance")
    maint.start()

    # Start CLI (blocking)
    from ui.cli import run_cli
    run_cli()

    # Cleanup on CLI exit
    stop_ingesters()
    get_store().save()


if __name__ == "__main__":
    main()
