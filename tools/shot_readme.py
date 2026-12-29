"""Capture README screenshots: main library view + open playlist with banner."""
import os
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PMMP_PLAYLIST_FILE"] = "/tmp/opencode/playlists_readme.json"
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

OUT = "/root/PM-Music/docs"
os.makedirs(OUT, exist_ok=True)

win = MainWindow()
win.resize(1280, 760)
win.show()
win.add_source("/tmp/opencode/testlib", select=False)


def go():
    # open a playlist with a track that has embedded art, play the first row
    win._playlist_store.create("Favourites")
    win._refresh_playlist_panel()
    m = win._model
    for r in range(m.rowCount()):
        t = m.track_at(r)
        if t is not None and t.display_title in ("track1", "ballad", "single"):
            win._add_table_tracks_to_playlist("Favourites", r)
    win._refresh_playlist_panel()
    for i in range(win._playlist_list.count()):
        it = win._playlist_list.item(i)
        if it.data(0x0100) == "Favourites":
            win._playlist_list.setCurrentItem(it)
            break
    app.processEvents()
    row = win._first_track_row()
    if row >= 0:
        win._play_view_row(row)
    app.processEvents()
    # let the banner slide-open animation finish before grabbing
    QTimer.singleShot(700, grab_playlist_shot)


def grab_playlist_shot():
    win.grab().save(os.path.join(OUT, "screenshot.png"))
    print("saved docs/screenshot.png", flush=True)

    # second shot: library view (close the playlist)
    win._playlist_list.clearSelection()
    app.processEvents()
    QTimer.singleShot(400, grab_library_shot)


def grab_library_shot():
    win.grab().save(os.path.join(OUT, "screenshot_library.png"))
    print("saved docs/screenshot_library.png", flush=True)
    app.quit()


QTimer.singleShot(2000, go)
QTimer.singleShot(10000, app.quit)
app.exec()
