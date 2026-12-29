"""Headless smoke test for PMMP: scan, tag-read, play, screenshot."""
import os
import sys

sys.path.insert(0, "/root/PM-Music")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import make_fixtures
make_fixtures.build_all()

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from pmmp.style import QSS
from pmmp.window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)

    win = MainWindow()
    win.resize(1120, 720)
    win.show()

    ok = win.add_source("/tmp/opencode/testmusic")
    print("add_source ok:", ok)

    def check():
        print("tracks in model:", win._model.rowCount())
        for t in win._model.tracks():
            print(
                f"  - {t.display_title!r} | artist={t.display_artist!r} "
                f"| {t.duration_ms}ms | {os.path.basename(t.path)}"
            )
        win._play_view_row(win._first_track_row())

        def check2():
            state = win._player.playbackState()
            print("playback state:", state, "(Playing expected)")
            print("position:", win._player.position(), "duration:", win._player.duration())
            print("error:", win._player.errorString())
            win.grab().save("/tmp/opencode/smoke.png")
            print("screenshot: /tmp/opencode/smoke.png")
            app.quit()

        QTimer.singleShot(2000, check2)

    QTimer.singleShot(800, check)
    app.exec()


if __name__ == "__main__":
    main()