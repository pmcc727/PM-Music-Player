"""Qt model / view pieces for the track list.

The model is the single source of truth for the track table. It owns the flat
track list and derives the *display rows*: a sequence of track rows with
non-selectable folder-header separator rows inserted whenever the containing
folder changes. It also handles search filtering, source filtering and
folder filtering, plus grouping-aware sorting.
"""

from __future__ import annotations

import os

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    Qt,
)

from .scanner import Track, album_display_name, track_identity


class _Folder:
    """A display-only folder separator row."""

    __slots__ = ("path", "name", "count")

    def __init__(self, path: str, name: str, count: int):
        self.path = path
        self.name = name
        self.count = count


class TrackTableModel(QAbstractTableModel):
    """Grouped, sortable, filterable table of tracks.

    Columns: # / Title / Artist / Time / Location / ⋮ (row actions).
    Display rows are either real tracks or folder separator headers.
    """

    HEADERS = ("#", "Title", "Artist", "Time", "Location", "")
    COL_COUNT = 6
    DOTS_COL = 5  # last column: the per-row "⋮" actions button

    # role used to distinguish row kinds
    ROW_KIND_ROLE = Qt.UserRole + 2

    def __init__(self, parent=None):
        super().__init__(parent)
        self._tracks: list[Track] = []
        self._display: list = []  # list[Track | _Folder]
        self._row_numbers: list[int] = []  # parallel: track no. or 0 for folder
        self._seen_paths: set[str] = set()  # realpath dedupe (item 7 fix)
        self._needle = ""
        self._source_filter = ""
        self._folder_filter = ""
        self._album_filter = ""
        self._identity_filter: set | None = None
        self._sort_column = -1
        self._sort_order = Qt.AscendingOrder

    # ------------------------------------------------------------------ data
    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._display)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else self.COL_COUNT

    def row_kind(self, row: int) -> str:
        """Return 'track' or 'folder' for a display row."""
        if 0 <= row < len(self._display):
            item = self._display[row]
            return "folder" if isinstance(item, _Folder) else "track"
        return "track"

    def track_at(self, row: int) -> Track | None:
        if 0 <= row < len(self._display):
            item = self._display[row]
            return item if isinstance(item, Track) else None
        return None

    def folder_at(self, row: int):
        """Return the _Folder separator at a display row, else None."""
        if 0 <= row < len(self._display):
            item = self._display[row]
            return item if not isinstance(item, Track) else None
        return None

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):
        if not index.isValid():
            return None
        item = self._display[index.row()]
        col = index.column()

        # ---- folder separator rows ----
        if isinstance(item, _Folder):
            if role == Qt.DisplayRole:
                if col == 1:
                    return item.name
                if col == 0:
                    return ""
                return ""
            if role == Qt.FontRole:
                from PySide6.QtGui import QFont

                f = QFont()
                f.setBold(True)
                return f
            if role == Qt.ForegroundRole:
                from .style import palette

                return palette().get("ACCENT", "#8b5cf6")
            if role == self.ROW_KIND_ROLE:
                return "folder"
            return None

        # ---- real track rows ----
        track = item
        if role in (Qt.DisplayRole, Qt.EditRole):
            if col == 0:
                return str(self._row_numbers[index.row()])
            if col == 1:
                return track.display_title
            if col == 2:
                return track.display_artist
            if col == 3:
                from .util import format_time

                return format_time(track.duration_ms) if track.duration_ms else "—"
            if col == 4:
                return track.path
            if col == TrackTableModel.DOTS_COL:
                return ""
        if role == Qt.ToolTipRole:
            if col == 4:
                return track.path
            if col in (1, 2):
                return f"{track.display_title} — {track.display_artist}"
        if role == Qt.UserRole + 1:
            return track
        if role == self.ROW_KIND_ROLE:
            return "track"
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return self.HEADERS[section]
        return None

    def flags(self, index: QModelIndex):
        if not index.isValid():
            return Qt.NoItemFlags
        base = Qt.ItemIsEnabled
        if self.row_kind(index.row()) == "track":
            base |= Qt.ItemIsSelectable
        return base

    # -------------------------------------------------------------- mutation
    def _rebuild(self):
        """Recompute display rows from tracks: filter, sort, group by folder."""
        tracks = self._tracks
        if self._needle:
            needle = self._needle
            tracks = [t for t in tracks if self._matches(t, needle)]
        if self._source_filter:
            src = self._source_filter
            tracks = [t for t in tracks if t.source == src]
        if self._folder_filter:
            ff = os.path.normpath(self._folder_filter)
            # recursive: a folder filter includes everything beneath it
            prefix = ff + os.sep
            tracks = [t for t in tracks if self._under_folder(t.path, ff, prefix)]
        if self._album_filter:
            af = self._album_filter
            tracks = [t for t in tracks if album_display_name(t) == af]
        if self._identity_filter is not None:
            keys = self._identity_filter
            tracks = [t for t in tracks if track_identity(t) in keys]

        # group by parent folder, preserving a deterministic folder order
        groups: dict[str, list[Track]] = {}
        for t in tracks:
            groups.setdefault(_parent_dir(t.path), []).append(t)

        if self._sort_column >= 0:
            keyfunc = self._sort_keyfunc()
            for _folder, items in groups.items():
                items.sort(key=keyfunc, reverse=self._sort_order == Qt.DescendingOrder)

        display: list = []
        numbers: list[int] = []
        n = 0
        for folder in sorted(groups.keys(), key=str.lower):
            items = groups[folder]
            display.append(_Folder(folder, _folder_display_name(folder), len(items)))
            numbers.append(0)
            for _t in items:
                n += 1
                display.append(_t)
                numbers.append(n)

        self.beginResetModel()
        self._display = display
        self._row_numbers = numbers
        self.endResetModel()

    def _matches(self, track: Track, needle: str) -> bool:
        if needle in track.display_title.lower():
            return True
        if needle in track.display_artist.lower():
            return True
        if needle in track.path.lower():
            return True
        return False

    def _sort_keyfunc(self):
        return {
            1: lambda t: t.display_title.lower(),
            2: lambda t: t.display_artist.lower(),
            3: lambda t: t.duration_ms,
            4: lambda t: t.path.lower(),
        }.get(self._sort_column, lambda t: t.display_title.lower())

    def add_tracks(self, tracks: list[Track]) -> int:
        """Add tracks, skipping any whose file path is already in the model.

        Returns the number of *new* tracks added. This keeps overlapping
        sources (e.g. adding both A and A/AA) from doubling counts.
        """
        if not tracks:
            return 0
        added: list[Track] = []
        for t in tracks:
            key = os.path.realpath(t.path)
            if key in self._seen_paths:
                continue
            self._seen_paths.add(key)
            added.append(t)
        if not added:
            return 0
        self._tracks.extend(added)
        self._rebuild()
        return len(added)

    def remove_tracks_from_source(self, source: str) -> int:
        keep = [t for t in self._tracks if t.source != source]
        removed = len(self._tracks) - len(keep)
        if removed:
            self._tracks = keep
            self._seen_paths = {os.path.realpath(t.path) for t in keep}
            self._rebuild()
        return removed

    def remove_tracks_by_paths(self, paths) -> int:
        """Drop tracks whose file lives at one of `paths` (delete from disk)."""
        gone = {os.path.realpath(p) for p in paths}
        keep = [t for t in self._tracks if os.path.realpath(t.path) not in gone]
        removed = len(self._tracks) - len(keep)
        if removed:
            self._tracks = keep
            self._seen_paths = {os.path.realpath(t.path) for t in keep}
            self._rebuild()
        return removed

    def clear(self):
        self._tracks.clear()
        self._seen_paths.clear()
        self._rebuild()

    def tracks(self) -> list[Track]:
        return self._tracks

    def visible_tracks(self) -> list[Track]:
        """Only the real track rows currently displayed (no separators)."""
        return [item for item in self._display if isinstance(item, Track)]

    def library_order(self) -> list[Track]:
        """ALL tracks (ignoring filters) in the current sort order.

        Used to auto-generate a fresh queue when the queue runs out and
        repeat-all is on.
        """
        tracks = list(self._tracks)
        if self._sort_column >= 0:
            keyfunc = self._sort_keyfunc()
            tracks.sort(key=keyfunc, reverse=self._sort_order == Qt.DescendingOrder)
        return tracks

    # -------------------------------------------------------------- filtering
    def set_filter(self, text: str):
        self._needle = (text or "").strip().lower()
        self._rebuild()

    def set_source_filter(self, source: str):
        self._source_filter = source or ""
        self._rebuild()

    def set_folder_filter(self, folder: str):
        self._folder_filter = folder or ""
        self._rebuild()

    def set_album_filter(self, album: str):
        """Filter to one album (by display name; '' clears)."""
        self._album_filter = album or ""
        self._rebuild()

    def set_identity_filter(self, keys):
        """Filter to tracks whose metadata identity is in `keys`.

        Pass ``None`` to clear the filter. An *empty* list deliberately
        filters everything out — that is what an empty playlist must show
        (the old behaviour treated it as "clear" and leaked the whole
        library into the view).
        """
        self._identity_filter = set(keys) if keys is not None else None
        self._rebuild()

    def albums(self) -> list[str]:
        """Sorted album display names across the whole library."""
        names = {album_display_name(t) for t in self._tracks}
        return sorted(names, key=str.lower)

    def tracks_for_identities(self, keys) -> list:
        """All library tracks whose identity matches any of `keys`."""
        keys = set(keys)
        return [t for t in self._tracks if track_identity(t) in keys]

    # ------------------------------------------------------------------ sort
    def sortColumn(self) -> int:
        return self._sort_column

    def sortOrder(self) -> Qt.SortOrder:
        return self._sort_order

    def sort(self, column: int, order: Qt.SortOrder = Qt.AscendingOrder):
        if column == self._sort_column:
            order = (
                Qt.DescendingOrder
                if self._sort_order == Qt.AscendingOrder
                else Qt.AscendingOrder
            )
        self._sort_column = column
        self._sort_order = order
        self._rebuild()

    def sort_by(self, column: int, descending: bool = False):
        """Explicitly sort by a column (used by the 'Sort by…' menu)."""
        self._sort_column = column
        self._sort_order = (
            Qt.DescendingOrder if descending else Qt.AscendingOrder
        )
        self._rebuild()

    def reset_sort(self):
        """Back to the default order (folder grouping, scan order within)."""
        self._sort_column = -1
        self._sort_order = Qt.AscendingOrder
        self._rebuild()

    @staticmethod
    def _under_folder(path: str, folder: str, prefix: str) -> bool:
        p = os.path.normpath(path)
        return p == folder or p.startswith(prefix)


def _parent_dir(path: str) -> str:
    return os.path.dirname(os.path.normpath(path))


def _folder_display_name(path: str) -> str:
    name = os.path.basename(os.path.normpath(path))
    return name or path