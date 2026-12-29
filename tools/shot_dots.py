"""Screenshot: per-row '⋮' actions column in the track table."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PMMP_PLAYLIST_FILE"] = "/tmp/opencode/playlists_shot5.json"
if os.path.exists(os.environ["PMMP_PLAYLIST_FILE"]):
    os.remove(os.environ["PMMP_PLAYLIST_FILE"])
sys.path.insert(0, "/root/PM-Music")
sys.path.insert(0, "/root/PM-Music/tools")
import make_fixtures
make_fixtures.build_all()

from PySide6.QtCore import QSettings, QTimer
QSettings("PMMP", "PM-Music-Player").clear()
from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)
app.setStyle("Fusion")
from pmmp import style
app.setStyleSheet(style.qss())
from pmmp.window import MainWindow

win = MainWindow()
win.resize(1280, 760)
win.show()
win.add_source("/tmp/opencode/testlib", select=False)


def go():
    win._play_view_row(win._first_track_row())
    app.processEvents()
    win.grab().save("/tmp/opencode/shot_dots.png")
    print("saved /tmp/opencode/shot_dots.png")
    app.quit()


QTimer.singleShot(1800, go)
QTimer.singleShot(9000, app.quit)
app.exec()