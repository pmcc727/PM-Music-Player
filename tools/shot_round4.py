"""Screenshot the round-4 UI: playlists tab, album mode, queue current-on-top."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PMMP_PLAYLIST_FILE"] = "/tmp/opencode/playlists_shot.json"
if os.path.exists(os.environ["PMMP_PLAYLIST_FILE"]):
    os.remove(os.environ["PMMP_PLAYLIST_FILE"])
sys.path.insert(0, "/root/PM-Music")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_fixtures
make_fixtures.build_all()

from PySide6.QtCore import QSettings, Qt, QTimer

QSettings("PMMP", "PM-Music-Player").clear()

from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)
app.setStyle("Fusion")

from pmmp import style
app.setStyleSheet(style.qss())

from pmmp.window import MainWindow
from pmmp.scanner import track_identity
win = MainWindow()
win.resize(1280, 760)
win.show()
win.add_source("/tmp/opencode/testlib", select=False)


def go():
    # play something so the queue has content (current on top)
    win._play_view_row(win._first_track_row())
    app.processEvents()

    def go2():
        # create playlists with content
        store = win._playlist_store
        store.create("Faves")
        store.create("Road trip")
        m = win._model
        tracks = m.tracks()
        store.add_identities("Faves", [track_identity(t) for t in tracks[:3]])
        store.add_identities("Road trip", [track_identity(t) for t in tracks[3:6]])
        win._refresh_playlist_panel()
        # show the Playlists tab
        win._right_tabs.setCurrentIndex(1)
        if win._playlist_list.count():
            win._playlist_list.setCurrentRow(0)
        app.processEvents()
        win.grab().save("/tmp/opencode/shot_playlists.png")
        print("saved /tmp/opencode/shot_playlists.png")

        # album mode view
        win._set_library_sort_mode("albums")
        app.processEvents()
        win.grab().save("/tmp/opencode/shot_albums.png")
        print("saved /tmp/opencode/shot_albums.png")
        app.quit()

    QTimer.singleShot(1200, go2)


QTimer.singleShot(1800, go)
app.exec()
