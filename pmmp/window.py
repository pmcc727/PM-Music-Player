"""PMMP main window: directory-based library + player."""

from __future__ import annotations

import os

from PySide6.QtCore import QThread, QUrl, Qt, QPoint
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QKeySequence, QShortcut, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QInputDialog,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QSlider,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QTableView,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import __appname__, __fullname__, __version__, anim, icons, style, widgets
from .delegate import HoverTableView, TrackDelegate
from .model import TrackTableModel
from .peaks import PeaksWorker, ffmpeg_available
from .playlists import PlaylistStore
from .scanner import (
    ScanWorker,
    SourceDir,
    Track,
    album_display_name,
    embedded_art,
    track_identity,
)
from .util import AUDIO_EXTENSIONS, format_time, human_count
from .widgets import (
    AlbumArt,
    ClickSlider,
    ElidedLabel,
    IconButton,
    QueueItemDelegate,
    SourceTree,
    WaveformSeek,
    app_icon,
    art_pixmap,
)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(__appname__)
        self.setWindowIcon(app_icon())
        self.resize(1120, 720)
        self.setMinimumSize(960, 600)

        from PySide6.QtCore import QSettings

        self._settings = QSettings("PMMP", "PM-Music-Player")

        # library state
        self._model = TrackTableModel(self)
        self._sources: dict[str, SourceDir] = {}
        self._model_folder_filter = ""
        self._model_album_filter = ""
        self._suppress_selection = False
        self._library_sort_mode = "folders"  # "folders" | "albums"

        # playlists (virtual lists identified by metadata)
        self._playlist_store = PlaylistStore()
        self._playlist_store.load()
        self._active_playlist = ""  # name of the playlist filtering the table

        # scan threads (kept alive until finished)
        self._scan_jobs: list[tuple] = []
        self._active_scans = 0
        # waveform threads (kept alive until finished)
        self._peaks_jobs: list[tuple] = []

        # playback state
        self._player = QMediaPlayer(self)
        self._audio = QAudioOutput(self)
        self._player.setAudioOutput(self._audio)
        self._queue: list[Track] = []  # play order (what the queue panel shows)
        self._queue_index = -1
        self._queue_marker = False  # a fresh queue was auto-generated at row 0
        self._pre_shuffle: list[Track] | None = None  # order before shuffle-on
        self._history: list[Track] = []  # previously played tracks (prev in shuffle)
        self._shuffle = False
        self._repeat = 0  # 0 off, 1 all, 2 one
        self._hover_row = -1
        self._playing_path = ""
        self._seek_dragging = False
        self._last_queue_len = -1  # for the queue-list fade feedback

        self._build_ui()
        self._connect_player()
        self._restore_settings()
        self._update_count_label()
        self._update_empty_state()
        anim.fade_in(self, 420)  # gentle boot fade-in

    # ------------------------------------------------------------------ UI

    def _build_ui(self):
        central = QWidget()
        vbox = QVBoxLayout(central)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(0)

        # horizontal splitter: [left sidebar] | [main] | [queue sidebar]
        self._splitter = QSplitter(Qt.Horizontal)
        self._splitter.setObjectName("MainSplitter")
        self._splitter.setHandleWidth(3)
        self._splitter.setChildrenCollapsible(False)

        self._sidebar = self._build_sidebar()
        self._splitter.addWidget(self._sidebar)

        # main column: search bar + track table
        main_col = QVBoxLayout()
        main_col.setContentsMargins(0, 0, 0, 0)
        main_col.setSpacing(0)

        topbar = QHBoxLayout()
        topbar.setContentsMargins(16, 12, 16, 12)
        topbar.setSpacing(12)

        self._toggle_lib_btn = IconButton(icons.chevron_icon(18), 28)
        self._toggle_lib_btn.setToolTip("Hide/show the library sidebar (Ctrl+B)")
        self._toggle_lib_btn.clicked.connect(self._toggle_left_sidebar)
        topbar.addWidget(self._toggle_lib_btn)

        self._search = QLineEdit()
        self._search.setObjectName("SearchBox")
        self._search.setPlaceholderText("Search title, artist or path…")
        self._search.setClearButtonEnabled(True)
        self._search.setFixedWidth(420)
        self._search.addAction(icons.search_icon(18), QLineEdit.LeadingPosition)
        self._search.textChanged.connect(self._on_search_changed)
        topbar.addWidget(self._search)
        topbar.addStretch(1)

        self._count_label = QLabel()
        self._count_label.setObjectName("StatusDim")
        topbar.addWidget(self._count_label)

        self._toggle_queue_btn = IconButton(icons.chevron_icon(18), 28)
        self._toggle_queue_btn.setToolTip("Hide/show the queue sidebar (Ctrl+Q)")
        self._toggle_queue_btn.clicked.connect(self._toggle_right_sidebar)
        topbar.addWidget(self._toggle_queue_btn)

        self._settings_btn = IconButton(icons.gear_icon(18), 28)
        self._settings_btn.setToolTip("Settings")
        self._settings_btn.clicked.connect(self._open_settings)
        topbar.addWidget(self._settings_btn)

        main_col.addLayout(topbar)

        # playlist header banner: only visible while a playlist is open
        self._playlist_banner = self._build_playlist_banner()
        main_col.addWidget(self._playlist_banner)

        # table (stacked with empty-state placeholder)
        self._table = HoverTableView(self._set_hover_row, self._on_table_dots)
        self._table.setObjectName("TrackTable")
        self._table.setModel(self._model)
        self._table.setAlternatingRowColors(False)
        self._table.setShowGrid(False)
        self._table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self._table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self._table.setMouseTracking(True)
        self._table.verticalHeader().setVisible(False)
        self._table.verticalHeader().setDefaultSectionSize(36)
        self._table.setItemDelegate(
            TrackDelegate(
                lambda: self._hover_row, lambda: self._playing_path, self._table
            )
        )
        hh = self._table.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setSectionsClickable(True)
        hh.setSortIndicatorShown(True)
        hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        hh.sectionClicked.connect(self._on_header_clicked)
        hh.setContextMenuPolicy(Qt.CustomContextMenu)
        hh.customContextMenuRequested.connect(self._on_header_context_menu)
        hh.setSectionResizeMode(0, QHeaderView.Fixed)
        self._table.setColumnWidth(0, 48)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.Interactive)
        hh.setSectionResizeMode(3, QHeaderView.Interactive)
        hh.setSectionResizeMode(4, QHeaderView.Interactive)
        self._table.setColumnWidth(2, 180)
        self._table.setColumnWidth(3, 90)
        self._table.setColumnWidth(4, 200)
        hh.setSectionResizeMode(TrackTableModel.DOTS_COL, QHeaderView.Fixed)
        self._table.setColumnWidth(TrackTableModel.DOTS_COL, 40)
        self._table.setContextMenuPolicy(Qt.CustomContextMenu)
        self._table.customContextMenuRequested.connect(self._on_table_context_menu)
        self._table.doubleClicked.connect(self._on_table_double_clicked)

        self._empty_label = QLabel(
            "Your library is empty.\n\nAdd a music directory to get started —\n"
            "MP3, FLAC, WAV, OGG and OPUS are supported."
        )
        self._empty_label.setAlignment(Qt.AlignCenter)
        self._empty_label.setObjectName("StatusDim")
        self._empty_label.setFont(self._empty_label.font())

        self._stack = QStackedWidget()
        self._stack.addWidget(self._table)
        self._stack.addWidget(self._empty_label)
        main_col.addWidget(self._stack, 1)

        main_widget = QWidget()
        main_widget.setLayout(main_col)
        self._splitter.addWidget(main_widget)
        self._splitter.setStretchFactor(1, 1)

        self._right_tabs = QTabWidget()
        self._right_tabs.setObjectName("RightTabs")
        self._queue_panel = self._build_queue_panel()
        self._playlist_panel = self._build_playlist_panel()
        self._right_tabs.addTab(self._queue_panel, "Queue")
        self._right_tabs.addTab(self._playlist_panel, "Playlists")
        self._right_tabs.currentChanged.connect(self._on_right_tab_changed)
        self._splitter.addWidget(self._right_tabs)

        self._splitter.setSizes([252, 620, 264])
        vbox.addWidget(self._splitter, 1)

        self._build_player_bar()
        vbox.addWidget(self._player_bar)

        self.setCentralWidget(central)
        self._build_statusbar()
        self._install_shortcuts()
        self.setAcceptDrops(True)

    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setMinimumWidth(190)
        sidebar.setMaximumWidth(520)
        lay = QVBoxLayout(sidebar)
        lay.setContentsMargins(14, 18, 14, 14)
        lay.setSpacing(4)

        # logo
        logo_row = QHBoxLayout()
        logo_row.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(app_icon().pixmap(34, 34))
        logo.setFixedSize(34, 34)
        texts = QVBoxLayout()
        texts.setSpacing(0)
        name = QLabel(__appname__)
        name.setObjectName("AppName")
        tag = QLabel("PM-MUSIC-PLAYER")
        tag.setObjectName("AppTag")
        texts.addWidget(name)
        texts.addWidget(tag)
        logo_row.addWidget(logo)
        logo_row.addLayout(texts)
        logo_row.addStretch(1)
        lay.addLayout(logo_row)

        section_row = QHBoxLayout()
        section = QLabel("LIBRARY")
        section.setObjectName("SectionTitle")
        section_row.addWidget(section)
        section_row.addStretch(1)
        self._theme_btn = IconButton(icons.theme_icon(20), 30)
        self._theme_btn.setToolTip("Theme")
        self._theme_btn.clicked.connect(self._on_theme_menu)
        section_row.addWidget(self._theme_btn)
        lay.addLayout(section_row)

        self._source_list = SourceTree()
        self._source_list.setObjectName("SourceList")
        self._source_list.setHeaderHidden(True)
        self._source_list.setIndentation(16)
        self._source_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self._source_list.customContextMenuRequested.connect(
            self._on_source_context_menu
        )
        self._source_list.itemSelectionChanged.connect(self._on_source_selected)
        self._source_list.reclicked.connect(self._clear_library_filter)
        lay.addWidget(self._source_list, 1)

        self._add_button = QPushButton("  Add Directory")
        self._add_button.setObjectName("AccentButton")
        self._add_button.setIcon(icons.folder_plus_icon(18, "#ffffff"))
        self._add_button.setIconSize(self._add_button.iconSize())
        self._add_button.setCursor(Qt.PointingHandCursor)
        self._add_button.clicked.connect(self._on_add_directory)
        lay.addWidget(self._add_button)

        hint = QLabel("Drag & drop folders here")
        hint.setObjectName("StatusDim")
        hint.setAlignment(Qt.AlignCenter)
        lay.addWidget(hint)
        return sidebar

    def _build_queue_panel(self) -> QWidget:
        """Right sidebar: the play queue (up-next tracks)."""
        panel = QWidget()
        panel.setObjectName("QueueSidebar")
        panel.setMinimumWidth(190)
        panel.setMaximumWidth(520)
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(14, 18, 14, 14)
        lay.setSpacing(4)

        head = QHBoxLayout()
        head.setSpacing(8)
        section = QLabel("QUEUE")
        section.setObjectName("SectionTitle")
        head.addWidget(section)
        head.addStretch(1)
        self._queue_count_label = QLabel("")
        self._queue_count_label.setObjectName("StatusDim")
        head.addWidget(self._queue_count_label)
        clear_btn = QPushButton("Clear")
        clear_btn.setObjectName("GhostButton")
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.setToolTip("Clear the whole queue")
        clear_btn.clicked.connect(self._clear_queue)
        head.addWidget(clear_btn)
        lay.addLayout(head)

        self._queue_list = QListWidget()
        self._queue_list.setObjectName("QueueList")
        self._queue_list.setItemDelegate(QueueItemDelegate())
        self._queue_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self._queue_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self._queue_list.customContextMenuRequested.connect(
            self._on_queue_context_menu
        )
        self._queue_list.itemDoubleClicked.connect(self._on_queue_item_activated)
        lay.addWidget(self._queue_list, 1)

        hint = QLabel("Double-click a track to play it")
        hint.setObjectName("StatusDim")
        hint.setAlignment(Qt.AlignCenter)
        lay.addWidget(hint)
        return panel

    def _build_playlist_panel(self) -> QWidget:
        """Right-sidebar tab: virtual playlists (metadata-identified lists)."""
        panel = QWidget()
        panel.setObjectName("QueueSidebar")
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(14, 18, 14, 14)
        lay.setSpacing(4)

        head = QHBoxLayout()
        head.setSpacing(8)
        section = QLabel("PLAYLISTS")
        section.setObjectName("SectionTitle")
        head.addWidget(section)
        head.addStretch(1)
        self._playlist_count_label = QLabel("")
        self._playlist_count_label.setObjectName("StatusDim")
        head.addWidget(self._playlist_count_label)
        new_btn = QPushButton("New")
        new_btn.setObjectName("GhostButton")
        new_btn.setCursor(Qt.PointingHandCursor)
        new_btn.setToolTip("Create a new playlist")
        new_btn.clicked.connect(self._on_new_playlist)
        head.addWidget(new_btn)
        lay.addLayout(head)

        self._playlist_list = QListWidget()
        self._playlist_list.setObjectName("PlaylistList")
        self._playlist_list.setSelectionMode(QAbstractItemView.SingleSelection)
        self._playlist_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self._playlist_list.customContextMenuRequested.connect(
            self._on_playlist_context_menu
        )
        self._playlist_list.itemSelectionChanged.connect(
            self._on_playlist_selection_changed
        )
        lay.addWidget(self._playlist_list, 1)

        hint = QLabel("Playlists follow your files — they never move them")
        hint.setObjectName("StatusDim")
        hint.setAlignment(Qt.AlignCenter)
        lay.addWidget(hint)
        return panel

    def _build_playlist_banner(self) -> QWidget:
        """Header shown above the track table while a playlist is open:
        big playlist name, artwork, resolved count, back-to-library button."""
        banner = QWidget()
        banner.setObjectName("PlaylistBanner")
        banner.setVisible(False)
        lay = QHBoxLayout(banner)
        lay.setContentsMargins(18, 10, 18, 10)
        lay.setSpacing(14)

        self._banner_art = AlbumArt(52)
        lay.addWidget(self._banner_art, 0, Qt.AlignVCenter)

        texts = QVBoxLayout()
        texts.setSpacing(1)
        self._banner_title = QLabel("")
        self._banner_title.setObjectName("PlaylistBannerTitle")
        self._banner_sub = QLabel("")
        self._banner_sub.setObjectName("PlaylistBannerSub")
        texts.addWidget(self._banner_title)
        texts.addWidget(self._banner_sub)
        wrap = QWidget()
        wrap.setLayout(texts)
        lay.addWidget(wrap, 1)

        back_btn = QPushButton("Back to library")
        back_btn.setObjectName("GhostButton")
        back_btn.setCursor(Qt.PointingHandCursor)
        back_btn.setToolTip("Close the playlist and show the whole library")
        back_btn.clicked.connect(self._clear_playlist_filter)
        lay.addWidget(back_btn, 0, Qt.AlignVCenter)
        return banner

    def _update_playlist_banner(self):
        """Show/hide + refresh the playlist header banner."""
        banner = getattr(self, "_playlist_banner", None)
        if banner is None:
            return
        name = self._active_playlist
        if not name:
            banner.setVisible(False)
            banner.setMaximumHeight(16777215)
            return
        resolved = self._model.tracks_for_identities(
            self._playlist_store.identities(name)
        )
        self._banner_title.setText(name)
        self._banner_sub.setText(
            human_count(len(resolved), "track", "tracks") + "  ·  playlist"
        )
        # artwork: the first resolved track's embedded picture when the
        # setting allows it, otherwise the generated gradient tile
        self._banner_art.set_seed_text(name)
        self._banner_art.set_real_art(None)
        if resolved and widgets.real_art_enabled():
            self._banner_art.set_real_art(embedded_art(resolved[0].path))
        if not banner.isVisible():
            anim.slide_open(banner)  # slide/fade the banner in
        else:
            banner.setVisible(True)

    def _remove_tracks_from_playlist(self, name: str, tracks: list):
        """Remove the given tracks from a playlist (metadata match)."""
        tracks = [t for t in tracks if t is not None]
        if not name or not tracks:
            return
        idents = [track_identity(t) for t in tracks]
        removed = self._playlist_store.remove_identities(name, idents)
        self._refresh_playlist_panel()
        if self._active_playlist == name:
            # keep the table in sync: removed rows disappear live
            self._apply_playlist_filter()
        self._update_count_label()
        self._update_empty_state()
        self._status_label.setText(
            human_count(removed, "track", "tracks") + f" removed from '{name}'"
        )

    # ------------------------------------------------------------- playlists

    def _on_right_tab_changed(self, index: int):
        if index == 1:  # Playlists tab
            self._refresh_playlist_panel()
        anim.fade_in(self._right_tabs.widget(index), 200)

    def _refresh_playlist_panel(self):
        """Rebuild the playlist list: small artwork, name, resolved count."""
        lst = getattr(self, "_playlist_list", None)
        if lst is None:
            return
        active = self._active_playlist
        lst.blockSignals(True)
        lst.clear()
        for name in self._playlist_store.names():
            item = QListWidgetItem()
            item.setData(Qt.UserRole, name)
            item.setIcon(QIcon(art_pixmap(28, name)))
            resolved = len(
                self._model.tracks_for_identities(
                    self._playlist_store.identities(name)
                )
            )
            item.setText(f"{name}  ·  {resolved:,}")
            item.setToolTip("Virtual playlist — your files stay where they are")
            lst.addItem(item)
            if name == active:
                lst.setCurrentItem(item)
        lst.blockSignals(False)
        n = len(self._playlist_store.names())
        self._playlist_count_label.setText(
            human_count(n, "playlist", "playlists") if n else ""
        )
        anim.fade_in(lst, 160)
        self._update_playlist_banner()

    def _on_playlist_selection_changed(self):
        items = self._playlist_list.selectedItems()
        name = items[0].data(Qt.UserRole) if items else ""
        name = name or ""
        if name == self._active_playlist:
            return
        self._active_playlist = name
        # opening a playlist clears any search text so it opens in full
        self._apply_playlist_filter(clear_search=True)

    def _apply_playlist_filter(self, clear_search: bool = False):
        """Show the active playlist's tracks in the main table. Mutually
        exclusive with the source/folder/album filters."""
        self._model.set_identity_filter(None)
        self._model.set_folder_filter("")
        self._model.set_album_filter("")
        self._model.set_source_filter("")
        self._model_folder_filter = ""
        self._model_album_filter = ""
        self._suppress_selection = True
        self._source_list.setCurrentItem(None)
        self._suppress_selection = False
        if clear_search and self._search.text():
            self._search.clear()
        if self._active_playlist:
            keys = self._playlist_store.identities(self._active_playlist)
            self._model.set_identity_filter(keys)
        self._update_playlist_banner()
        self._update_count_label()
        self._update_empty_state()

    def _clear_playlist_filter(self):
        if not self._active_playlist:
            return
        self._active_playlist = ""
        lst = getattr(self, "_playlist_list", None)
        if lst is not None:
            lst.blockSignals(True)
            lst.clearSelection()
            lst.blockSignals(False)
        self._model.set_identity_filter(None)
        self._update_playlist_banner()
        self._update_count_label()
        self._update_empty_state()

    def _add_table_tracks_to_playlist(self, name: str, row: int):
        self._add_tracks_to_playlist(name, self._selected_table_tracks(row))

    def _on_new_playlist(self):
        name, ok = QInputDialog.getText(self, "New playlist", "Playlist name:")
        name = (name or "").strip()
        if not ok or not name:
            return
        if self._playlist_store.create(name):
            self._refresh_playlist_panel()
            self._status_label.setText(f"Playlist '{name}' created")
        else:
            self._status_label.setText("A playlist with that name already exists")

    def _rename_playlist(self, old: str):
        new, ok = QInputDialog.getText(
            self, "Rename playlist", "New name:", text=old
        )
        new = (new or "").strip()
        if not ok or not new or new == old:
            return
        if self._playlist_store.rename(old, new):
            if self._active_playlist == old:
                self._active_playlist = new
            self._refresh_playlist_panel()
            self._status_label.setText(f"Playlist renamed to '{new}'")
        else:
            self._status_label.setText("A playlist with that name already exists")

    def _delete_playlist(self, name: str):
        if self._playlist_store.delete(name):
            if self._active_playlist == name:
                self._active_playlist = ""
                self._model.set_identity_filter(None)
            self._refresh_playlist_panel()
            self._update_count_label()
            self._update_empty_state()
            self._status_label.setText(f"Playlist '{name}' deleted")

    def _on_playlist_context_menu(self, pos):
        item = self._playlist_list.itemAt(pos)
        menu = QMenu(self)
        if item is None:
            act_new = menu.addAction("New playlist…")
            act_new.triggered.connect(self._on_new_playlist)
            menu.exec(self._playlist_list.viewport().mapToGlobal(pos))
            return
        name = item.data(Qt.UserRole)
        act_show = menu.addAction("Show in library")
        act_rename = menu.addAction("Rename…")
        menu.addSeparator()
        act_clear = menu.addAction("Clear")
        act_delete = menu.addAction("Delete")
        chosen = menu.exec(self._playlist_list.viewport().mapToGlobal(pos))
        if chosen == act_show:
            self._playlist_list.setCurrentItem(item)
        elif chosen == act_rename:
            self._rename_playlist(name)
        elif chosen == act_clear:
            self._playlist_store.clear(name)
            self._refresh_playlist_panel()
            if self._active_playlist == name:
                self._apply_playlist_filter()
            self._status_label.setText(f"Playlist '{name}' cleared")
        elif chosen == act_delete:
            self._delete_playlist(name)

    # ------------------------------------------------------- sidebar toggles

    def _toggle_left_sidebar(self):
        visible = not self._sidebar.isVisible()
        self._sidebar.setVisible(visible)
        if visible:
            anim.fade_in(self._sidebar, 220)
        self._settings.setValue("show_left_sidebar", visible)
        self._status_label.setText(
            "Library sidebar shown" if visible else "Library sidebar hidden"
        )

    def _toggle_right_sidebar(self):
        visible = not self._right_tabs.isVisible()
        self._right_tabs.setVisible(visible)
        if visible:
            anim.fade_in(self._right_tabs, 220)
        self._settings.setValue("show_right_sidebar", visible)
        self._status_label.setText(
            "Queue sidebar shown" if visible else "Queue sidebar hidden"
        )

    def _build_player_bar(self):
        self._player_bar = QWidget()
        self._player_bar.setObjectName("PlayerBar")
        outer = QVBoxLayout(self._player_bar)
        outer.setContentsMargins(18, 8, 18, 12)
        outer.setSpacing(4)

        # --- controls row ---
        row = QHBoxLayout()
        row.setSpacing(14)

        self._art = AlbumArt(56)
        row.addWidget(self._art)

        meta = QVBoxLayout()
        meta.setSpacing(2)
        self._title_label = ElidedLabel("Not playing")
        self._title_label.setObjectName("TrackTitle")
        self._artist_label = ElidedLabel("PMMP")
        self._artist_label.setObjectName("TrackArtist")
        meta.addWidget(self._title_label)
        meta.addWidget(self._artist_label)
        meta_wrap = QWidget()
        meta_wrap.setLayout(meta)
        meta_wrap.setMinimumWidth(240)
        self._meta_wrap = meta_wrap
        row.addWidget(meta_wrap, 1)

        controls = QHBoxLayout()
        controls.setSpacing(6)
        self._shuffle_btn = IconButton(icons.shuffle_icon(), 40, checkable=True)
        self._shuffle_btn.setToolTip("Shuffle")
        self._shuffle_btn.clicked.connect(self._toggle_shuffle)
        self._prev_btn = IconButton(icons.prev_icon(), 40)
        self._prev_btn.setToolTip("Previous")
        self._prev_btn.clicked.connect(self._on_previous)
        self._play_btn = QPushButton()
        self._play_btn.setObjectName("PlayButton")
        self._play_btn.setIcon(icons.play_icon(22))
        self._play_btn.setIconSize(self._play_btn.iconSize())
        self._play_btn.setFixedSize(48, 48)
        self._play_btn.setCursor(Qt.PointingHandCursor)
        self._play_btn.clicked.connect(self._toggle_play)
        self._play_btn.setEnabled(False)
        self._next_btn = IconButton(icons.next_icon(), 40)
        self._next_btn.setToolTip("Next")
        self._next_btn.clicked.connect(self._on_next)
        self._repeat_btn = IconButton(icons.repeat_icon(), 40, checkable=True)
        self._repeat_btn.setToolTip("Repeat")
        self._repeat_btn.clicked.connect(self._cycle_repeat)
        for btn in (self._shuffle_btn, self._prev_btn, self._play_btn, self._next_btn, self._repeat_btn):
            controls.addWidget(btn)
        row.addLayout(controls)
        row.addStretch(1)

        vol_row = QHBoxLayout()
        vol_row.setSpacing(6)
        self._mute_btn = IconButton(icons.volume_icon(), 36)
        self._mute_btn.setToolTip("Mute")
        self._mute_btn.clicked.connect(self._toggle_mute)
        self._volume = ClickSlider(Qt.Horizontal)
        self._volume.setObjectName("VolumeSlider")
        self._volume.setRange(0, 100)
        self._volume.setValue(80)
        self._volume.setFixedWidth(110)
        self._volume.setToolTip("Volume — click or drag anywhere on the bar")
        self._volume.valueChanged.connect(self._on_volume_changed)
        vol_row.addWidget(self._mute_btn)
        vol_row.addWidget(self._volume)
        row.addLayout(vol_row)

        outer.addLayout(row)

        # --- seek row (waveform + click-to-seek) ---
        seek_row = QHBoxLayout()
        seek_row.setSpacing(10)
        self._pos_label = QLabel("0:00")
        self._pos_label.setObjectName("TimeLabel")
        self._pos_label.setFixedWidth(52)
        self._pos_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._seek = WaveformSeek()
        self._seek.setObjectName("SeekWaveform")
        self._seek.seek_preview.connect(self._on_seek_preview)
        self._seek.seek_committed.connect(self._on_seek_committed)
        self._dur_label = QLabel("0:00")
        self._dur_label.setObjectName("TimeLabel")
        self._dur_label.setFixedWidth(52)
        seek_row.addWidget(self._pos_label)
        seek_row.addWidget(self._seek, 1)
        seek_row.addWidget(self._dur_label)
        outer.addLayout(seek_row)

    def _build_statusbar(self):
        sb = self.statusBar()
        self._status_label = QLabel("Ready")
        self._status_label.setObjectName("StatusDim")
        sb.addWidget(self._status_label, 1)
        self._scan_progress = QProgressBar()
        self._scan_progress.setFixedWidth(160)
        self._scan_progress.setTextVisible(False)
        self._scan_progress.setRange(0, 0)
        self._scan_progress.hide()
        sb.addPermanentWidget(self._scan_progress)

    def _install_shortcuts(self):
        QShortcut(QKeySequence("Space"), self, self._toggle_play)
        QShortcut(QKeySequence("Ctrl+O"), self, self._on_add_directory)
        QShortcut(QKeySequence("Ctrl+F"), self, lambda: (self._search.setFocus(), self._search.selectAll()))
        QShortcut(QKeySequence("Escape"), self, self._on_escape)
        QShortcut(QKeySequence("Ctrl+M"), self, self._toggle_mute)
        QShortcut(QKeySequence("Ctrl+B"), self, self._toggle_left_sidebar)
        QShortcut(QKeySequence("Ctrl+Q"), self, self._toggle_right_sidebar)
        del_sc = QShortcut(QKeySequence(Qt.Key_Delete), self._queue_list)
        del_sc.setContext(Qt.WidgetShortcut)
        del_sc.activated.connect(self._remove_selected_queue_items)
    # ------------------------------------------------------- hover / search

    def _set_hover_row(self, row: int):
        if row != self._hover_row:
            self._hover_row = row
            self._table.viewport().update()

    def _on_search_changed(self, text: str):
        self._model.set_filter(text)
        self._update_count_label()
        self._update_empty_state()

    def _on_header_clicked(self, section: int):
        if section == TrackTableModel.DOTS_COL:
            return  # the '⋮' column is not sortable
        if section == 0:
            self._model.reset_sort()
        else:
            self._model.sort(section)
        self._sync_header_indicator()

    def _sync_header_indicator(self):
        hh = self._table.horizontalHeader()
        col = self._model.sortColumn()
        if col >= 0:
            hh.setSortIndicator(col, self._model.sortOrder())
        else:
            hh.setSortIndicator(-1, Qt.AscendingOrder)

    def _on_header_context_menu(self, pos):
        menu = QMenu(self)
        self._add_sort_menu(menu)
        menu.exec(self._table.horizontalHeader().mapToGlobal(pos))

    def _add_sort_menu(self, menu: QMenu):
        """'Sort by…' submenu shared by the header and table context menus."""
        menu.addSeparator()
        sub = menu.addMenu("Sort by")
        entries = ((-1, "Default order"), (1, "Title"), (2, "Artist"),
                   (3, "Time"), (4, "Location"))
        for col, label in entries:
            act = sub.addAction(label)
            act.setCheckable(True)
            act.setChecked(self._model.sortColumn() == col)
            act.triggered.connect(
                lambda _=False, c=col: self._sort_by_menu(c)
            )
        sub.addSeparator()
        act_asc = sub.addAction("Ascending")
        act_asc.setCheckable(True)
        act_asc.setChecked(self._model.sortOrder() == Qt.AscendingOrder)
        act_asc.triggered.connect(lambda: self._set_order(False))
        act_desc = sub.addAction("Descending")
        act_desc.setCheckable(True)
        act_desc.setChecked(self._model.sortOrder() == Qt.DescendingOrder)
        act_desc.triggered.connect(lambda: self._set_order(True))

    def _sort_by_menu(self, column: int):
        if column == -1:
            self._model.reset_sort()
        else:
            self._model.sort_by(column, descending=False)
        self._sync_header_indicator()

    def _set_order(self, descending: bool):
        col = self._model.sortColumn()
        self._model.sort_by(col if col >= 0 else 1, descending=descending)
        self._sync_header_indicator()

    def _update_count_label(self):
        shown = len(self._model.visible_tracks())
        total = len(self._model.tracks())
        if shown == total:
            self._count_label.setText(human_count(total, "track", "tracks"))
        else:
            self._count_label.setText(f"{shown:,} of {total:,} tracks")

    def _update_empty_state(self):
        empty = len(self._model.visible_tracks()) == 0
        if empty and self._active_playlist:
            if self._search.text():
                self._empty_label.setText(
                    f"No matches for '{self._search.text()}'\n"
                    f"in playlist '{self._active_playlist}'."
                )
            else:
                self._empty_label.setText(
                    f"Playlist '{self._active_playlist}' is empty.\n\n"
                    "Add tracks with the '⋮' button on any row,\n"
                    "or right-click → Add to Playlist."
                )
        elif empty:
            self._empty_label.setText(
                "Your library is empty.\n\nAdd a music directory to get "
                "started —\nMP3, FLAC, WAV, OGG and OPUS are supported."
            )
        prev = self._stack.currentWidget()
        self._stack.setCurrentWidget(self._empty_label if empty else self._table)
        if prev is not self._stack.currentWidget():
            anim.fade_in(self._stack.currentWidget(), 160)

    def _on_escape(self):
        if self._search.text():
            self._search.clear()
        else:
            self._search.clearFocus()

    # ------------------------------------------------------------- sources

    def _on_add_directory(self):
        path = QFileDialog.getExistingDirectory(self, "Add music directory")
        if path:
            self.add_source(path)

    def add_source(self, path: str, select: bool = True) -> bool:
        path = os.path.normpath(path)
        if not os.path.isdir(path):
            self._status_label.setText(f"Not a directory: {path}")
            return False
        # refuse sources that duplicate an existing one (same dir, or a
        # sub-folder of it) — this is what made counts look doubled
        real = os.path.realpath(path)
        for existing in self._sources:
            ereal = os.path.realpath(existing)
            if real == ereal or real.startswith(ereal + os.sep):
                self._status_label.setText(
                    "Already in library (covered by "
                    f"{self._source_display_name(existing)})"
                )
                if select:
                    self._select_source_item(existing)
                return False
        src = SourceDir(path=path)
        self._sources[path] = src

        if self._library_sort_mode == "folders":
            item = QTreeWidgetItem([self._source_display_name(path)])
            item.setData(0, Qt.UserRole, path)
            item.setToolTip(0, path)
            self._source_list.addTopLevelItem(item)
            if select:
                self._select_source_item(path)

        self._start_scan(path)
        return True

    @staticmethod
    def _source_display_name(path: str) -> str:
        name = os.path.basename(os.path.normpath(path)) or path
        if name in ("", os.sep, "/"):
            return path
        return name

    def _find_source_item(self, path: str) -> QTreeWidgetItem | None:
        for i in range(self._source_list.topLevelItemCount()):
            item = self._source_list.topLevelItem(i)
            if item.data(0, Qt.UserRole) == path:
                return item
        return None

    def _select_source_item(self, path: str):
        item = self._find_source_item(path)
        if item is not None:
            self._source_list.setCurrentItem(item)

    def _on_source_selected(self):
        if self._suppress_selection:
            return
        item = self._source_list.currentItem()
        if item is None:
            return
        if item.data(0, Qt.UserRole + 1) == "album":
            self._on_album_selected(item)
            return
        path = item.data(0, Qt.UserRole)
        if not path:
            return
        if item.parent() is None:
            # source root selected -> show the whole source
            self._model.set_source_filter(path)
            self._model.set_folder_filter("")
            self._model_folder_filter = ""
        else:
            # sub-folder selected -> filter to it; clicking it again clears
            if self._model_folder_filter == path:
                self._suppress_selection = True
                self._source_list.setCurrentItem(None)
                self._suppress_selection = False
                self._model.set_folder_filter("")
                self._model_folder_filter = ""
            else:
                self._model.set_source_filter("")
                self._model.set_folder_filter(path)
                self._model_folder_filter = path
        self._update_count_label()
        self._update_empty_state()

    def _remove_source(self, path: str):
        if not path:
            return
        # stop playback if the playing track came from this source
        if self._playing_path and self._playing_path.startswith(path + os.sep):
            self._player.stop()
        self._model.remove_tracks_from_source(path)
        self._sources.pop(path, None)
        if self._library_sort_mode == "folders":
            item = self._find_source_item(path)
            if item is not None:
                idx = self._source_list.indexOfTopLevelItem(item)
                self._source_list.takeTopLevelItem(idx)
        else:
            self._rebuild_album_items()
        self._update_count_label()
        self._update_empty_state()
        self._status_label.setText("Removed from library")

    def _on_source_context_menu(self, pos):
        item = self._source_list.itemAt(pos)
        if item is not None and item.data(0, Qt.UserRole + 1) == "album":
            menu = QMenu(self)
            act_all = menu.addAction("Show All Tracks")
            if menu.exec(self._source_list.viewport().mapToGlobal(pos)) == act_all:
                self._clear_library_filter()
            return
        if item is None:
            menu = QMenu(self)
            act_all = menu.addAction("Show All Tracks")
            if menu.exec(self._source_list.viewport().mapToGlobal(pos)) == act_all:
                self._clear_library_filter()
            return
        path = item.data(0, Qt.UserRole)
        menu = QMenu(self)
        if item.parent() is None:
            act_rescan = menu.addAction("Rescan")
            act_open = menu.addAction("Open Folder")
            act_remove = menu.addAction("Remove from Library")
            menu.addSeparator()
            act_all = menu.addAction("Show All Tracks")
            chosen = menu.exec(self._source_list.viewport().mapToGlobal(pos))
            if chosen == act_rescan:
                self._start_scan(path, rescan=True)
            elif chosen == act_open:
                QDesktopServices.openUrl(QUrl.fromLocalFile(path))
            elif chosen == act_remove:
                self._remove_source(path)
            elif chosen == act_all:
                self._clear_library_filter()
        else:
            act_open = menu.addAction("Open Folder")
            act_all = menu.addAction("Show All Tracks")
            chosen = menu.exec(self._source_list.viewport().mapToGlobal(pos))
            if chosen == act_open:
                QDesktopServices.openUrl(QUrl.fromLocalFile(path))
            elif chosen == act_all:
                self._clear_library_filter()

    def _clear_library_filter(self):
        self._suppress_selection = True
        self._source_list.setCurrentItem(None)
        self._suppress_selection = False
        self._model_folder_filter = ""
        self._model_album_filter = ""
        self._model.set_source_filter("")
        self._model.set_folder_filter("")
        self._model.set_album_filter("")
        self._clear_playlist_filter()
        self._update_count_label()
        self._update_empty_state()

    def _on_table_context_menu(self, pos):
        idx = self._table.indexAt(pos)
        if not idx.isValid():
            return
        track = idx.data(Qt.UserRole + 1)
        folder = self._model.folder_at(idx.row())
        menu = QMenu(self)
        if folder is not None:
            act_open = menu.addAction("Open Folder")
            act_filter = menu.addAction("Show Only This Folder")
            self._add_sort_menu(menu)
            chosen = menu.exec(self._table.viewport().mapToGlobal(pos))
            if chosen == act_open:
                QDesktopServices.openUrl(QUrl.fromLocalFile(folder.path))
            elif chosen == act_filter:
                self._model.set_folder_filter(folder.path)
                self._model_folder_filter = folder.path
                self._update_count_label()
                self._update_empty_state()
            return
        act_play = menu.addAction("Play")
        menu.addSeparator()
        act_next = menu.addAction("Add to Queue as Next")
        act_end = menu.addAction("Add to Queue at End")
        act_rm_pl = None
        if self._active_playlist:
            menu.addSeparator()
            act_rm_pl = menu.addAction(
                f"Remove from Playlist '{self._active_playlist}'"
            )
        menu.addSeparator()
        pl_menu = menu.addMenu("Add to Playlist")
        for pname in self._playlist_store.names():
            act = pl_menu.addAction(pname)
            act.triggered.connect(
                lambda _=False, n=pname, r=idx.row():
                self._add_table_tracks_to_playlist(n, r)
            )
        pl_menu.addSeparator()
        act_new_pl = pl_menu.addAction("New playlist…")
        act_new_pl.triggered.connect(self._on_new_playlist)
        menu.addSeparator()
        act_folder = menu.addAction("Open Containing Folder")
        act_copy = menu.addAction("Copy Path")
        self._add_sort_menu(menu)
        chosen = menu.exec(self._table.viewport().mapToGlobal(pos))
        if chosen == act_play:
            self._play_view_row(idx.row())
        elif chosen == act_next:
            self._add_tracks_to_queue(
                self._selected_table_tracks(idx.row()), position="next"
            )
        elif chosen == act_end:
            self._add_tracks_to_queue(
                self._selected_table_tracks(idx.row()), position="end"
            )
        elif act_rm_pl is not None and chosen == act_rm_pl:
            self._remove_tracks_from_playlist(
                self._active_playlist, self._selected_table_tracks(idx.row())
            )
        elif chosen == act_folder and track:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(track.path)))
        elif chosen == act_copy and track:
            from PySide6.QtWidgets import QApplication

            QApplication.clipboard().setText(track.path)
            self._status_label.setText("Path copied")

    def _tracks_for_dots_menu(self, row: int) -> list:
        """Tracks a '⋮' click should act on: the whole selection when the
        clicked row is part of it, otherwise just that row."""
        sm = self._table.selectionModel()
        if sm is not None:
            rows = sorted({i.row() for i in sm.selectedRows()})
            if row in rows and len(rows) > 1:
                return [t for t in (self._model.track_at(r) for r in rows)
                        if t is not None]
        t = self._model.track_at(row)
        return [t] if t is not None else []

    def _on_table_dots(self, row: int):
        """Popup block for the per-row '⋮' button: queue adds, playlist add,
        delete from disk."""
        tracks = self._tracks_for_dots_menu(row)
        if not tracks:
            return
        menu = self._row_actions_menu(tracks)
        # open the block right below the '⋮' button of the clicked row
        idx = self._model.index(row, TrackTableModel.DOTS_COL)
        rect = self._table.visualRect(idx)
        menu.exec(
            self._table.viewport().mapToGlobal(rect.bottomRight() + QPoint(0, 2))
        )

    def _row_actions_menu(self, tracks: list) -> QMenu:
        """Build the '⋮' popup block for the given tracks. Every action is
        wired via triggered(), so it also works when triggered headlessly."""
        tracks = [t for t in tracks if t is not None]
        menu = QMenu(self)
        act_next = menu.addAction("Add to Queue as Next")
        act_next.triggered.connect(
            lambda _=False: self._add_tracks_to_queue(tracks, position="next")
        )
        act_end = menu.addAction("Add to Queue at End")
        act_end.triggered.connect(
            lambda _=False: self._add_tracks_to_queue(tracks, position="end")
        )
        if self._active_playlist:
            menu.addSeparator()
            act_rm_pl = menu.addAction(
                f"Remove from Playlist '{self._active_playlist}'"
            )
            act_rm_pl.triggered.connect(
                lambda _=False: self._remove_tracks_from_playlist(
                    self._active_playlist, tracks
                )
            )
        menu.addSeparator()
        pl_menu = menu.addMenu("Add to Playlist")
        for pname in self._playlist_store.names():
            act = pl_menu.addAction(pname)
            act.triggered.connect(
                lambda _=False, n=pname: self._add_tracks_to_playlist(n, tracks)
            )
        pl_menu.addSeparator()
        act_new_pl = pl_menu.addAction("New playlist…")
        act_new_pl.triggered.connect(self._on_new_playlist)
        menu.addSeparator()
        act_del = menu.addAction(
            "Delete from Disk" if len(tracks) == 1
            else f"Delete {len(tracks):,} Files from Disk"
        )
        act_del.triggered.connect(
            lambda _=False: self._delete_tracks_from_disk(tracks)
        )
        return menu

    def _add_tracks_to_playlist(self, name: str, tracks: list):
        tracks = [t for t in tracks if t is not None]
        if not tracks:
            return
        idents = [track_identity(t) for t in tracks]
        added = self._playlist_store.add_identities(name, idents)
        self._refresh_playlist_panel()
        self._status_label.setText(
            human_count(added, "track", "tracks") + f" added to '{name}'"
        )

    def _confirm_files_deleted(self, n: int) -> bool:
        """Ask the user before permanently deleting files."""
        ret = QMessageBox.question(
            self,
            "Delete from disk",
            f"Permanently delete {human_count(n, 'file', 'files')}?\n"
            "This cannot be undone.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        return ret == QMessageBox.Yes

    def _delete_tracks_from_disk(self, tracks: list):
        """Permanently remove the files, then sync model/queue/tree."""
        tracks = [t for t in tracks if t is not None]
        if not tracks:
            return
        if not self._confirm_files_deleted(len(tracks)):
            return
        gone: set[str] = set()
        failed = 0
        sources: set[str] = set()
        for t in tracks:
            try:
                os.remove(t.path)
                gone.add(os.path.realpath(t.path))
                sources.add(t.source)
            except OSError:
                failed += 1
        if not gone:
            self._status_label.setText("Could not delete the files")
            return
        self._model.remove_tracks_by_paths(gone)
        self._remove_queue_tracks_by_paths(gone)
        self._refresh_tree_after_deletion(sources)
        self._refresh_playlist_panel()
        self._update_count_label()
        self._update_empty_state()
        msg = human_count(len(gone), "track", "tracks") + " deleted from disk"
        if failed:
            msg += f" ({failed} could not be removed)"
        self._status_label.setText(msg)

    def _remove_queue_tracks_by_paths(self, gone: set):
        """Drop queue entries whose files were deleted; stop if current one."""
        if not gone:
            return
        current_deleted = False
        if 0 <= self._queue_index < len(self._queue):
            current_deleted = os.path.realpath(
                self._queue[self._queue_index].path
            ) in gone
        before = len(self._queue)
        self._queue = [t for t in self._queue
                       if os.path.realpath(t.path) not in gone]
        if self._pre_shuffle is not None:
            self._pre_shuffle = [t for t in self._pre_shuffle
                                if os.path.realpath(t.path) not in gone]
        if current_deleted:
            self._player.stop()
            self._playing_path = ""
            self._title_label.setText("Not playing")
            self._artist_label.setText("PMMP")
            self._art.set_track(None)
            self._seek.clear_peaks()
        self._queue_index = (
            -1 if not self._queue else min(self._queue_index, len(self._queue) - 1)
        )
        self._table.viewport().update()
        self._refresh_queue_panel()
        removed = before - len(self._queue)
        if removed:
            self._status_label.setText(
                human_count(removed, "track", "tracks") + " removed from queue"
            )

    def _refresh_tree_after_deletion(self, sources):
        """Update sidebar counts/children after files were deleted."""
        if self._library_sort_mode == "albums":
            self._rebuild_album_items()
            return
        for path in sources:
            item = self._find_source_item(path)
            if item is None:
                continue
            tracks = [t for t in self._model.tracks() if t.source == path]
            src = self._sources.get(path)
            if src is not None:
                src.track_count = len(tracks)
            if tracks:
                item.setText(
                    0, f"{self._source_display_name(path)}  ·  {len(tracks):,}"
                )
                self._populate_folder_children(item, path, tracks)
            else:
                item.takeChildren()
                item.setText(0, self._source_display_name(path))

    def _selected_table_tracks(self, fallback_row: int) -> list:
        """Tracks for the selected table rows (or the single row under the cursor)."""
        rows = sorted({index.row() for index in self._table.selectionModel().selectedRows()}
                      if self._table.selectionModel() else set())
        # selectedRows() returns model rows of selected *items*; with row
        # selection behavior this maps 1:1 to display rows
        tracks = []
        for row in rows:
            t = self._model.track_at(row)
            if t is not None:
                tracks.append(t)
        if not tracks:
            t = self._model.track_at(fallback_row)
            if t is not None:
                tracks.append(t)
        return tracks

    def _on_table_double_clicked(self, index):
        self._play_view_row(index.row())

    # ------------------------------------------------------------- scanning

    def _start_scan(self, path: str, rescan: bool = False):
        if rescan:
            self._model.remove_tracks_from_source(path)
            self._update_count_label()
            self._update_empty_state()
        src = self._sources.setdefault(path, SourceDir(path=path))
        src.scanning = True

        thread = QThread()
        worker = ScanWorker([path])
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_scan_progress)
        worker.finished_source.connect(self._on_scan_finished)
        thread.start()
        self._scan_jobs.append((thread, worker))
        self._active_scans += 1

        def _done(_t=thread, _w=worker):
            try:
                self._scan_jobs.remove((_t, _w))
            except ValueError:
                pass
            self._active_scans -= 1
            if self._active_scans <= 0:
                self._scan_progress.hide()
                self._status_label.setText(
                    human_count(len(self._model.tracks()), "track", "tracks")
                    + " in library"
                )

        thread.finished.connect(_done)
        self._scan_progress.show()
        self._status_label.setText(f"Scanning {path}…")

    def _on_scan_progress(self, source: str, count: int):
        self._status_label.setText(f"Scanning {source}… {count:,} tracks found")

    def _on_scan_finished(self, source: str, tracks: list):
        added = self._model.add_tracks(list(tracks))
        src = self._sources.get(source)
        if src is not None:
            src.track_count += added
            src.scanning = False
            if self._library_sort_mode == "folders":
                item = self._find_source_item(source)
                if item is not None:
                    item.setText(0, f"{self._source_display_name(source)}  ·  {src.track_count:,}")
                    self._populate_folder_children(item, source, tracks)
        if self._library_sort_mode == "albums":
            self._rebuild_album_items()
        self._refresh_playlist_panel()
        self._update_count_label()
        self._update_empty_state()

    def _populate_folder_children(self, source_item: QTreeWidgetItem,
                                   source: str, tracks: list):
        """Rebuild this source's tree children as a real folder hierarchy.

        Every folder that contains audio (directly or deeper down) gets an
        entry with its plain name; entries that have audio-containing
        sub-folders get children of their own, so the tree mirrors
        folder1 > folder2 > folder3 with expand arrows only where there is
        something to expand into.
        """
        source_item.takeChildren()
        src_norm = os.path.normpath(source)

        # every folder that directly contains audio files
        audio_folders: set[str] = set()
        for t in tracks:
            audio_folders.add(os.path.dirname(os.path.normpath(t.path)))

        entries: dict[str, QTreeWidgetItem] = {src_norm: source_item}
        pal_dim = style.palette()["TEXT_DIM"]

        def entry_for(path: str) -> QTreeWidgetItem:
            if path in entries:
                return entries[path]
            parent_entry = entry_for(os.path.dirname(path))
            child = QTreeWidgetItem([os.path.basename(path) or path])
            child.setData(0, Qt.UserRole, path)
            child.setToolTip(0, path)
            child.setIcon(0, icons.folder_icon(16, pal_dim))
            parent_entry.addChild(child)
            entries[path] = child
            return child

        # create in alphabetical order so siblings stay sorted
        for folder in sorted(audio_folders,
                             key=lambda p: (os.path.basename(p).lower(), p)):
            if folder == src_norm:
                continue  # the source root row already represents it
            entry_for(folder)

        def sort_kids(item):
            item.sortChildren(0, Qt.AscendingOrder)
            for i in range(item.childCount()):
                sort_kids(item.child(i))

        sort_kids(source_item)
        source_item.setExpanded(False)

    # ------------------------------------------------------- library view mode

    def _rebuild_album_items(self):
        """Album-mode tree: one flat entry per album (tag; 'No Album' fallback)."""
        self._suppress_selection = True
        self._source_list.clear()
        counts: dict[str, int] = {}
        first_track: dict[str, Track] = {}
        for t in self._model.tracks():
            name = album_display_name(t)
            counts[name] = counts.get(name, 0) + 1
            if name not in first_track:
                first_track[name] = t
        pal_dim = style.palette()["TEXT_DIM"]
        for album in sorted(counts, key=str.lower):
            item = QTreeWidgetItem([f"{album}  ·  {counts[album]:,}"])
            item.setData(0, Qt.UserRole, album)
            item.setData(0, Qt.UserRole + 1, "album")
            # real embedded cover art when available (and enabled in settings)
            icon = None
            t = first_track.get(album)
            if t is not None:
                icon = widgets.icon_from_art(embedded_art(t.path))
            item.setIcon(0, icon if icon is not None else icons.disc_icon(16, pal_dim))
            self._source_list.addTopLevelItem(item)
        self._suppress_selection = False
        anim.fade_in(self._source_list, 160)

    def _rebuild_source_items(self):
        """Folder-mode tree: one top-level entry per source, folder children
        rebuilt from the current track list."""
        self._suppress_selection = True
        self._source_list.clear()
        by_source: dict[str, list] = {}
        for t in self._model.tracks():
            by_source.setdefault(t.source, []).append(t)
        for path, src in self._sources.items():
            item = QTreeWidgetItem([self._source_display_name(path)])
            item.setData(0, Qt.UserRole, path)
            item.setToolTip(0, path)
            self._source_list.addTopLevelItem(item)
            tracks = by_source.get(path, [])
            if tracks:
                self._populate_folder_children(item, path, tracks)
            if src.track_count:
                item.setText(
                    0, f"{self._source_display_name(path)}  ·  {src.track_count:,}"
                )
        self._suppress_selection = False
        anim.fade_in(self._source_list, 160)

    def _set_library_sort_mode(self, mode: str):
        mode = "albums" if mode == "albums" else "folders"
        if mode == self._library_sort_mode:
            return
        self._library_sort_mode = mode
        self._settings.setValue("library_sort_mode", mode)
        self._settings.sync()
        # filters don't carry across modes
        self._model.set_folder_filter("")
        self._model.set_album_filter("")
        self._model_folder_filter = ""
        self._model_album_filter = ""
        if mode == "albums":
            self._rebuild_album_items()
        else:
            self._rebuild_source_items()
        self._update_count_label()
        self._update_empty_state()
        self._status_label.setText(f"Library view: {mode}")

    def _on_album_selected(self, item: QTreeWidgetItem):
        album = item.data(0, Qt.UserRole)
        # playlist filtering is mutually exclusive with album filtering
        self._clear_playlist_filter()
        # re-clicking the active album clears the filter
        if self._model_album_filter == album:
            self._suppress_selection = True
            self._source_list.setCurrentItem(None)
            self._suppress_selection = False
            self._model_album_filter = ""
            self._model.set_album_filter("")
        else:
            self._model_album_filter = album
            self._model.set_album_filter(album)
        self._update_count_label()
        self._update_empty_state()

    # ------------------------------------------------------------- playback

    def _connect_player(self):
        self._player.positionChanged.connect(self._on_position_changed)
        self._player.durationChanged.connect(self._on_duration_changed)
        self._player.playbackStateChanged.connect(self._on_playback_state_changed)
        self._player.mediaStatusChanged.connect(self._on_media_status_changed)
        self._player.errorOccurred.connect(self._on_media_error)

    def _on_position_changed(self, pos: int):
        self._seek.set_position(pos)
        self._pos_label.setText(format_time(pos))

    def _on_duration_changed(self, dur: int):
        self._seek.set_duration(max(0, dur))
        self._dur_label.setText(format_time(dur))
        self._load_waveform_for_current()

    def _on_playback_state_changed(self, state):
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self._play_btn.setIcon(icons.pause_icon(22) if playing else icons.play_icon(22))
        has_media = not self._player.source().isEmpty()
        self._play_btn.setEnabled(bool(self._queue) or has_media)
        if self._playing_path:
            track = self._find_track(self._playing_path)
            if track:
                suffix = " — PMMP" if not playing else ""
                self.setWindowTitle(f"{track.display_title} — {track.display_artist}{suffix}")

    def _on_media_status_changed(self, status):
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            if self._repeat == 2:
                self._player.setPosition(0)
                self._player.play()
            else:
                self._on_next()

    def _on_media_error(self, *args):
        msg = str(args[-1]) if args else "Playback error"
        self._status_label.setText(f"Playback error: {msg}")

    def _find_track(self, path: str) -> Track | None:
        for t in self._model.tracks():
            if t.path == path:
                return t
        return None

    def _play_view_row(self, view_row: int):
        # view_row is a *display* row; folder separators are ignored
        track = self._model.track_at(view_row)
        if track is None:
            return
        tracks = self._model.visible_tracks()
        self._set_queue(tracks, start_path=track.path)

    def _set_queue(self, tracks: list, start_path: str = ""):
        """Replace the play queue with `tracks` and start at `start_path`.

        The queue list *is* the play order: in shuffle mode it is kept
        shuffled, so the queue panel always shows the actual up-next songs.
        """
        self._push_history()
        self._queue = list(tracks)
        self._queue_marker = False
        self._queue_index = -1
        if start_path:
            self._queue_index = next(
                (i for i, t in enumerate(self._queue) if t.path == start_path), -1
            )
        if self._queue_index < 0 and self._queue:
            self._queue_index = 0
        if self._shuffle and len(self._queue) > 1:
            import random

            random.shuffle(self._queue)
            if start_path:
                self._queue_index = next(
                    (i for i, t in enumerate(self._queue) if t.path == start_path), 0
                )
        self._refresh_queue_panel()
        if 0 <= self._queue_index < len(self._queue):
            self._play_current()
        else:
            self._update_queue_only()

    def _push_history(self):
        """Remember the track we're leaving so Previous can return to it."""
        if not self._playing_path:
            return
        track = self._find_track(self._playing_path)
        if track is not None and (not self._history or self._history[-1] is not track):
            self._history.append(track)
            if len(self._history) > 500:
                del self._history[: len(self._history) - 500]

    def _update_queue_only(self):
        """No track playing: just refresh dependent UI."""
        self._refresh_queue_panel()
        has_media = not self._player.source().isEmpty()
        self._play_btn.setEnabled(bool(self._queue) or has_media)

    def _play_current(self):
        if not (0 <= self._queue_index < len(self._queue)):
            return
        track = self._queue[self._queue_index]
        self._playing_path = track.path
        self._player.setSource(QUrl.fromLocalFile(track.path))
        self._player.play()
        self._art.set_track(track)
        anim.fade_in(self._art, 180)  # soft crossfade of the tile on change
        anim.fade_in(self._meta_wrap, 180)
        self._title_label.setText(track.display_title)
        self._artist_label.setText(track.display_artist)
        self._play_btn.setEnabled(True)
        self._table.viewport().update()
        self._refresh_queue_panel()

    def _toggle_play(self):
        if not self._queue and self._model.visible_tracks():
            self._play_view_row(self._first_track_row())
            return
        state = self._player.playbackState()
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
        else:
            if self._player.source().isEmpty():
                if self._model.visible_tracks():
                    self._play_view_row(self._first_track_row())
            else:
                self._player.play()

    def _first_track_row(self) -> int:
        """Display-row index of the first track (skipping a leading separator)."""
        for r in range(self._model.rowCount()):
            if self._model.row_kind(r) == "track":
                return r
        return -1

    def _on_next(self):
        if not self._queue:
            return
        self._push_history()
        nxt = self._queue_index + 1
        if nxt >= len(self._queue):
            if self._repeat == 1:
                self._auto_extend_queue()
                return
            nxt = -1
        if nxt == -1:
            self._player.stop()
            self._playing_path = ""
            self._status_label.setText("End of queue")
            return
        self._queue_index = nxt
        self._play_current()

    def _on_previous(self):
        if not self._queue:
            return
        if self._player.position() > 3000:
            self._player.setPosition(0)
            return
        # 1) playback history — the track that was *actually* playing before
        #    this one (this is what makes Previous behave in shuffle mode)
        while self._history:
            prev_track = self._history.pop()
            idx = next(
                (i for i, t in enumerate(self._queue) if t.path == prev_track.path),
                -1,
            )
            if idx >= 0:
                self._queue_index = idx
                self._play_current()
                return
        # 2) fallback: previous row in the current order
        prev = self._queue_index - 1
        if prev < 0:
            prev = len(self._queue) - 1 if self._repeat == 1 else 0
        self._queue_index = prev
        self._play_current()

    def _auto_extend_queue(self):
        """Repeat-all ran the queue out: build a fresh queue from the tracks
        currently on screen — i.e. the active folder/source/album/playlist/
        search filter, or the whole library when nothing is filtered — in the
        current order (shuffled when shuffle is on), and mark it visually in
        the queue list."""
        tracks = self._model.visible_tracks()
        if not tracks:
            self._player.stop()
            self._playing_path = ""
            self._status_label.setText("End of queue")
            return
        if self._shuffle:
            import random

            random.shuffle(tracks)
        self._queue = tracks
        self._queue_index = 0
        self._queue_marker = True
        self._pre_shuffle = None
        self._refresh_queue_panel()
        self._status_label.setText("Repeat all: started a new queue")
        self._play_current()

    def _toggle_shuffle(self):
        self._shuffle = self._shuffle_btn.isChecked()
        current = self._playing_path
        if self._shuffle:
            if self._queue:
                self._pre_shuffle = list(self._queue)
                import random

                random.shuffle(self._queue)
                if current:
                    idx = next(
                        (i for i, t in enumerate(self._queue) if t.path == current), -1
                    )
                    if idx >= 0:
                        self._queue_index = idx
        else:
            if self._pre_shuffle is not None:
                self._queue = list(self._pre_shuffle)
                self._pre_shuffle = None
                if current:
                    idx = next(
                        (i for i, t in enumerate(self._queue) if t.path == current), -1
                    )
                    if idx >= 0:
                        self._queue_index = idx
        self._refresh_queue_panel()
        self._status_label.setText("Shuffle on" if self._shuffle else "Shuffle off")

    # ------------------------------------------------------------- queue panel

    def _refresh_queue_panel(self):
        """Rebuild the queue sidebar list: the currently playing song is always
        the first row, followed by the upcoming songs. Songs that were already
        played are not shown (they stay in the internal queue for Previous)."""
        lst = self._queue_list
        if lst is None:
            return
        lst.blockSignals(True)
        lst.clear()
        if self._queue_marker and 0 <= self._queue_index < len(self._queue):
            sep = QListWidgetItem()
            sep.setData(QueueItemDelegate.ROLE_SEP, True)
            sep.setFlags(Qt.NoItemFlags)
            lst.addItem(sep)
        start = max(self._queue_index, 0)
        for i in range(start, len(self._queue)):
            track = self._queue[i]
            item = QListWidgetItem()
            item.setData(QueueItemDelegate.ROLE_TRACK, track)
            item.setData(QueueItemDelegate.ROLE_CURRENT, i == self._queue_index)
            item.setData(QueueItemDelegate.ROLE_INDEX, i)
            item.setToolTip(track.path)
            lst.addItem(item)
        lst.blockSignals(False)
        n = len(self._queue) - start
        self._queue_count_label.setText(human_count(n, "track", "tracks") if n else "")
        if len(self._queue) != self._last_queue_len:
            # queue grew/shrank: soft fade-in as feedback
            self._last_queue_len = len(self._queue)
            anim.fade_in(lst, 140)

    def _queue_selected_tracks(self) -> list:
        items = self._queue_list.selectedItems()
        if not items:
            return []
        return [it.data(Qt.UserRole + 1) for it in items if it.data(Qt.UserRole + 1)]

    def _on_queue_item_activated(self, item: QListWidgetItem):
        track = item.data(Qt.UserRole + 1)
        if track is None:
            return
        idx = next((i for i, t in enumerate(self._queue) if t.path == track.path), -1)
        if idx >= 0:
            self._push_history()
            self._queue_index = idx
            self._play_current()

    def _remove_selected_queue_items(self):
        rows = sorted(
            (it.data(QueueItemDelegate.ROLE_INDEX)
             for it in self._queue_list.selectedItems()
             if it.data(QueueItemDelegate.ROLE_INDEX) is not None),
            reverse=True,
        )
        if not rows:
            return
        removed = [self._queue[r] for r in rows if 0 <= r < len(self._queue)]
        current_removed = any(r == self._queue_index for r in rows)
        for r in rows:
            if 0 <= r < len(self._queue):
                del self._queue[r]
        if self._pre_shuffle is not None and removed:
            rem_ids = {id(t) for t in removed}
            self._pre_shuffle = [t for t in self._pre_shuffle if id(t) not in rem_ids]
        # if the currently playing track was removed, stop playback
        if current_removed:
            self._player.stop()
            self._playing_path = ""
            self._title_label.setText("Not playing")
            self._artist_label.setText("PMMP")
            self._art.set_track(None)
            self._seek.clear_peaks()
            self._queue_index = (
                -1 if not self._queue else min(self._queue_index, len(self._queue) - 1)
            )
            self._table.viewport().update()
        elif self._queue_index >= len(self._queue):
            self._queue_index = len(self._queue) - 1
        self._refresh_queue_panel()
        self._status_label.setText(
            human_count(len(removed), "track", "tracks") + " removed from queue"
        )

    def _clear_queue(self):
        if not self._queue:
            return
        n = len(self._queue)
        self._queue = []
        self._pre_shuffle = None
        self._queue_marker = False
        self._queue_index = -1
        self._player.stop()
        self._playing_path = ""
        self._title_label.setText("Not playing")
        self._artist_label.setText("PMMP")
        self._art.set_track(None)
        self._seek.clear_peaks()
        self._table.viewport().update()
        self._refresh_queue_panel()
        self._status_label.setText(
            human_count(n, "track", "tracks") + " removed from queue"
        )

    def _on_queue_context_menu(self, pos):
        item = self._queue_list.itemAt(pos)
        menu = QMenu(self)
        if item is None or item.data(QueueItemDelegate.ROLE_SEP):
            act_clear = menu.addAction("Clear Queue")
            chosen = menu.exec(self._queue_list.viewport().mapToGlobal(pos))
            if chosen == act_clear:
                self._clear_queue()
            return
        sel = self._queue_selected_tracks()
        clicked = item.data(Qt.UserRole + 1)
        if clicked is not None and not any(t.path == clicked.path for t in sel):
            tracks = [clicked]  # right-clicked an unselected entry
        else:
            tracks = sel or ([clicked] if clicked is not None else [])
        act_play = menu.addAction(
            "Play" if len(tracks) == 1 else f"Play {len(tracks)} Selected"
        )
        act_remove = menu.addAction(
            "Remove" if len(tracks) == 1 else f"Remove {len(tracks)} Selected"
        )
        menu.addSeparator()
        act_open = menu.addAction("Open Folder")
        act_copy = menu.addAction("Copy Path")
        menu.addSeparator()
        act_clear = menu.addAction("Clear Queue")
        chosen = menu.exec(self._queue_list.viewport().mapToGlobal(pos))
        if chosen == act_play and len(tracks) == 1:
            self._on_queue_item_activated(item)
        elif chosen == act_remove:
            self._remove_selected_queue_items()
        elif chosen == act_open and tracks:
            QDesktopServices.openUrl(QUrl.fromLocalFile(tracks[0].path))
        elif chosen == act_copy and tracks:
            from PySide6.QtWidgets import QApplication

            QApplication.clipboard().setText(tracks[0].path)
            self._status_label.setText("Path copied")
        elif chosen == act_clear:
            self._clear_queue()

    def _add_tracks_to_queue(self, tracks: list, position: str = "end"):
        """Add library tracks to the queue (context-menu add options).

        Manual adds are explicit: the queue holds exactly what the user
        added — no other songs are pulled in. `position` is "next" (right
        after the currently playing song, or at the front when nothing is
        playing) or "end" (append to the list).
        """
        if not tracks:
            return
        if position == "next":
            at = self._queue_index + 1 if 0 <= self._queue_index < len(self._queue) else 0
            self._queue[at:at] = list(tracks)
        else:
            self._queue.extend(tracks)
        self._refresh_queue_panel()
        self._play_btn.setEnabled(True)
        self._status_label.setText(
            human_count(len(tracks), "track", "tracks") + " added to queue"
        )

    def _cycle_repeat(self):
        self._repeat = (self._repeat + 1) % 3
        self._update_repeat_button()
        self._status_label.setText(
            ("Repeat off", "Repeat all", "Repeat one")[self._repeat]
        )

    def _update_repeat_button(self):
        """Render the repeat button for the current state with clear affordances:
        dim icon when off, accent-colored icon + tinted pill when active."""
        pal = style.palette()
        active = self._repeat > 0
        self._repeat_btn.setChecked(active)
        color = pal["ACCENT"] if active else pal["TEXT_DIM"]
        if self._repeat == 2:
            self._repeat_btn.setIcon(icons.repeat_one_icon(24, color))
        else:
            self._repeat_btn.setIcon(icons.repeat_icon(24, color))
        self._repeat_btn.setToolTip(("Repeat: off", "Repeat: all", "Repeat: one")[self._repeat])

    def _toggle_mute(self):
        self._audio.setMuted(not self._audio.isMuted())
        self._mute_btn.setIcon(icons.volume_icon(muted=self._audio.isMuted()))

    def _on_volume_changed(self, value: int):
        self._audio.setVolume(value / 100.0)
        if value > 0 and self._audio.isMuted():
            self._audio.setMuted(False)
            self._mute_btn.setIcon(icons.volume_icon(muted=False))

    def _on_seek_preview(self, ms: int):
        # live position label while the user drags across the waveform
        self._pos_label.setText(format_time(ms))

    def _on_seek_committed(self, ms: int):
        self._player.setPosition(ms)
        self._pos_label.setText(format_time(ms))

    # -------------------------------------------------------------- waveform

    def _load_waveform_for_current(self):
        """Kick off (or reuse) loudness-envelope extraction for the current track."""
        path = self._playing_path
        if not path:
            self._seek.clear_peaks()
            return
        if not ffmpeg_available():
            self._seek.clear_peaks()
            return
        # show cached peaks immediately if present, else compute on a thread
        from .peaks import _load_cache

        cached = _load_cache(path)
        if cached:
            self._seek.set_peaks(cached)
            return
        self._seek.clear_peaks()
        self._request_peaks(path)

    def _request_peaks(self, path: str):
        thread = QThread()
        worker = PeaksWorker(path)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.ready.connect(self._on_peaks_ready)
        worker.missing.connect(self._on_peaks_missing)
        thread.start()
        self._peaks_jobs.append((thread, worker))
        thread.finished.connect(lambda: self._remove_peaks_job(thread, worker))

    def _remove_peaks_job(self, thread, worker):
        try:
            self._peaks_jobs.remove((thread, worker))
        except ValueError:
            pass

    def _on_peaks_ready(self, path: str, peaks: list):
        # only apply if this track is still the one on screen
        if path == self._playing_path:
            self._seek.set_peaks(peaks)

    def _on_peaks_missing(self, path: str):
        if path == self._playing_path:
            self._seek.clear_peaks()

    # ---------------------------------------------------------- drag & drop

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        added = 0
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if not path:
                continue
            if os.path.isdir(path):
                if self.add_source(path, select=False):
                    added += 1
            elif os.path.splitext(path)[1].lower() in AUDIO_EXTENSIONS:
                parent = os.path.dirname(path)
                if self.add_source(parent, select=False):
                    added += 1
        if added:
            self._status_label.setText(f"Added {added} director{'y' if added == 1 else 'ies'}")

    # -------------------------------------------------------------- settings

    def _restore_settings(self):
        geo = self._settings.value("geometry")
        if geo:
            self.restoreGeometry(geo)
        vol = self._settings.value("volume", 80)
        self._volume.setValue(int(vol))
        self._audio.setVolume(int(vol) / 100.0)
        self._shuffle = bool(self._settings.value("shuffle", False))
        self._shuffle_btn.setChecked(self._shuffle)
        self._repeat = int(self._settings.value("repeat", 0))
        self._update_repeat_button()
        self._restore_theme()
        # panel layout: splitter widths, column widths, sidebar visibility
        sizes = self._settings.value("splitter_sizes")
        if sizes is not None and len(sizes) == 3:
            self._splitter.setSizes([int(s) for s in sizes])
        cols = self._settings.value("col_widths")
        if cols is not None and len(cols) == 3:
            for col, width in zip((2, 3, 4), (int(w) for w in cols)):
                self._table.setColumnWidth(col, max(40, width))
        self._sidebar.setVisible(bool(self._settings.value("show_left_sidebar", True)))
        self._right_tabs.setVisible(bool(self._settings.value("show_right_sidebar", True)))
        self._library_sort_mode = str(self._settings.value("library_sort_mode", "folders"))
        anim.set_enabled(bool(self._settings.value("animations", True)))
        widgets.set_real_art_enabled(
            bool(self._settings.value("show_real_art", True))
        )
        self._refresh_playlist_panel()
        sources = self._settings.value("sources")
        if isinstance(sources, str):
            sources = [sources] if sources else []
        for path in sources or []:
            if isinstance(path, str):
                self.add_source(path, select=False)

    # ---------------------------------------------------------------- theme

    def _restore_theme(self):
        name = self._settings.value("theme", "Midnight")
        accent = self._settings.value("accent", None)
        accent = str(accent) if accent else None
        style.set_theme(str(name), accent)
        self._apply_stylesheet()

    def _apply_stylesheet(self):
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(style.qss())
        self._refresh_icon_theme()
        # repaint custom-painted widgets so they pick up the new palette
        self._table.viewport().update()
        self._seek.update()
        self._art.update()
        self._update_repeat_button()

    def _refresh_icon_theme(self):
        """Re-render themed control icons with the active palette colors."""
        pal = style.palette()
        if hasattr(self, "_search"):
            actions = self._search.actions()
            if actions:
                actions[0].setIcon(icons.search_icon(18, pal["TEXT_DIM"]))
        if hasattr(self, "_shuffle_btn"):
            self._shuffle_btn.setIcon(icons.shuffle_icon(24, pal["TEXT"]))
            self._prev_btn.setIcon(icons.prev_icon(24, pal["TEXT"]))
            self._next_btn.setIcon(icons.next_icon(24, pal["TEXT"]))
            self._mute_btn.setIcon(icons.volume_icon(24, pal["TEXT"], muted=self._audio.isMuted()))
            self._theme_btn.setIcon(icons.theme_icon(20, pal["TEXT"]))
            self._refresh_tree_icons()

    def _refresh_tree_icons(self):
        """Re-color folder icons in the source tree (any depth)."""
        pal = style.palette()

        def walk(item):
            if item.parent() is not None:
                item.setIcon(0, icons.folder_icon(16, pal["TEXT_DIM"]))
            for i in range(item.childCount()):
                walk(item.child(i))

        for i in range(self._source_list.topLevelItemCount()):
            walk(self._source_list.topLevelItem(i))

    def _open_settings(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Settings")
        dlg.setMinimumWidth(380)
        lay = QVBoxLayout(dlg)
        lay.setSpacing(12)
        form = QFormLayout()
        form.setSpacing(8)

        # library view: folders or albums
        view_row = QHBoxLayout()
        folders_radio = QRadioButton("Folders")
        albums_radio = QRadioButton("Albums")
        folders_radio.setChecked(self._library_sort_mode == "folders")
        albums_radio.setChecked(self._library_sort_mode == "albums")
        view_row.addWidget(folders_radio)
        view_row.addWidget(albums_radio)
        view_row.addStretch(1)
        view_widget = QWidget()
        view_widget.setLayout(view_row)
        form.addRow("Library view:", view_widget)

        # theme
        theme_combo = QComboBox()
        theme_combo.addItems(list(style.THEMES.keys()))
        theme_combo.setCurrentText(style.theme_name())
        form.addRow("Theme:", theme_combo)

        # custom accent
        accent_btn = QPushButton("Custom accent…")
        accent_btn.setObjectName("GhostButton")
        accent_btn.setCursor(Qt.PointingHandCursor)
        form.addRow("Accent:", accent_btn)

        # embedded album pictures
        art_check = QCheckBox("Show album pictures embedded in audio files")
        art_check.setChecked(widgets.real_art_enabled())
        art_check.setCursor(Qt.PointingHandCursor)
        art_check.setToolTip(
            "Use artwork stored in MP3/FLAC/OGG/OPUS tags for the player bar,\n"
            "the playlist banner and the album view.\n"
            "Off = generated gradient artwork everywhere."
        )
        art_check.toggled.connect(self._set_real_art)
        form.addRow("Album art:", art_check)

        # subtle animations
        anim_check = QCheckBox("Subtle animations")
        anim_check.setChecked(anim.enabled())
        anim_check.setCursor(Qt.PointingHandCursor)
        anim_check.setToolTip(
            "Fade/slide entrances for the playlist banner, tabs and sidebars.\n"
            "Off = everything appears instantly."
        )
        anim_check.toggled.connect(self._set_animations)
        form.addRow("Motion:", anim_check)

        lay.addLayout(form)
        close_btn = QPushButton("Close")
        close_btn.setObjectName("AccentButton")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(dlg.accept)
        lay.addWidget(close_btn, alignment=Qt.AlignRight)

        folders_radio.toggled.connect(
            lambda on: on and self._set_library_sort_mode("folders")
        )
        albums_radio.toggled.connect(
            lambda on: on and self._set_library_sort_mode("albums")
        )
        theme_combo.currentTextChanged.connect(
            lambda name: name and self._set_theme(name, None)
        )
        accent_btn.clicked.connect(self._pick_custom_accent)
        anim.fade_in(dlg, 200)
        dlg.exec()

    def _set_animations(self, enabled: bool):
        anim.set_enabled(enabled)
        self._settings.setValue("animations", bool(enabled))
        self._settings.sync()
        self._status_label.setText(
            "Animations on" if enabled else "Animations off"
        )

    def _set_real_art(self, enabled: bool):
        widgets.set_real_art_enabled(enabled)
        self._settings.setValue("show_real_art", bool(enabled))
        self._settings.sync()
        self._refresh_real_art_displays()
        self._status_label.setText(
            "Embedded album pictures shown"
            if enabled
            else "Embedded album pictures hidden"
        )

    def _refresh_real_art_displays(self):
        """Re-apply the real-art setting to everything showing artwork."""
        if 0 <= self._queue_index < len(self._queue):
            self._art.set_track(self._queue[self._queue_index])
        else:
            self._art.set_track(None)
        self._update_playlist_banner()
        if self._library_sort_mode == "albums":
            self._rebuild_album_items()

    def _on_theme_menu(self):
        menu = QMenu(self)
        current = style.theme_name()
        for name in style.THEMES.keys():
            act = menu.addAction(name)
            act.setCheckable(True)
            act.setChecked(name == current and not style.custom_accent())
            act.triggered.connect(lambda _=False, n=name: self._set_theme(n, None))
        menu.addSeparator()
        act_custom = menu.addAction("Custom accent…")
        act_custom.triggered.connect(self._pick_custom_accent)
        menu.exec(self._theme_btn.mapToGlobal(self._theme_btn.rect().bottomLeft()))

    def _set_theme(self, name: str, accent):
        style.set_theme(name, accent)
        self._settings.setValue("theme", name)
        if accent:
            self._settings.setValue("accent", accent)
        else:
            self._settings.setValue("accent", "")
        self._settings.sync()
        self._apply_stylesheet()
        self._status_label.setText(f"Theme: {name}")

    def _pick_custom_accent(self):
        start = QColor(style.palette()["ACCENT"])
        color = QColorDialog.getColor(start, self, "Choose accent color")
        if color.isValid():
            self._set_theme(style.theme_name(), color.name())

    def closeEvent(self, event):
        import os

        if os.environ.get("PMMP_DEBUG"):
            print("closeEvent: jobs=", len(self._scan_jobs), flush=True)
        self._settings.setValue("geometry", self.saveGeometry())
        self._settings.setValue("volume", self._volume.value())
        self._settings.setValue("shuffle", self._shuffle)
        self._settings.setValue("repeat", self._repeat)
        self._settings.setValue("splitter_sizes", self._splitter.sizes())
        self._settings.setValue(
            "col_widths", [self._table.columnWidth(c) for c in (2, 3, 4)]
        )
        self._settings.setValue(
            "sources", [p for p in self._sources.keys()]
        )
        self._settings.sync()
        self._player.stop()
        jobs = list(self._scan_jobs)
        for _thread, worker in jobs:
            worker.cancel()
        for _thread, worker in jobs:
            if os.environ.get("PMMP_DEBUG"):
                print("wait: isRunning=", _thread.isRunning(), flush=True)
            _thread.wait(3000)
            if os.environ.get("PMMP_DEBUG"):
                print("wait done: isRunning=", _thread.isRunning(), flush=True)
        super().closeEvent(event)
