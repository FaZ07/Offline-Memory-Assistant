"""
Demo script - showcases ingestion, semantic search, and timeline replay
without requiring live ingestion services.
"""
import sys
import io
import time
import random
import logging
from datetime import datetime, timedelta

# Force UTF-8 output on Windows to avoid cp1252 encoding errors
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

log = logging.getLogger("demo")

DEMO_EVENTS = [
    # (source, content, title, offset_hours_ago)
    ("file",       "def train_model(X, y):\n    from sklearn.linear_model import LogisticRegression\n    clf = LogisticRegression(max_iter=1000)\n    clf.fit(X, y)\n    return clf", "train_model.py", 48),
    ("browser",    "Machine Learning model evaluation metrics precision recall F1 score ROC AUC curve sklearn", "ML Evaluation Metrics - Towards Data Science", 47),
    ("clipboard",  "from sklearn.metrics import classification_report\nprint(classification_report(y_test, y_pred))", "Clipboard", 47),
    ("file",       "Project Status Update\n\nCompleted:\n- Data preprocessing pipeline\n- Model training script\n- Initial evaluation with 87% accuracy\n\nNext Steps:\n- Hyperparameter tuning\n- Cross-validation\n- Deployment planning", "project_status.md", 46),
    ("browser",    "GitHub pull request machine learning project feature branch merge review comments", "GitHub - ml-project PR #42 - FaZ07", 45),
    ("file",       "BUDGET REPORT Q1 2024\n\nIncome: $4500\nExpenses: $2100\n  - Rent: $1200\n  - Utilities: $300\n  - Subscriptions: $120\n  - Misc: $480\nNet Savings: $2400", "budget_q1.xlsx", 24),
    ("browser",    "Python pandas dataframe groupby aggregate sum mean financial analysis tutorial", "Pandas Financial Analysis - Real Python", 23),
    ("clipboard",  "df.groupby('category')['amount'].agg(['sum', 'mean', 'count'])", "Clipboard", 23),
    ("screenshot", "Error message: ModuleNotFoundError: No module named 'lightgbm'\nTraceback most recent call last\nFile train.py line 12 in import lightgbm as lgb", "error_screenshot", 22),
    ("browser",    "lightgbm installation pip conda windows error fix ModuleNotFoundError", "Stack Overflow - LightGBM install error", 21),
    ("file",       "Meeting Notes - Sprint Review\n\nAttendees: Team Alpha\nDate: Today\n\nDemo: ML pipeline working end-to-end\nFeedback: Need faster inference\nAction items:\n1. Optimize preprocessing\n2. Consider model quantization\n3. Set up monitoring dashboard", "sprint_review_notes.txt", 6),
    ("browser",    "model quantization ONNX runtime optimization inference speed production deployment", "Model Optimization Guide - HuggingFace Docs", 5),
    ("clipboard",  "pip install onnxruntime scikit-learn skl2onnx", "Clipboard", 5),
    ("file",       "lecture_notes_algorithms.md\n\n# Graph Algorithms\n## BFS and DFS\nBreadth-first search explores level by level using a queue.\nDepth-first search uses a stack or recursion.\n\n## Dijkstra's Algorithm\nFinds shortest path in weighted graph. Time: O((V+E) log V)", "lecture_notes_algorithms.md", 3),
    ("browser",    "university assignment graph theory algorithms Dijkstra BFS DFS implementation Python", "GeeksForGeeks - Graph Algorithms", 2),
]


def run() -> None:
    print("\n" + "="*60)
    print("  Offline Digital Memory Assistant - DEMO")
    print("="*60 + "\n")

    _step("1. Initialising storage")
    from storage.database import init_db
    init_db()
    print("   [OK] SQLite database ready")

    _step("2. Injecting demo events")
    _inject_demo_events()

    _step("3. Running session detection")
    from features.session_detector import detect_and_store_sessions
    n = detect_and_store_sessions()
    print(f"   [OK] {n} sessions detected")

    _step("4. Auto-tagging events")
    from features.auto_tagger import tag_all_untagged
    n = tag_all_untagged()
    print(f"   [OK] {n} events tagged")

    _step("5. Semantic search - 'machine learning model training'")
    _demo_search("machine learning model training")

    _step("6. Semantic search - 'budget finances expenses'")
    _demo_search("budget finances expenses")

    _step("7. Time-filtered search - 'python code' (last 24h)")
    _demo_search_recent("python code", hours=24)

    _step("8. Timeline replay - last 2 days")
    _demo_timeline(2)

    _step("9. Session list")
    _demo_sessions()

    _step("10. Daily insights")
    _demo_insights()

    _step("11. Interrupted task detection")
    _demo_forgot()

    _step("12. Predictive suggestions")
    _demo_suggestions()

    print("\n" + "="*60)
    print("  Demo complete! Run 'python main.py' to start the full system.")
    print("="*60 + "\n")


