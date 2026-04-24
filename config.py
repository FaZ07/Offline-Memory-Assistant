"""
Global configuration for the Offline Digital Memory Assistant.
All paths, model settings, and feature flags live here.
"""
import os
from pathlib import Path

# -- Base paths --------------------------------------------------------------
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "db" / "memory.db"
FAISS_DIR = DATA_DIR / "faiss"
FAISS_INDEX_PATH = FAISS_DIR / "index.bin"
FAISS_ID_MAP_PATH = FAISS_DIR / "id_map.json"
SCREENSHOTS_DIR = DATA_DIR / "screenshots"
EXPORTS_DIR = DATA_DIR / "exports"

# Ensure directories exist
for d in [DATA_DIR, DATA_DIR / "db", FAISS_DIR, SCREENSHOTS_DIR, EXPORTS_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# -- Embedding model ---------------------------------------------------------
EMBEDDING_MODEL = "all-MiniLM-L6-v2"   # fast, 384-dim, ~80 MB
EMBEDDING_DIM = 384
EMBEDDING_BATCH_SIZE = 64

# -- Chunking -----------------------------------------------------------------
CHUNK_SIZE = 512        # characters
CHUNK_OVERLAP = 64

# -- Ingestion ----------------------------------------------------------------
CLIPBOARD_POLL_INTERVAL = 2      # seconds
SCREENSHOT_POLL_INTERVAL = 5
FILE_WATCHER_DEBOUNCE = 1.0

# Paths/apps excluded from tracking
NO_TRACK_ZONES: list[str] = [
    str(Path.home() / ".ssh"),
    str(Path.home() / ".gnupg"),
    str(Path.home() / "AppData" / "Roaming" / "Microsoft" / "Credentials"),
]
NO_TRACK_EXTENSIONS = {".key", ".pem", ".pfx", ".p12", ".wallet"}

# File extensions to index
INDEXABLE_EXTENSIONS = {
    ".txt", ".md", ".py", ".js", ".ts", ".html", ".css", ".json",
    ".xml", ".csv", ".log", ".rst", ".yaml", ".yml", ".toml",
    ".pdf", ".docx", ".pptx",
}

# Watch these root directories for file activity
WATCH_DIRS: list[str] = [
    str(Path.home() / "Documents"),
    str(Path.home() / "Desktop"),
    str(Path.home() / "Downloads"),
]

# -- Browser ------------------------------------------------------------------
CHROME_HISTORY_PATH = (
    Path.home()
    / "AppData" / "Local" / "Google" / "Chrome" / "User Data" / "Default" / "History"
)
EDGE_HISTORY_PATH = (
    Path.home()
    / "AppData" / "Local" / "Microsoft" / "Edge" / "User Data" / "Default" / "History"
)
BROWSER_HISTORY_LOOKBACK_DAYS = 30

# -- Session detection --------------------------------------------------------
SESSION_GAP_MINUTES = 30          # inactivity gap - new session
SESSION_MIN_EVENTS = 3

# -- Retrieval ----------------------------------------------------------------
DEFAULT_TOP_K = 10
SIMILARITY_THRESHOLD = 0.35
RECENCY_WEIGHT = 0.2              # blended ranking: similarity + recency

# -- Auto-tagging rules (keyword - tag) ---------------------------------------
KEYWORD_TAG_RULES: dict[str, list[str]] = {
    "finance":   ["invoice", "budget", "payment", "bank", "expense", "salary", "tax"],
    "college":   ["assignment", "lecture", "exam", "university", "course", "grade", "thesis"],
    "project":   ["github", "pull request", "commit", "sprint", "jira", "deploy", "feature"],
    "health":    ["doctor", "appointment", "medicine", "hospital", "fitness", "workout"],
    "meeting":   ["zoom", "teams", "meet", "agenda", "minutes", "conference", "standup"],
    "research":  ["paper", "study", "reference", "doi", "abstract", "citation"],
    "shopping":  ["amazon", "cart", "order", "purchase", "price", "checkout"],
}

# -- Insights -----------------------------------------------------------------
INSIGHTS_TOP_TAGS = 5
INSIGHTS_TOP_SOURCES = 5

# -- Optional LLM (llama.cpp) -------------------------------------------------
LLM_ENABLED = False
LLM_MODEL_PATH = ""      # e.g. "/models/mistral-7b-instruct.Q4_K_M.gguf"
LLM_MAX_TOKENS = 512

# -- Logging ------------------------------------------------------------------
LOG_LEVEL = os.getenv("MEMORY_LOG_LEVEL", "INFO")
