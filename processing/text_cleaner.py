"""
Text normalization utilities.
Strips noise while preserving enough structure for meaningful embeddings.
"""
import re
import unicodedata
from typing import Optional


_URL_RE = re.compile(r"https?://\S+|www\.\S+")
_WHITESPACE_RE = re.compile(r"\s+")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f]")
_REPEAT_PUNCT_RE = re.compile(r"([^\w\s])\1{2,}")
_CODE_NOISE_RE = re.compile(r"[{};()<>=\[\]|\\^~`@#$%]{3,}")


def clean(
    text: Optional[str],
    *,
    strip_urls: bool = True,
    strip_html: bool = True,
    lowercase: bool = False,
    max_length: Optional[int] = None,
) -> str:
    if not text:
        return ""

    # Unicode normalise
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")

    # Remove control characters
    text = _CONTROL_RE.sub(" ", text)

    if strip_html:
        text = _HTML_TAG_RE.sub(" ", text)

    if strip_urls:
        text = _URL_RE.sub(" ", text)

    # Collapse repeated punctuation runs
    text = _REPEAT_PUNCT_RE.sub(r"\1", text)

    # Normalise whitespace
    text = _WHITESPACE_RE.sub(" ", text).strip()

    if lowercase:
        text = text.lower()

    if max_length and len(text) > max_length:
        text = text[:max_length]

    return text


def extract_title_from_path(path: str) -> str:
    """Turn a file path into a human-readable title."""
    from pathlib import Path
    p = Path(path)
    return p.stem.replace("_", " ").replace("-", " ").title()


def is_meaningful(text: str, min_tokens: int = 5) -> bool:
    """Reject text that's too short or mostly symbols to be worth indexing."""
    if not text or len(text.strip()) < 10:
        return False
    tokens = text.split()
    if len(tokens) < min_tokens:
        return False
    alpha_ratio = sum(c.isalpha() for c in text) / max(len(text), 1)
    return alpha_ratio > 0.3
