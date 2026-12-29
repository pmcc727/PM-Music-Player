"""Round-6 tests: playlist-open bug fix, playlist banner, remove-from-playlist,
embedded album art + settings toggle.

Covers:
- empty playlists no longer leak the whole library into the table
- opening a playlist clears a stale search and shows a header banner
- 'Remove from Playlist' via the ⋮ block and the right-click menu
- embedded cover art extraction (MP3/FLAC/OPUS) + settings toggle
"""
import os
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PMMP_PLAYLIST_FILE"] = "/tmp/opencode/playlists_fix_test.json"
if os.path.exists(os.environ["PMMP_PLAYLIST_FILE"]):
    os.remove(os.environ["PMMP_PLAYLIST_FILE"])
sys.path.insert(0, "/root/PM-Music")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_fixtures

make_fixtures.build_all()

from PySide6.QtCore import QSettings, Qt, QPoint, QTimer

QSettings("PMMP", "PM-Music-Player").clear()

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)
app.setStyle("Fusion")

from pmmp import style, widgets

app.setStyleSheet(style.qss())

from pmmp.model import TrackTableModel
from pmmp.scanner import embedded_art
from pmmp.window import MainWindow

win = MainWindow()
win.resize(1120, 720)
win.show()
win.add_source("/tmp/opencode/testlib", select=False)

results = []


def check(name, cond):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name, flush=True)


# ---- instance-level seams (same pattern as dots_test) ----
captured_menus = []
_real_row_actions_menu = win._row_actions_menu


def spy_row_actions_menu(tracks):
    menu = _real_row_actions_menu(tracks)
    menu.exec = lambda *a, **k: None  # no nested event loop in tests
    captured_menus.append(menu)
    return menu


win._row_actions_menu = spy_row_actions_menu
confirm_answer = {"value": False}
win._confirm_files_deleted = lambda n: confirm_answer["value"]


def dots_menu_for_row(row):
    captured_menus.clear()
    idx = win._model.index(row, TrackTableModel.DOTS_COL)
    rect = win._table.visualRect(idx)
    QTest.mouseClick(
        win._table.viewport(), Qt.LeftButton,
        pos=QPoint(rect.center().x(), rect.center().y()),
    )
    app.processEvents()
    return captured_menus[-1] if captured_menus else None


def menu_texts(menu):
    return [a.text() for a in menu.actions() if not a.isSeparator()] if menu else []


def trigger_action(menu, text):
    if menu is None:
        return False
    for act in menu.actions():
        if act.text() == text:
            act.trigger()
            return True
    return False


def find_track_row(needle):
    m = win._model
    for r in range(m.rowCount()):
        t = m.track_at(r)
        if t is not None and needle in t.display_title:
            return r
    return -1


def select_playlist(name):
    """Click a playlist in the right-sidebar list, as the user would."""
    for i in range(win._playlist_list.count()):
        it = win._playlist_list.item(i)
        if it.data(Qt.UserRole) == name:
            win._playlist_list.setCurrentItem(it)
            app.processEvents()
            return True
    return False


