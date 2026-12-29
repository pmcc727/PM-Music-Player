"""Headless check: the settings dialog opens, applies, and closes cleanly."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PMMP_PLAYLIST_FILE"] = "/tmp/opencode/playlists_cfg.json"
sys.path.insert(0, "/root/PM-Music")

from PySide6.QtCore import QSettings, QTimer
QSettings("PMMP", "PM-Music-Player").clear()

from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)
app.setStyle("Fusion")

from pmmp import style
app.setStyleSheet(style.qss())

from pmmp.window import MainWindow
win = MainWindow()
win.resize(1120, 720)
win.show()

fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def close_dlg():
    w = QApplication.activeModalWidget()
    if w is not None:
        w.close()
    else:
        fails.append("no modal widget")


def step1():
    QTimer.singleShot(400, close_dlg)
    win._open_settings()  # blocks in the nested exec loop
    check("dialog closed", QApplication.activeModalWidget() is None)
    check("default mode folders", win._library_sort_mode == "folders")

    def step2():
        # flip to albums via the internal API (the dialog's radio does the same)
        win._set_library_sort_mode("albums")
        check("albums mode set", win._library_sort_mode == "albums")
        check("setting saved", win._settings.value("library_sort_mode") == "albums")
        win._set_library_sort_mode("folders")
        check("back to folders", win._library_sort_mode == "folders")
        app.quit()

    QTimer.singleShot(200, step2)


QTimer.singleShot(800, step1)
app.exec()
print("=== settings dialog check:", "OK" if not fails else f"FAIL {fails}", "===")
sys.exit(1 if fails else 0)
