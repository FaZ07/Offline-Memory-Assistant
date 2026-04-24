"""
Lightweight keyword extraction using TF-IDF-style scoring.
No external model required - just Python stdlib + optional NLTK stopwords.
"""
import re
import math
import logging
from collections import Counter
from typing import Optional

log = logging.getLogger(__name__)

# Minimal English stopword list (no NLTK dependency required)
_STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "up", "about", "into", "through", "during",
    "is", "are", "was", "were", "be", "been", "being", "have", "has", "had",
    "do", "does", "did", "will", "would", "could", "should", "may", "might",
    "shall", "can", "need", "dare", "ought", "used", "this", "that", "these",
    "those", "i", "you", "he", "she", "it", "we", "they", "me", "him", "her",
    "us", "them", "my", "your", "his", "its", "our", "their", "what", "which",
    "who", "whom", "when", "where", "why", "how", "all", "both", "each",
    "more", "most", "other", "some", "such", "no", "not", "only", "same",
    "so", "than", "too", "very", "just", "also", "as", "if", "then", "else",
}

_TOKEN_RE = re.compile(r"\b[a-z][a-z0-9_]{2,}\b")


def extract_keywords(text: str, top_n: int = 10) -> list[str]:
    """Return the top_n most significant words from text."""
    tokens = _TOKEN_RE.findall(text.lower())
    filtered = [t for t in tokens if t not in _STOPWORDS and len(t) > 2]
    if not filtered:
        return []
    counts = Counter(filtered)
    # Simple TF score weighted by length (longer words tend to be more specific)
    scores = {w: cnt * math.log(1 + len(w)) for w, cnt in counts.items()}
    ranked = sorted(scores, key=scores.__getitem__, reverse=True)
    return ranked[:top_n]


def keywords_from_events(events: list[dict], top_n: int = 15) -> list[str]:
    """Aggregate keywords across multiple events."""
    combined = " ".join(e.get("content") or "" for e in events)
    return extract_keywords(combined, top_n=top_n)
