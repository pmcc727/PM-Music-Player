"""Round-7 tests: subtle animations (entrance-only), global kill switch."""
import os
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PMMP_PLAYLIST_FILE"] = "/tmp/opencode/playlists_anim_test.json"
if os.path.exists(os.environ["PMMP_PLAYLIST_FILE"]):
    os.remove(os.environ["PMMP_PLAYLIST_FILE"])
sys.path.insert(0, "/root/PM-Music")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_fixtures

make_fixtures.build_all()

from PySide6.QtCore import QSettings, QTimer

QSettings("PMMP", "PM-Music-Player").clear()

from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)
app.setStyle("Fusion")

from pmmp import anim, style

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


def phase_sync():
    check("animations enabled by default", anim.enabled())

    # --- banner slides open when a playlist is selected ---
    win._playlist_store.create("AnimFaves")
    win._refresh_playlist_panel()
    for i in range(win._playlist_list.count()):
        it = win._playlist_list.item(i)
        if it.data(0x0100) == "AnimFaves":
            win._playlist_list.setCurrentItem(it)
            break
    app.processEvents()
    cap = win._playlist_banner.maximumHeight()
    check("banner slide-in capped during animation", cap < 16777215)
    check("banner visible while opening", win._playlist_banner.isVisible())

    def after():
        check("banner height released after slide-in",
              win._playlist_banner.maximumHeight() == 16777215)

        # --- closing is instant (exits don't animate) ---
        win._playlist_list.clearSelection()
        app.processEvents()
        check("banner hides instantly on close",
              not win._playlist_banner.isVisible()
              and win._playlist_banner.maximumHeight() == 16777215)

        # --- sidebar hide is instant, show is instant + fade ---
        win._toggle_left_sidebar()
        check("sidebar hide stays instant", not win._sidebar.isVisible())
        win._toggle_left_sidebar()
        check("sidebar show stays instant", win._sidebar.isVisible())

        # --- global kill switch ---
        win._set_animations(False)
        check("toggle off disables animations", not anim.enabled())
        check("toggle off persists",
              QSettings("PMMP", "PM-Music-Player").value("animations") is False)
        win._playlist_store.create("NoAnim")
        win._refresh_playlist_panel()
        for i in range(win._playlist_list.count()):
            it = win._playlist_list.item(i)
            if it.data(0x0100) == "NoAnim":
                win._playlist_list.setCurrentItem(it)
                break
        app.processEvents()
        check("animations off => banner appears instantly",
              win._playlist_banner.isVisible()
              and win._playlist_banner.maximumHeight() == 16777215)
        win._set_animations(True)
        check("toggle on re-enables", anim.enabled())

        # --- tab switching is safe with animations ---
        win._right_tabs.setCurrentIndex(0)
        win._right_tabs.setCurrentIndex(1)
        app.processEvents()
        check("tab switch ok", win._right_tabs.currentIndex() == 1)

        finish()

    QTimer.singleShot(600, after)
    QTimer.singleShot(4000, finish)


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
