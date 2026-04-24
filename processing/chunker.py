"""
Split long texts into overlapping chunks for embedding.
Each chunk carries its character offset so we can reconstruct context.
"""
from dataclasses import dataclass
from typing import Iterator

from config import CHUNK_SIZE, CHUNK_OVERLAP


@dataclass
class Chunk:
    text: str
    index: int       # chunk number within parent
    char_start: int
    char_end: int


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[Chunk]:
    """Split text into overlapping character-level chunks."""
    if not text:
        return []

    # Prefer splitting on sentence/newline boundaries near the limit
    chunks: list[Chunk] = []
    start = 0
    idx = 0

    while start < len(text):
        end = min(start + size, len(text))

        if end < len(text):
            # Try to break at the last sentence-end or newline within the window
            best = _last_boundary(text, start + size // 2, end)
            if best > start:
                end = best

        chunk_text = text[start:end].strip()
        if chunk_text:
            chunks.append(Chunk(text=chunk_text, index=idx, char_start=start, char_end=end))
            idx += 1

        # Advance with overlap
        start = end - overlap if end - overlap > start else end

    return chunks


def _last_boundary(text: str, search_start: int, search_end: int) -> int:
    """Return the index of the last sentence/paragraph boundary in range."""
    for ch in reversed(text[search_start:search_end]):
        pos = text.rfind(ch, search_start, search_end)
        if pos > search_start:
            return pos + 1
    # Fall back: last space
    pos = text.rfind(" ", search_start, search_end)
    return pos + 1 if pos > search_start else search_end


def should_chunk(text: str, threshold: int = CHUNK_SIZE) -> bool:
    return len(text) > threshold
