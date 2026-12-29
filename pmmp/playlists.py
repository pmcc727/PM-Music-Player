"""Playlist storage: virtual lists of tracks identified by metadata.

A playlist never moves files — it stores *identities* (title/artist/album/
duration). Resolving a playlist against the live library re-finds the tracks
even when they moved to another folder; entries whose files are gone simply
stop resolving (and come back if the files return).
"""

from __future__ import annotations

import json
import os


def default_store_path() -> str:
    override = os.environ.get("PMMP_PLAYLIST_FILE")
    if override:
        return override
    return os.path.expanduser(os.path.join("~", ".config", "PMMP", "playlists.json"))


class PlaylistStore:
    """Loads/saves playlists as {name: [[title, artist, album, duration], ...]}."""

    def __init__(self, path: str | None = None):
        self._path = path or default_store_path()
        self._data: dict[str, list[list]] = {}

    # ------------------------------------------------------------------ io
    def load(self) -> dict[str, list[list]]:
        try:
            with open(self._path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                self._data = {
                    str(name): [list(ident) for ident in idents]
                    for name, idents in raw.items()
                    if isinstance(idents, list)
                }
        except (OSError, ValueError):
            self._data = {}
        return self._data

    def save(self):
        d = os.path.dirname(self._path)
        if d:
            os.makedirs(d, exist_ok=True)
        tmp = self._path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self._data, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, self._path)

    # -------------------------------------------------------------- access
    @property
    def data(self) -> dict[str, list[list]]:
        return self._data

    def names(self) -> list[str]:
        return list(self._data.keys())

    def identities(self, name: str) -> list[tuple]:
        """Playlist entries as identity tuples (missing playlist -> [])."""
        return [tuple(ident) for ident in self._data.get(name, [])]

    def create(self, name: str) -> bool:
        """Create an empty playlist; False if the name already exists."""
        if name in self._data:
            return False
        self._data[name] = []
        self.save()
        return True

    def rename(self, old: str, new: str) -> bool:
        if old not in self._data or new in self._data:
            return False
        items = {k: v for k, v in self._data.items() if k != old}
        # rebuild preserving order: insert `new` where `old` was
        ordered: dict[str, list[list]] = {}
        for k, v in self._data.items():
            if k == old:
                ordered[new] = v
            else:
                ordered[k] = v
        self._data = ordered
        self.save()
        return True

    def delete(self, name: str) -> bool:
        if name not in self._data:
            return False
        del self._data[name]
        self.save()
        return True

    def clear(self, name: str) -> bool:
        if name not in self._data:
            return False
        self._data[name] = []
        self.save()
        return True

    def add_identities(self, name: str, idents: list[tuple]) -> int:
        """Append identities (skipping duplicates); returns count added."""
        if name not in self._data:
            return 0
        existing = {tuple(i) for i in self._data[name]}
        added = 0
        for ident in idents:
            t = tuple(ident)
            if t not in existing:
                existing.add(t)
                self._data[name].append(list(t))
                added += 1
        if added:
            self.save()
        return added

    def remove_identities(self, name: str, idents: list[tuple]) -> int:
        if name not in self._data:
            return 0
        drop = {tuple(i) for i in idents}
        before = len(self._data[name])
        self._data[name] = [i for i in self._data[name] if tuple(i) not in drop]
        removed = before - len(self._data[name])
        if removed:
            self.save()
        return removed
