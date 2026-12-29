"""Directory-based music library scanning.

PMMP is directory-first: the user points it at folders, tracks are listed
flat per source directory (no album grouping). Tag reading is done with
mutagen, which handles MP3 (ID3), FLAC/OGG-Opus/OGG-Vorbis (Vorbis
comments) and WAV (filename fallback).

Embedded cover art is extracted lazily (only when the UI asks for it) and
kept in a small bounded cache — see :func:`embedded_art`.
"""

from __future__ import annotations

import os
from collections import OrderedDict
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, QThread, Signal

from .util import AUDIO_EXTENSIONS


@dataclass
class Track:
    path: str
    title: str = ""
    artist: str = ""
    album: str = ""
    duration_ms: int = 0
    source: str = ""  # root directory this track came from

    @property
    def display_title(self) -> str:
        if self.title:
            return self.title
        return os.path.splitext(os.path.basename(self.path))[0]

    @property
    def display_artist(self) -> str:
        return self.artist or "Unknown Artist"


@dataclass
class SourceDir:
    path: str
    track_count: int = 0
    scanning: bool = False


def album_display_name(track: Track) -> str:
    """Album tag for grouping; untagged tracks collect under 'No Album'."""
    name = (track.album or "").strip()
    return name or "No Album"


def track_identity(track: Track) -> tuple:
    """Stable identity used by playlists to re-find tracks after moves.

    Based on metadata only (title/artist/album/duration), never the path —
    that's what makes a playlist survive a file moving to another folder.
    """
    return (
        track.display_title.strip().lower(),
        track.display_artist.strip().lower(),
        (track.album or "").strip().lower(),
        int(track.duration_ms or 0),
    )


# ------------------------------------------------------------- embedded art
#
# Embedded pictures are pulled out of the file tags on demand (the scanner
# itself never touches them, so scanning stays fast) and cached in a small
# LRU keyed by realpath. A cached None means "this file has no picture".

_ART_CACHE: "OrderedDict[str, bytes | None]" = OrderedDict()
_ART_CACHE_MAX = 64


def clear_art_cache():
    _ART_CACHE.clear()


def embedded_art(path: str) -> bytes | None:
    """Raw bytes of the picture embedded in an audio file's tags, or None.

    Handles ID3 APIC (MP3), the Vorbis 'metadata_block_picture' convention
    (FLAC / OGG / OPUS) and MP4 'covr' atoms. Results are cached; failures
    (including files without art) are cached as None so we never re-probe.
    """
    if not path:
        return None
    key = os.path.realpath(path)
    if key in _ART_CACHE:
        _ART_CACHE.move_to_end(key)
        return _ART_CACHE[key]
    data = _read_embedded_art(path)
    _ART_CACHE[key] = data
    while len(_ART_CACHE) > _ART_CACHE_MAX:
        _ART_CACHE.popitem(last=False)
    return data


def _read_embedded_art(path: str) -> bytes | None:
    try:
        if not os.path.isfile(path):
            return None
        import mutagen

        audio = mutagen.File(path)
    except Exception:
        return None
    if audio is None or audio.tags is None:
        return None
    tags = audio.tags

    # 1) ID3 APIC frames (MP3)
    try:
        import mutagen.id3

        for frame in tags.values():
            if isinstance(frame, mutagen.id3.APIC):
                data = bytes(frame.data)
                if data:
                    return data
    except Exception:
        pass

    # 2) Vorbis-comment picture (FLAC / OGG / OPUS): base64 FLAC picture block
    try:
        import base64

        import mutagen.flac

        blocks = tags.get("metadata_block_picture")
        if blocks:
            if isinstance(blocks, (list, tuple)):
                blocks = blocks[0]
            if isinstance(blocks, str):
                blocks = blocks.encode("ascii")
            pic = mutagen.flac.Picture(base64.b64decode(blocks))
            data = bytes(pic.data)
            if data:
                return data
    except Exception:
        pass

    # 3) MP4 'covr' atom (M4A etc.)
    try:
        covr = tags.get("covr")
        if covr:
            value = covr[0] if isinstance(covr, (list, tuple)) else covr
            data = bytes(value)
            if data:
                return data
    except Exception:
        pass

    return None


class ScanWorker(QObject):
    """Scans directories for audio files. Runs on a worker thread."""

    progress = Signal(str, int)          # source path, tracks found so far
    finished_source = Signal(str, list)  # source path, list[Track]
    failed = Signal(str, str)             # source path, error message
    all_finished = Signal()

    def __init__(self, sources: list[str], parent=None):
        super().__init__(parent)
        self._sources = sources
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        try:
            for src in self._sources:
                if self._cancelled:
                    break
                tracks = self._scan_dir(src)
                self.finished_source.emit(src, tracks)
        except Exception as exc:  # pragma: no cover
            self.failed.emit("", str(exc))
        finally:
            self.all_finished.emit()
            # stop this thread's event loop so the QThread can finish
            cur = QThread.currentThread()
            if cur is not None:
                cur.quit()

    def _scan_dir(self, root: str) -> list[Track]:
        tracks: list[Track] = []
        count = 0
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            if self._cancelled:
                return tracks
            # keep walk deterministic
            dirnames.sort()
            for name in sorted(filenames):
                ext = os.path.splitext(name)[1].lower()
                if ext not in AUDIO_EXTENSIONS:
                    continue
                full = os.path.join(dirpath, name)
                track = self._read_track(full, root)
                if track is not None:
                    tracks.append(track)
                    count += 1
                    if count % 25 == 0:
                        self.progress.emit(root, count)
        return tracks

    @staticmethod
    def _read_track(path: str, root: str) -> Track | None:
        try:
            import mutagen

            audio = mutagen.File(path)
        except Exception:
            audio = None

        title = artist = album = ""
        duration_ms = 0

        if audio is not None:
            try:
                duration_ms = int(round(audio.info.length * 1000))
            except Exception:
                duration_ms = 0
            try:
                tags = audio.tags
                if tags is not None:
                    title, artist, album = _extract_tags(tags)
            except Exception:
                pass

        return Track(
            path=path,
            title=title,
            artist=artist,
            album=album,
            duration_ms=duration_ms,
            source=root,
        )


def _extract_tags(tags) -> tuple[str, str, str]:
    """Pull title/artist/album out of whatever tag container mutagen gave us."""
    title = artist = album = ""

    def first(value) -> str:
        if isinstance(value, (list, tuple)) and value:
            value = value[0]
        if isinstance(value, bytes):
            value = value.decode("utf-8", "replace")
        return str(value).strip() if value is not None else ""

    # ID3-style (MP3): frame ids
    if hasattr(tags, "get") and not hasattr(tags, "raw"):
        try:
            id3_like = any(k in tags for k in ("TIT2", "TPE1", "TALB"))
        except TypeError:
            id3_like = False
        if id3_like:
            title = first(tags.get("TIT2"))
            artist = first(tags.get("TPE1"))
            album = first(tags.get("TALB"))
            if title or artist:
                return title, artist, album

    # Vorbis-comment style (FLAC, OGG, OPUS) and MP4-style (M4A etc.)
    try:
        if "title" in tags:
            title = first(tags.get("title"))
        if "artist" in tags:
            artist = first(tags.get("artist"))
        if "album" in tags:
            album = first(tags.get("album"))
    except (TypeError, KeyError):
        pass

    # RIFF INFO (WAV)
    try:
        info = getattr(tags, "info", None)
        if info is not None:
            title = title or first(info.get("INAM"))
            artist = artist or first(info.get("IART"))
            album = album or first(info.get("IPRD"))
    except Exception:
        pass

    return title, artist, album