def phase_sync():
    m = win._model
    total = len(m.tracks())
    check("fixture library scanned", total > 0)

    # --- the bug: an EMPTY playlist used to show the whole library ---
    win._playlist_store.create("EmptyOnes")
    win._refresh_playlist_panel()
    check("empty playlist selected", select_playlist("EmptyOnes"))
    check("empty playlist shows zero tracks (bug fix)",
          len(m.visible_tracks()) == 0)
    check("empty-state text names the playlist",
          "EmptyOnes" in win._empty_label.text())
    check("banner visible for the open playlist",
          win._playlist_banner.isVisible()
          and win._banner_title.text() == "EmptyOnes")
    check("banner sub-count is zero",
          win._banner_sub.text().startswith("0"))

    # --- a playlist with tracks opens with exactly those tracks ---
    win._playlist_store.create("FixTest")
    win._refresh_playlist_panel()
    # leave the empty playlist view first so track rows are findable again
    win._playlist_list.clearSelection()
    app.processEvents()
    r1 = find_track_row("track1")
    r2 = find_track_row("track2")
    check("fixture rows findable with no playlist open", r1 >= 0 and r2 >= 0)
    win._add_table_tracks_to_playlist("FixTest", r1)
    win._add_table_tracks_to_playlist("FixTest", r2)
    win._refresh_playlist_panel()
    check("filled playlist selected", select_playlist("FixTest"))
    shown = {t.display_title for t in m.visible_tracks()}
    check("playlist shows exactly its tracks", shown == {"track1", "track2"})
    check("banner title follows the selection",
          win._banner_title.text() == "FixTest")
    check("banner sub-count counts the tracks",
          win._banner_sub.text().startswith("2"))

    # --- opening a playlist clears a stale search ---
    win._search.setText("zzz-no-match")
    app.processEvents()
    check("stale search hides everything", len(m.visible_tracks()) == 0)
    select_playlist("EmptyOnes")  # switch away...
    select_playlist("FixTest")    # ...and back: search must be cleared
    check("opening a playlist clears the search",
          win._search.text() == "" and len(m.visible_tracks()) == 2)

    # --- search still works *within* an open playlist ---
    win._search.setText("track1")
    app.processEvents()
    check("search filters within the playlist",
          {t.display_title for t in m.visible_tracks()} == {"track1"})
    win._search.clear()
    app.processEvents()

    # --- banner artwork: real embedded art when enabled, gradient when off ---
    check("banner art shows real picture when enabled",
          widgets.real_art_enabled() and win._banner_art._pm is not None)
    widgets.set_real_art_enabled(False)
    win._update_playlist_banner()
    check("banner art falls back to gradient when disabled",
          win._banner_art._pm is None)
    widgets.set_real_art_enabled(True)
    win._update_playlist_banner()

    # --- remove-from-playlist via the ⋮ block ---
    win._playlist_list.clearSelection()
    app.processEvents()
    texts = menu_texts(dots_menu_for_row(find_track_row("track1")))
    check("no remove action while no playlist is open",
          not any(t.startswith("Remove from Playlist") for t in texts))
    check("playlist reopened for the remove test", select_playlist("FixTest"))
    texts = menu_texts(dots_menu_for_row(find_track_row("track1")))
    check("⋮ block offers Remove while a playlist is open",
          any(t.startswith("Remove from Playlist") for t in texts))
    menu = dots_menu_for_row(find_track_row("track1"))
    trigger_action(menu, "Remove from Playlist 'FixTest'")
    app.processEvents()
    check("removed track left the playlist store",
          len(win._playlist_store.identities("FixTest")) == 1)
    check("removed track left the open table",
          {t.display_title for t in m.visible_tracks()} == {"track2"})
    check("banner count follows the removal",
          win._banner_sub.text().startswith("1"))

    # --- right-click context menu also offers it (and no longer crashes) ---
    row = find_track_row("track2")
    rect = win._table.visualRect(m.index(row, 1))
    captured_ctx = {}

    def closer():
        w = QApplication.activePopupWidget()
        captured_ctx["menu"] = w
        if w is not None:
            w.close()

    QTimer.singleShot(150, closer)
    raised = None
    try:
        win._on_table_context_menu(
            QPoint(rect.center().x(), rect.center().y())
        )
    except Exception as exc:  # noqa: BLE001
        raised = exc
    check("right-click with playlist open raises no error", raised is None)
    texts = menu_texts(captured_ctx.get("menu"))
    check("right-click menu offers Remove from Playlist",
          any(t.startswith("Remove from Playlist") for t in texts))

    # --- deleting the open playlist restores the full table ---
    win._delete_playlist("FixTest")
    app.processEvents()
    check("deleting the open playlist restores the table",
          win._active_playlist == "" and len(m.visible_tracks()) == total)
    check("deleting the open playlist hides the banner",
          not win._playlist_banner.isVisible())

    # --- embedded art extraction across formats ---
    check("mp3 cover art extracted",
          (embedded_art("/tmp/opencode/testlib/alpha/albumA/track1.mp3") or b"")
          .startswith(b"\x89PNG"))
    check("flac cover art extracted",
          (embedded_art("/tmp/opencode/testlib/beta/singles/single.flac") or b"")
          .startswith(b"\x89PNG"))
    check("opus cover art extracted",
          (embedded_art("/tmp/opencode/testlib/flat/opus_track.opus") or b"")
          .startswith(b"\x89PNG"))
    check("wav has no cover art",
          embedded_art("/tmp/opencode/testlib/flat/wave.wav") is None)
    check("untagged mp3 has no cover art",
          embedded_art("/tmp/opencode/testlib/alpha/albumA/track2.mp3") is None)

    # --- player-bar art honours the setting ---
    t1 = m.track_at(find_track_row("track1"))
    win._art.set_track(t1)
    check("player bar shows real art when enabled",
          widgets.real_art_enabled() and win._art._pm is not None)
    widgets.set_real_art_enabled(False)
    win._art.set_track(t1)
    check("player bar falls back when disabled", win._art._pm is None)

    # --- settings toggle persists ---
    win._set_real_art(False)
    check("toggle off persists",
          widgets.real_art_enabled() is False
          and QSettings("PMMP", "PM-Music-Player").value("show_real_art") is False)
    win._set_real_art(True)
    check("toggle on persists",
          widgets.real_art_enabled() is True
          and QSettings("PMMP", "PM-Music-Player").value("show_real_art") is True)
    win._art.set_track(t1)
    check("player bar art restored after re-enabling",
          win._art._pm is not None)

    # --- album view uses real cover icons when enabled ---
    icon_calls = []
    _real_icon_from_art = widgets.icon_from_art

    def spy_icon(data):
        icon = _real_icon_from_art(data)
        icon_calls.append(icon is not None)
        return icon

    widgets.icon_from_art = spy_icon
    win._set_library_sort_mode("albums")
    app.processEvents()
    widgets.icon_from_art = _real_icon_from_art
    check("album view asks for embedded art per album",
          any(icon_calls))
    win._set_library_sort_mode("folders")
    app.processEvents()

    finish()


def finish():
    passed = sum(1 for _, ok in results if ok)
    print(f"\n=== {passed}/{len(results)} checks passed ===", flush=True)
    win._player.stop()
    for _t, w in list(win._scan_jobs):
        w.cancel()
    for _t, _w in list(win._scan_jobs):
        _t.wait(3000)
    for _t, _w in list(win._peaks_jobs):
        _t.wait(3000)
    app.quit()


QTimer.singleShot(1500, phase_sync)
QTimer.singleShot(9000, finish)
app.exec()
sys.exit(0 if all(ok for _, ok in results) else 1)
