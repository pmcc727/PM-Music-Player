"""Test the new features: queue panel, history-prev, shuffle order, dedupe,
volume click-to-set, sidebar toggles, sort menu, Midnight default."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, "/root/PM-Music")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_fixtures
make_fixtures.build_all()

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

win = MainWindow()
win.resize(1120, 720)
win.show()
win.add_source("/tmp/opencode/testlib", select=False)

results = []
def check(name, cond):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name, flush=True)

def phase_scan():
    # --- item 6: Midnight is the default theme ---
    check("default theme is Midnight", style.theme_name() == "Midnight")
    check("midnight accent active", style.palette()["ACCENT"] == "#3b82f6")
    style.set_theme("Violet")  # back for the rest of the run

    m = win._model
    check("7 tracks scanned", len(m.tracks()) == 7)

    # --- item 7: overlapping sources no longer double counts ---
    ok = win.add_source("/tmp/opencode/testlib/alpha/albumA", select=False)
    check("overlapping source rejected", ok is False)
    ok2 = win.add_source("/tmp/opencode/testlib", select=False)
    check("duplicate source rejected", ok2 is False)
    check("no doubled tracks", len(m.tracks()) == 7)
    check("unique paths", len({os.path.realpath(t.path) for t in m.tracks()}) == 7)

    # --- item 2/4: recursive folder filter via tree node ---
    src = win._source_list.topLevelItem(0)
    alpha = next(src.child(i) for i in range(src.childCount())
                 if src.child(i).text(0) == "alpha")
    # --- item 1: generous arrow click block (branch zone toggles expansion) ---
    src.setExpanded(True)
    app.processEvents()
    before = alpha.isExpanded()
    vr = win._source_list.visualItemRect(alpha)
    QTest.mouseClick(win._source_list.viewport(), Qt.LeftButton,
                     pos=QPoint(12, vr.center().y()))
    app.processEvents()
    check("branch-zone click toggles expansion", alpha.isExpanded() != before)
    m.set_folder_filter("/tmp/opencode/testlib/alpha")
    titles = sorted(t.display_title for t in m.visible_tracks())
    check("recursive folder filter (alpha -> 3)", titles == ["ballad", "track1", "track2"])
    m.set_folder_filter("")

    # --- item 8: queue panel ---
    first = m.track_at(win._first_track_row())
    win._play_view_row(win._first_track_row())
    app.processEvents()
    check("queue filled on play", len(win._queue) == 7)
    check("queue panel mirrors queue", win._queue_list.count() == len(win._queue))
    check("queue count label set", win._queue_count_label.text() != "")

    # add to queue (append) and add-as-next (insert after the current song)
    wave = next(t for t in m.tracks() if t.display_title == "wave")
    win._add_tracks_to_queue([wave], position="end")
    check("append adds to end", win._queue[-1].display_title == "wave")
    win._add_tracks_to_queue([wave], position="next")
    check("add as next inserts after current",
          win._queue[win._queue_index + 1].display_title == "wave")
    check("playing index unaffected by next-add",
          win._queue[win._queue_index].display_title == first.display_title)
    check("panel shows current+upcoming only",
          win._queue_list.count() == len(win._queue) - win._queue_index)

    # remove selected queue items
    item = next(win._queue_list.item(i) for i in range(win._queue_list.count())
                if win._queue_list.item(i).data(Qt.UserRole + 1).display_title == "wave")
    item.setSelected(True)
    win._remove_selected_queue_items()
    check("remove shrinks queue", len(win._queue) == 8)
    check("remove updates panel", win._queue_list.count() == 8)

    # --- item 9: previous follows playback history ---
    # queue order here is the default display order; play from the first track
    win._queue_index = next(i for i, t in enumerate(win._queue)
                            if t.path == first.path)
    titles = [t.display_title for t in win._queue]
    seq = []
    win._on_next(); seq.append(win._queue[win._queue_index].display_title)
    win._on_next(); seq.append(win._queue[win._queue_index].display_title)
    win._on_previous(); seq.append(win._queue[win._queue_index].display_title)
    win._on_previous(); seq.append(win._queue[win._queue_index].display_title)
    expected = [titles[1], titles[2], titles[1], titles[0]]
    check(f"history prev walks back {seq}", seq == expected)
    check("prev returns to previously played track",
          win._queue[win._queue_index].display_title == first.display_title)

    # --- shuffle keeps the same tracks, restores order on toggle-off ---
    linear = [t.path for t in win._queue]
    win._shuffle_btn.setChecked(True)
    win._toggle_shuffle()
    check("shuffle keeps same tracks",
          sorted(t.path for t in win._queue) == sorted(linear))
    check("shuffle keeps current playing", win._playing_path in linear)
    check("shuffle panel synced",
          win._queue_list.count() == len(win._queue) - max(win._queue_index, 0))
    win._shuffle_btn.setChecked(False)
    win._toggle_shuffle()
    check("shuffle-off restores order", [t.path for t in win._queue] == linear)

    # --- item 5: queue runs out + repeat all -> fresh auto queue, marked ---
    win._clear_queue()
    check("clear empties queue", len(win._queue) == 0)
    win._add_tracks_to_queue([first], position="end")
    check("manual add pulls in nothing else", len(win._queue) == 1)
    win._repeat = 1
    win._queue_index = 0
    win._on_next()  # last track finished -> repeat-all builds a new queue
    check("auto queue = on-screen tracks in order",
          [t.path for t in win._queue] == [t.path for t in m.visible_tracks()])
    check("auto queue flagged", win._queue_marker)
    check("separator row marks new queue",
          win._queue_list.count() == len(win._queue) + 1
          and bool(win._queue_list.item(0).data(QueueItemDelegate.ROLE_SEP)))
    win._repeat = 0

    # --- auto queue respects the active folder filter (not the whole lib) ---
    win._model.set_folder_filter("/tmp/opencode/testlib/alpha/albumA")
    win._clear_queue()
    win._add_tracks_to_queue([first], position="end")
    win._repeat = 1
    win._queue_index = 0
    win._on_next()
    win._repeat = 0
    check("auto queue follows the folder filter",
          {t.path for t in win._queue} ==
          {"/tmp/opencode/testlib/alpha/albumA/track1.mp3",
           "/tmp/opencode/testlib/alpha/albumA/track2.mp3"})
    win._model.set_folder_filter("")
    win._clear_queue()

    # --- item 3: volume click-to-set ---
    QTest.mouseClick(win._volume, Qt.LeftButton,
                     pos=QPoint(int(win._volume.width() * 0.75),
                                win._volume.height() // 2))
    app.processEvents()
    check(f"volume click sets value ({win._volume.value()})",
          65 <= win._volume.value() <= 85)

    # --- item 10: sidebar toggles ---
    win._toggle_left_sidebar()
    check("left sidebar hidden", not win._sidebar.isVisible())
    win._toggle_left_sidebar()
    check("left sidebar shown", win._sidebar.isVisible())
    win._toggle_right_sidebar()
    check("queue sidebar hidden", not win._queue_panel.isVisible())
    win._toggle_right_sidebar()
    check("queue sidebar shown", win._queue_panel.isVisible())

    # --- item 4: sort menu ---
    win._sort_by_menu(2)  # artist
    check("sort menu sets column", win._model.sortColumn() == 2)
    win._set_order(True)
    check("sort menu descending", win._model.sortOrder() == Qt.DescendingOrder)
    win._sort_by_menu(-1)
    check("sort menu reset", win._model.sortColumn() == -1)

    # --- item 5: long titles elide, full text on tooltip ---
    long_title = "Very Long Song Title " * 20
    win._title_label.setText(long_title)
    app.processEvents()
    check("title elides", len(win._title_label.text()) < len(long_title))
    check("tooltip keeps full title", win._title_label.toolTip() == long_title)

    # --- clear queue ---
    win._clear_queue()
    check("clear queue empties", len(win._queue) == 0)
    check("clear queue panel", win._queue_list.count() == 0)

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

QTimer.singleShot(1500, phase_scan)
QTimer.singleShot(9000, finish)
app.exec()
sys.exit(0 if all(ok for _, ok in results) else 1)
