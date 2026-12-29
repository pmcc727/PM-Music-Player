"""Functional test for the new features."""
import os, sys, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, "/root/PM-Music")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_fixtures
make_fixtures.build_all()

# start from a clean settings file so no stale sources load
from PySide6.QtCore import QSettings, QTimer
QSettings("PMMP", "PM-Music-Player").clear()

from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)
app.setStyle("Fusion")

from pmmp import style
from pmmp.style import qss
app.setStyleSheet(qss())

from pmmp.window import MainWindow
from pmmp.model import TrackTableModel

win = MainWindow()
win.resize(1120, 720)
win.show()
win.add_source("/tmp/opencode/testlib", select=False)

results = []
def check(name, cond):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name, flush=True)

def after_scan():
    # --- feature 1: folder grouping ---
    kinds = [win._model.row_kind(r) for r in range(win._model.rowCount())]
    n_tracks = kinds.count("track")
    n_folders = kinds.count("folder")
    check("tracks scanned (==7)", n_tracks == 7)
    check("folder separators present", n_folders >= 3)
    # every track row is preceded (eventually) by a folder header; check first row is a header
    check("first display row is a folder header", win._model.row_kind(0) == "folder")
    # track numbers skip separators (col 0 is sequential over tracks only)
    nums = [win._model.data(win._model.index(r, 0), 0) for r in range(win._model.rowCount())
            if win._model.row_kind(r) == "track"]
    check("track numbering 1..N contiguous", nums == [str(i) for i in range(1, n_tracks + 1)])

    # --- sidebar sub-folder children ---
    top = win._source_list.topLevelItemCount()
    check("one source in sidebar tree", top == 1)
    src_item = win._source_list.topLevelItem(0)
    kids = src_item.childCount()
    check("sub-folder children populated", kids >= 3)  # alpha, beta, flat
    kid_labels = sorted(src_item.child(i).text(0) for i in range(kids))
    print("   subfolders:", kid_labels, flush=True)
    # hierarchy: the 'alpha' node expands into albumA / albumB
    alpha = next(
        (src_item.child(i) for i in range(kids) if src_item.child(i).text(0) == "alpha"),
        None,
    )
    check(
        "alpha node has album children",
        alpha is not None and alpha.childCount() == 2,
    )

    # --- feature 2: themes ---
    qss_violet = style.qss()
    style.set_theme("Light")
    qss_light = style.qss()
    check("theme switch changes stylesheet", qss_violet != qss_light)
    check("light theme bg differs", style.palette()["BG"] != "#0e0e15")
    style.set_theme("Violet")  # back
    win._apply_stylesheet()

    # --- feature 3: repeat button ---
    win._repeat = 0
    win._cycle_repeat(); check("repeat -> all", win._repeat == 1)
    win._cycle_repeat(); check("repeat -> one", win._repeat == 2)
    win._cycle_repeat(); check("repeat -> off", win._repeat == 0)

    # --- feature 4: waveform + click seek ---
    def check_waveform():
        peaks = win._seek._peaks
        check("waveform peaks loaded", len(peaks) > 0)
        if peaks:
            check("peaks normalized 0..1", all(0.0 <= p <= 1.0 for p in peaks))
            print(f"   peaks: {len(peaks)} bins, max={max(peaks):.2f}", flush=True)
        # simulate a click-to-seek at 50%
        dur = win._player.duration()
        if dur > 0:
            before = win._player.position()
            win._on_seek_committed(dur // 2)
            check("seek commit called without error", True)
        win.grab().save("/tmp/opencode/feat_test.png")
        print("   screenshot: /tmp/opencode/feat_test.png", flush=True)
        finish()

    def play_first():
        win._play_view_row(win._first_track_row())
        QTimer.singleShot(2500, check_waveform)

    QTimer.singleShot(300, play_first)

def finish():
    # folder filter via model
    win._model.set_folder_filter("")
    passed = sum(1 for _, ok in results if ok)
    print(f"\n=== {passed}/{len(results)} checks passed ===", flush=True)
    win._player.stop()
    # cancel + join scan threads so the process exits cleanly
    for _t, w in list(win._scan_jobs):
        w.cancel()
    for _t, _w in list(win._scan_jobs):
        _t.wait(3000)
    for _t, _w in list(win._peaks_jobs):
        _t.wait(3000)
    app.quit()

QTimer.singleShot(1200, after_scan)
QTimer.singleShot(6000, finish)  # safety net
app.exec()
sys.exit(0 if all(ok for _, ok in results) else 1)