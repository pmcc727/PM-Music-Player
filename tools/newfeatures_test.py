"""Tests for the new features:
1. queue panel shows current+upcoming only (played songs disappear)
2. "add as next" insert position
3. album library view (tags; untagged -> "No Album"; persisted setting)
4. virtual playlists matched by metadata (survive file moves)
"""
import glob
import os
import shutil
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, "/root/PM-Music")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_fixtures

make_fixtures.build_all()

# keep test playlists out of the user's real config
os.environ["PMMP_PLAYLIST_FILE"] = "/tmp/opencode/playlists_test.json"
if os.path.exists(os.environ["PMMP_PLAYLIST_FILE"]):
    os.remove(os.environ["PMMP_PLAYLIST_FILE"])

from PySide6.QtCore import QSettings, Qt, QPoint, QTimer

QSettings("PMMP", "PM-Music-Player").clear()

from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest

app = QApplication(sys.argv)
app.setStyle("Fusion")

from pmmp import style

app.setStyleSheet(style.qss())

from pmmp.window import MainWindow
from pmmp.widgets import QueueItemDelegate
from pmmp.scanner import track_identity

win = MainWindow()
win.resize(1120, 720)
win.show()
win.add_source("/tmp/opencode/testlib", select=False)

results = []


def check(name, cond):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name, flush=True)


def phase_sync():
    m = win._model
    check("7 tracks scanned", len(m.tracks()) == 7)

    # --- 1/2. queue: current on top, past songs disappear, add-as-next ---
    first_row = win._first_track_row()
    first = m.track_at(first_row)
    win._play_view_row(first_row)
    app.processEvents()
    check("queue filled", len(win._queue) == 7)
    check("panel first row is the playing track",
          win._queue_list.count() == 7
          and bool(win._queue_list.item(0).data(QueueItemDelegate.ROLE_CURRENT)))
    check("panel rows map to queue from current on",
          win._queue_list.count() == len(win._queue) - win._queue_index)

    wave = next(t for t in m.tracks() if t.display_title == "wave")
    win._add_tracks_to_queue([wave], position="next")
    check("as-next inserts right after current",
          win._queue[win._queue_index + 1].display_title == "wave")
    check("current still on top after add",
          bool(win._queue_list.item(0).data(QueueItemDelegate.ROLE_CURRENT)))

    win._on_next()  # advance to the wave track
    app.processEvents()
    check("next advances to the added track",
          win._queue[win._queue_index].display_title == "wave")
    panel_titles = [
        win._queue_list.item(i).data(Qt.UserRole + 1).display_title
        for i in range(win._queue_list.count())
    ]
    check("played song disappeared from panel",
          first.display_title not in panel_titles)
    check("panel top is the current song",
          bool(win._queue_list.item(0).data(QueueItemDelegate.ROLE_CURRENT)))
    check("panel shows exactly current+upcoming",
          win._queue_list.count() == len(win._queue) - win._queue_index)

    # --- 3. album view mode ---
    check("default mode is folders", win._library_sort_mode == "folders")
    win._set_library_sort_mode("albums")
    app.processEvents()
    check("mode switched", win._library_sort_mode == "albums")
    check("setting persisted",
          win._settings.value("library_sort_mode") == "albums")
    albums = [win._source_list.topLevelItem(i).text(0)
              for i in range(win._source_list.topLevelItemCount())]
    check("album entries replace folder tree",
          any(a.startswith("No Album") for a in albums))
    no_album = next(
        (win._source_list.topLevelItem(i)
         for i in range(win._source_list.topLevelItemCount())
         if win._source_list.topLevelItem(i).text(0).startswith("No Album")),
        None,
    )
    check("No Album groups the untagged tracks",
          no_album is not None and "7" in no_album.text(0))
    # click the album -> table filters to it
    win._source_list.setCurrentItem(no_album)
    app.processEvents()
    check("album click filters table",
          win._model_album_filter == "No Album"
          and len(m.visible_tracks()) == 7)
    # re-clicking the current entry clears the filter (reclicked path)
    vr = win._source_list.visualItemRect(no_album)
    QTest.mouseClick(win._source_list.viewport(), Qt.LeftButton,
                     pos=QPoint(vr.center().x(), vr.center().y()))
    app.processEvents()
    check("re-click clears album filter", win._model_album_filter == "")
    # back to folders: source entries return
    win._set_library_sort_mode("folders")
    app.processEvents()
    check("folder mode restores source entries",
          win._source_list.topLevelItemCount() == 1)
    src = win._source_list.topLevelItem(0)
    check("folder children restored", src.childCount() >= 1)

    # --- 4. playlists: create, add, resolve ---
    store = win._playlist_store
    check("playlist created", store.create("Faves"))
    check("duplicate name refused", not store.create("Faves"))
    win._refresh_playlist_panel()
    check("playlist panel lists it", win._playlist_list.count() == 1)
    item = win._playlist_list.item(0)
    check("playlist row has name + count + art",
          item.text().startswith("Faves") and not item.icon().isNull())
    # add a few tracks through the window API
    for row in (win._first_track_row(), win._first_track_row() + 1):
        win._add_table_tracks_to_playlist("Faves", row)
    app.processEvents()
    win._refresh_playlist_panel()
    item = win._playlist_list.item(0)
    check("playlist count updated", "·" in item.text())
    idents = store.identities("Faves")
    check("identities stored", len(idents) >= 1)
    check("identities resolve against the library",
          len(m.tracks_for_identities(idents)) >= len(idents))
    # selecting the playlist filters the table to its tracks
    win._playlist_list.setCurrentItem(item)
    app.processEvents()
    check("playlist selection filters table", win._active_playlist == "Faves")
    win._playlist_list.clearSelection()
    app.processEvents()
    check("clearing selection restores table", win._active_playlist == "")

    # --- move test setup: relocate albumA, rescan under a new source ---
    src_dir = "/tmp/opencode/testlib/alpha/albumA"
    dst_dir = "/tmp/opencode/movedlib/albumA"
    if os.path.isdir(src_dir):
        moved = sorted(glob.glob(os.path.join(src_dir, "*")))
        os.makedirs(dst_dir, exist_ok=True)
        for p in moved:
            shutil.move(p, os.path.join(dst_dir, os.path.basename(p)))
        # playlist identities recorded BEFORE the move must survive it
        win._playlist_store.create("Moves")
        idents = [track_identity(t) for t in m.tracks()
                  if os.path.dirname(os.path.normpath(t.path)) == os.path.normpath(src_dir)]
        win._playlist_store.add_identities("Moves", idents)
        before = len(win._playlist_store.identities("Moves"))
        check("Moves playlist recorded pre-move tracks", before >= 1)
        win.add_source("/tmp/opencode/movedlib", select=False)

    finish()


def phase_after_move():
    m = win._model
    store = win._playlist_store
    idents = store.identities("Moves")
    check("moved tracks re-found by metadata",
          len(idents) >= 1 and len(m.tracks_for_identities(idents)) >= len(idents))
    # the moved files are now in the library under new paths
    moved_paths = [t.path for t in m.tracks() if "/movedlib/" in t.path.replace(os.sep, "/")]
    check("moved tracks present under new paths", len(moved_paths) >= 1)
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
QTimer.singleShot(5000, phase_after_move)
QTimer.singleShot(9000, finish)
app.exec()
sys.exit(0 if all(ok for _, ok in results) else 1)