def _inject_demo_events() -> None:
    from storage.database import insert_event, update_event_faiss_id, event_exists
    from storage.vector_store import get_store
    from processing.embeddings import embed
    from processing.text_cleaner import clean
    import hashlib

    store = get_store()
    now = time.time()
    injected = 0

    for source, content, title, hours_ago in DEMO_EVENTS:
        ts = now - hours_ago * 3600 + random.uniform(-600, 600)
        cleaned = clean(content)
        checksum = hashlib.sha256(cleaned.encode()).hexdigest()[:16]
        if event_exists(checksum):
            continue
        event_id = insert_event(
            timestamp=ts,
            source=source,
            content=cleaned,
            title=title,
            checksum=checksum,
        )
        vec = embed(cleaned)
        faiss_id = store.add(vec, event_id)
        update_event_faiss_id(event_id, faiss_id)
        injected += 1

    store.save()
    print(f"   [OK] Injected {injected} demo events")


def _demo_search(query: str) -> None:
    from retrieval.search_engine import search_text
    t0 = time.time()
    results = search_text(query, top_k=5)
    elapsed = (time.time() - t0) * 1000
    print(f"   Query: {query!r}  ({elapsed:.0f}ms)")
    if not results:
        print("   No results.\n")
        return
    for r in results:
        preview = r.content[:80].replace("\n", " ")
        print(f"   [{r.source.upper():12}] score={r.score:.3f}  {r.title}")
        print(f"               {preview}\n")


def _demo_search_recent(query: str, hours: float) -> None:
    from retrieval.search_engine import search_text
    results = search_text(query, top_k=5, since_hours=hours)
    print(f"   Query: {query!r}  (last {hours:.0f}h)")
    for r in results:
        print(f"   [{r.source.upper():12}] {r.title}  @{r.datetime_str}")
    if not results:
        print("   No results in this time range.")
    print()


def _demo_timeline(days: int) -> None:
    from features.timeline import replay_last_n_days
    timeline = replay_last_n_days(days)
    print(f"   Activity - last {days} days:")
    for day in timeline:
        print(f"   {day.date}: {day.event_count} events  "
              f"({', '.join(f'{s}:{c}' for s, c in day.source_summary.items())})")
        for entry in day.entries[:3]:
            print(f"     {entry.time_str}  [{entry.source[:4].upper()}]  {entry.title}")
    print()


def _demo_sessions() -> None:
    from storage.database import get_sessions
    sessions = get_sessions(limit=5)
    print(f"   {len(sessions)} recent sessions:")
    for s in sessions:
        start = datetime.fromtimestamp(s["start_time"]).strftime("%Y-%m-%d %H:%M")
        label = s.get("label") or "Session"
        print(f"   #{s['id']}  {start}  {label}  ({s.get('event_count', '?')} events)")
    print()


def _demo_insights() -> None:
    from features.insights import daily_report, format_report
    report = daily_report()
    print(format_report(report))


def _demo_forgot() -> None:
    from features.forgot_detector import detect_interrupted_tasks, format_interrupted_tasks
    tasks = detect_interrupted_tasks(lookback_hours=72)
    print(format_interrupted_tasks(tasks))
    print()


def _demo_suggestions() -> None:
    from features.predictive import suggest_next
    suggestions = suggest_next(top_k=3)
    print("   Predicted next activities:")
    for s in suggestions:
        print(f"   * {s['title']}  ({s['confidence']*100:.0f}% confidence)")
    if not suggestions:
        print("   Not enough data yet for predictions.")
    print()


def _step(title: str) -> None:
    print(f"\n{'-'*60}")
    print(f"  {title}")
    print(f"{'-'*60}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    from storage.database import init_db
    init_db()
    run()
