"""Small shared helpers."""

from __future__ import annotations

AUDIO_EXTENSIONS = {".mp3", ".flac", ".wav", ".ogg", ".opus"}


def format_time(ms: int) -> str:
    """Format milliseconds as m:ss or h:mm:ss."""
    if ms is None or ms < 0:
        ms = 0
    total = ms // 1000
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def human_count(n: int, one: str, many: str) -> str:
    return f"{n:,} {one if n == 1 else many}"