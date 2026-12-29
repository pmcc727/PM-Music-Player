"""Interaction test: click-to-seek, folder filter, search, sort, themes."""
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

win = MainWindow()
win.resize(1120, 720)
win.show()
win.add_source("/tmp/opencode/testlib", select=False)

results = []
def check(name, cond):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name, flush=True)

def phase2():
    m = win._model
    # --- folder filter via sidebar tree (real mouse clicks) ---
    src = win._source_list.topLevelItem(0)
    alpha = None
    for i in range(src.childCount()):
        if src.child(i).text(0) == "alpha":
            alpha = src.child(i)
    check("alpha node found", alpha is not None)
    child = None
    for i in range(alpha.childCount() if alpha else 0):
        if alpha.child(i).text(0) == "albumA":
            child = alpha.child(i)
    check("albumA child found", child is not None)
    src.setExpanded(True)
    if alpha is not None:
        alpha.setExpanded(True)
    app.processEvents()
    vr = win._source_list.visualItemRect(child)
    pt = QPoint(vr.center().x(), vr.center().y())
    QTest.mouseClick(win._source_list.viewport(), Qt.LeftButton, pos=pt)
    app.processEvents()
    titles = sorted(t.display_title for t in m.visible_tracks())
    check("folder filter shows only albumA", titles == ["track1", "track2"])
    # click the same entry again -> toggles off
    QTest.mouseClick(win._source_list.viewport(), Qt.LeftButton, pos=pt)
    app.processEvents()
    check("folder toggle clears filter", len(m.visible_tracks()) == 7)

    # --- search ---
    win._search.setText("ballad")
    app.processEvents()
    check("search filters to 1", len(m.visible_tracks()) == 1)
    win._search.setText("")
    app.processEvents()
    check("search cleared", len(m.visible_tracks()) == 7)

    # --- sort by title keeps folder grouping ---
    win._on_header_clicked(1)
    app.processEvents()
    kinds = [m.row_kind(r) for r in range(m.rowCount())]
    check("sorting keeps separators", kinds.count("folder") == 4)
    win._on_header_clicked(1)  # descending
    app.processEvents()
    check("descending sort ok", m.rowCount() > 0)
    win._on_header_clicked(1)  # back to ascending-ish state
    app.processEvents()

    # start playback so the seek bar has a duration to work with
    win._play_view_row(win._first_track_row())

def phase3():
    # --- click-to-seek on the waveform ---
    dur = win._player.duration()
    check("duration known", dur > 0)
    w = win._seek
    rect = w.rect()
    # click at ~70% width
    QTest.mouseClick(w, Qt.LeftButton, pos=QPoint(int(rect.width() * 0.7), rect.height() // 2))
    app.processEvents()
    pos = win._player.position()
    check(f"click-to-seek lands near 70% (pos={pos}, dur={dur})", abs(pos - dur * 0.7) < 700)

    # drag across the waveform
    QTest.mousePress(w, Qt.LeftButton, pos=QPoint(10, rect.height() // 2))
    QTest.mouseMove(w, QPoint(int(rect.width() * 0.3), rect.height() // 2))
    QTest.mouseRelease(w, Qt.LeftButton, pos=QPoint(int(rect.width() * 0.3), rect.height() // 2))
    app.processEvents()
    pos = win._player.position()
    check(f"drag-seek lands near 30% (pos={pos})", abs(pos - dur * 0.3) < 700)

    # --- repeat button states ---
    win._repeat = 0
    win._update_repeat_button()
    win._repeat = 1
    win._update_repeat_button()
    check("repeat all checked", win._repeat_btn.isChecked())
    win._player_bar.grab().save("/tmp/opencode/repeat_all.png")
    win._repeat = 2
    win._update_repeat_button()
    check("repeat one checked", win._repeat_btn.isChecked())
    win._player_bar.grab().save("/tmp/opencode/repeat_one.png")
    win._repeat = 0
    win._update_repeat_button()
    check("repeat off unchecked", not win._repeat_btn.isChecked())

    # --- light theme screenshot ---
    style.set_theme("Light")
    win._apply_stylesheet()
    win.grab().save("/tmp/opencode/theme_light.png")
    style.set_theme("Sunset")
    win._apply_stylesheet()
    win.grab().save("/tmp/opencode/theme_sunset.png")
    style.set_theme("Violet")
    win._apply_stylesheet()

    finish()

def finish():
    passed = sum(1 for _, ok in results if ok)
    print(f"\n=== {passed}/{len(results)} checks passed ===", flush=True)
    win._player.stop()
    for _t, wk in list(win._scan_jobs):
        wk.cancel()
    for _t, _wk in list(win._scan_jobs):
        _t.wait(3000)
    for _t, _wk in list(win._peaks_jobs):
        _t.wait(3000)
    app.quit()

QTimer.singleShot(1200, phase2)
QTimer.singleShot(2600, phase3)
QTimer.singleShot(8000, finish)
app.exec()
sys.exit(0 if all(ok for _, ok in results) else 1)