"""Screenshot: playlist banner (big text + art) and real embedded album art."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PMMP_PLAYLIST_FILE"] = "/tmp/opencode/playlists_shot6.json"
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
    # build a playlist with a track that has embedded art, then open it
    win._playlist_store.create("Round6 Faves")
    win._refresh_playlist_panel()
    m = win._model
    for r in range(m.rowCount()):
        t = m.track_at(r)
        if t is not None and t.display_title in ("track1", "ballad", "single"):
            win._add_table_tracks_to_playlist("Round6 Faves", r)
    win._refresh_playlist_panel()
    for i in range(win._playlist_list.count()):
        it = win._playlist_list.item(i)
        if it.data(0x0100) == "Round6 Faves":
            win._playlist_list.setCurrentItem(it)
            break
    app.processEvents()
    # play the first playlist track so the player bar shows real art too
    row = win._first_track_row()
    if row >= 0:
        win._play_view_row(row)
    app.processEvents()
    win.grab().save("/tmp/opencode/shot_round6.png")
    print("saved /tmp/opencode/shot_round6.png")
    app.quit()


QTimer.singleShot(1800, go)
QTimer.singleShot(9000, app.quit)
app.exec()
