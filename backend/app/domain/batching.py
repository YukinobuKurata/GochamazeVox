"""Splitting "N takes for a line" into calls (decisions 7-4, 7-5)."""
from __future__ import annotations

INITIAL_CHUNK = 4
MAX_TAKES_PER_REQUEST = 50  # more needs a confirmation on the screen (7-5)


def next_chunk(remaining: int, chunk_size: int) -> int:
    return max(0, min(remaining, chunk_size))


def halve(chunk_size: int) -> int | None:
    """The smaller size after running out of GPU memory, or None when one take already failed."""
    return None if chunk_size <= 1 else max(1, chunk_size // 2)
