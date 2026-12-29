"""Loudness envelope ("waveform") extraction for the seek bar.

Decodes audio through ffmpeg (if present) into 8 kHz mono float samples and
computes an RMS peak per ~100 ms bucket. Results are cached on disk keyed by
path + mtime + size, so each file is only decoded once. Everything runs on a
worker thread; when ffmpeg is unavailable the app simply shows no waveform.
"""

from __future__ import annotations

import array
import hashlib
import json
import os
import shutil
import subprocess
import sys

from PySide6.QtCore import QObject, Signal

SAMPLE_RATE = 8000          # decode rate for envelope computation
BUCKETS_PER_SEC = 10       # loudness bins per second of audio
_WINDOW = SAMPLE_RATE // BUCKETS_PER_SEC  # samples per bucket (800)
_CHUNK = 1 << 16


def cache_dir() -> str:
    d = os.path.join(
        os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"),
        "PMMP",
        "waveforms",
    )
    os.makedirs(d, exist_ok=True)
    return d


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def _cache_key(path: str) -> str:
    st = os.stat(path)
    raw = f"{os.path.abspath(path)}|{st.st_mtime_ns}|{st.st_size}"
    return hashlib.sha1(raw.encode("utf-8", "replace")).hexdigest()


def _load_cache(path: str) -> list[float] | None:
    try:
        f = os.path.join(cache_dir(), _cache_key(path) + ".json")
        if os.path.exists(f):
            with open(f, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, list):
                return [float(x) for x in data]
    except Exception:
        pass
    return None


def _save_cache(path: str, peaks: list[float]):
    try:
        d = cache_dir()
        f = os.path.join(d, _cache_key(path) + ".json")
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "w", encoding="utf-8") as fh:
            json.dump([round(x, 4) for x in peaks], fh)
    except Exception:
        pass


def compute_peaks(path: str) -> list[float] | None:
    """Return normalized (0..1) RMS envelope, or None if unavailable."""
    if not os.path.isfile(path):
        return None
    cached = _load_cache(path)
    if cached is not None:
        return cached
    if not ffmpeg_available():
        return None

    cmd = [
        "ffmpeg", "-v", "fatal",
        "-i", path,
        "-map", "0:a:0",
        "-f", "f32le", "-ac", "1", "-ar", str(SAMPLE_RATE),
        "-",
    ]
    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
        )
    except Exception:
        return None

    assert proc.stdout is not None
    buf = array.array("f")
    little = sys.byteorder == "little"
    if not little:
        buf.byteswap()
    try:
        while True:
            chunk = proc.stdout.read(_CHUNK)
            if not chunk:
                break
            a = array.array("f")
            a.frombytes(chunk)
            if not little:
                a.byteswap()
            buf.extend(a)
        proc.wait(timeout=30)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
        return None

    if proc.returncode not in (0, None) and not buf:
        return None
    if not buf:
        return None

    peaks = _rms_buckets(buf)
    if peaks:
        _save_cache(path, peaks)
    return peaks or None


def _rms_buckets(samples: array.array) -> list[float]:
    n = len(samples)
    if n == 0:
        return []
    nbuckets = max(1, (n + _WINDOW - 1) // _WINDOW)
    out = [0.0] * nbuckets
    for i in range(nbuckets):
        start = i * _WINDOW
        end = min(start + _WINDOW, n)
        s = 0.0
        for j in range(start, end):
            v = samples[j]
            s += v * v
        mean = s / max(1, end - start)
        out[i] = mean ** 0.5  # RMS amplitude
    # normalize to 0..1
    top = max(out) if out else 0.0
    if top <= 1e-6:
        return [0.0] * nbuckets
    return [min(1.0, v / top) for v in out]


class PeaksWorker(QObject):
    """Computes the loudness envelope for one file on a worker thread."""

    ready = Signal(str, list)  # path, peaks (0..1)
    missing = Signal(str)       # path (no ffmpeg / decode failed)

    def __init__(self, path: str, parent=None):
        super().__init__(parent)
        self._path = path

    def run(self):
        from PySide6.QtCore import QThread

        peaks = None
        try:
            peaks = compute_peaks(self._path)
        except Exception:
            peaks = None
        if peaks:
            self.ready.emit(self._path, peaks)
        else:
            self.missing.emit(self._path)
        cur = QThread.currentThread()
        if cur is not None:
            cur.quit()