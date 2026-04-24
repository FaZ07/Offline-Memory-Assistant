# Offline Digital Memory Assistant

A **privacy-first, fully local AI system** that captures, indexes, and retrieves your entire digital activity — files, clipboard, browsing, screenshots — using natural language search. No external APIs. No cloud. Everything stays on your machine.

---

## Features

| Feature | Description |
|---|---|
| **Semantic Search** | Natural language queries across all captured events |
| **Time-Aware Recall** | "What did I do yesterday evening?" — filter by timestamp ranges |
| **Memory Replay** | Chronological timeline of your digital activity |
| **Session Detection** | Auto-groups events into work sessions by topic + time proximity |
| **Screenshot Intelligence** | OCR via Tesseract — screenshots become searchable text |
| **Auto Tagging** | Events tagged automatically: project, finance, college, health… |
| **Cross-App Context** | Links browser → file → code → clipboard across a session |
| **Predictive Suggestions** | Predicts next likely activity from time-of-day patterns |
| **Forgot Something?** | Detects interrupted workflows and unfinished tasks |
| **Daily/Weekly Insights** | Reports: time spent, topics worked on, most active hours |
| **Duplicate Detector** | Finds repeated searches and redundant work |
| **Privacy Controls** | No-track zones: exclude folders, extensions, or apps |

---

## Architecture

```
memory-assistant/
├── ingestion/          # Background capture services
│   ├── file_watcher.py       # watchdog-based file monitor
│   ├── clipboard_tracker.py  # pyperclip clipboard polling
│   ├── browser_history.py    # Chrome/Edge SQLite import
│   └── screenshot_monitor.py # OCR on new images
├── processing/         # Text pipeline
│   ├── text_cleaner.py       # normalisation & noise removal
│   ├── chunker.py            # overlapping content chunking
│   ├── embeddings.py         # sentence-transformers wrapper
│   └── keyword_extractor.py  # TF-IDF keyword extraction
├── storage/            # Persistence
│   ├── database.py           # SQLite (events, sessions, no-track)
│   └── vector_store.py       # FAISS index with ID mapping
├── retrieval/          # Search engine
│   └── search_engine.py      # FAISS + metadata filter + blended ranking
├── features/           # Higher-level capabilities
│   ├── session_detector.py   # temporal session grouping
│   ├── auto_tagger.py        # keyword-rule based tagging
│   ├── timeline.py           # memory replay
│   ├── insights.py           # daily/weekly reports
│   ├── context_stitcher.py   # cross-app event linking
│   ├── predictive.py         # next-activity prediction
│   ├── forgot_detector.py    # interrupted workflow detection
│   └── duplicate_detector.py # repeated work detection
├── ui/
│   └── cli.py               # Interactive CLI
├── config.py           # All config in one place
├── main.py             # Entry point
└── demo.py             # Self-contained demo
```

---

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

For OCR support, install Tesseract:
- **Windows**: Download installer from https://github.com/UB-Mannheim/tesseract/wiki
- **Linux**: `sudo apt install tesseract-ocr`
- **macOS**: `brew install tesseract`

### 2. Run the demo

```bash
python demo.py
```

The demo injects synthetic events and walks through all features.

### 3. Start the full system

```bash
python main.py
```

This starts all background ingesters and opens the interactive CLI.

**CLI only** (no background services):
```bash
python main.py --cli
```

**Headless ingestion** (no CLI):
```bash
python main.py --ingest
```

---

## CLI Commands

```
<query>                  Semantic search across all memory
/search <query>          Explicit search
/source <src> <query>    Filter by source (file|browser|clipboard|screenshot)
/since <hours> <query>   Search within last N hours
/today                   Today's activity timeline
/yesterday               Yesterday's activity timeline
/timeline [days]         Activity timeline (default: 3 days)
/sessions                List recent work sessions
/session <id>            Events in a specific session
/insights [daily|weekly] Productivity report
/context <event_id>      Why did I open this? — context chain
/suggestions             Predict next likely activity
/forgot                  Show interrupted/unfinished tasks
/duplicates              Detect repeated work
/detect-sessions         Re-run session detection
/tag                     Re-apply auto-tags to all events
/stats                   System statistics
/quit                    Exit
```

---

## Configuration

All settings are in [`config.py`](config.py):

| Setting | Default | Description |
|---|---|---|
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Sentence-transformers model |
| `WATCH_DIRS` | Documents, Desktop, Downloads | Directories to monitor |
| `NO_TRACK_ZONES` | SSH, credentials | Excluded paths |
| `SESSION_GAP_MINUTES` | 30 | Inactivity gap → new session |
| `SIMILARITY_THRESHOLD` | 0.35 | Minimum search score |
| `BROWSER_HISTORY_LOOKBACK_DAYS` | 30 | Days of browser history to import |

### Privacy — No-Track Zones

Add paths or extensions to exclude from tracking:

```python
# config.py
NO_TRACK_ZONES = [
    "/path/to/private/folder",
    str(Path.home() / "Finance"),
]
NO_TRACK_EXTENSIONS = {".key", ".pem", ".env"}
```

---

## Technology Stack

| Component | Technology |
|---|---|
| Embeddings | `sentence-transformers` (all-MiniLM-L6-v2, ~80MB, offline) |
| Vector search | `FAISS` (IndexFlatIP, cosine similarity) |
| Metadata store | `SQLite` (WAL mode, thread-safe) |
| File monitoring | `watchdog` |
| OCR | `Tesseract` + `pytesseract` |
| Language | Python 3.10+ |

---

## Performance

- Search latency: **< 100ms** for 10K+ events (FAISS inner product)
- Ingestion: **non-blocking** background threads
- Memory: **~150MB** at rest (model loaded, 10K events indexed)
- Storage: ~1KB per event in SQLite, ~1.5KB per vector in FAISS

---

## Optional: Local LLM

To enable "Summarize my day" via llama.cpp:

1. Install: `pip install llama-cpp-python`
2. Download a GGUF model (e.g. Mistral 7B Q4)
3. Update `config.py`:
   ```python
   LLM_ENABLED = True
   LLM_MODEL_PATH = "/path/to/mistral-7b.Q4_K_M.gguf"
   ```

---

## License

MIT
