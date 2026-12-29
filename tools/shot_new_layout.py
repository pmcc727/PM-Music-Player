"""Screenshot the new layout: Midnight theme, queue sidebar, hierarchical tree."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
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
win = MainWindow()
win.resize(1280, 760)
win.show()
win.add_source("/tmp/opencode/testlib", select=False)

def go():
    # expand the tree one level so the hierarchy is visible
    sl = win._source_list
    for i in range(sl.topLevelItemCount()):
        it = sl.topLevelItem(i)
        it.setExpanded(True)
    # play something so the queue panel has content
    win._play_view_row(win._first_track_row())
    app.processEvents()

    def go2():
        # select a queue entry to show selection styling
        if win._queue_list.count():
            win._queue_list.setCurrentRow(min(1, win._queue_list.count() - 1))
        app.processEvents()
        win.grab().save("/tmp/opencode/new_layout.png")
        print("saved /tmp/opencode/new_layout.png")
        print("theme:", style.theme_name())
        app.quit()

    QTimer.singleShot(2500, go2)

QTimer.singleShot(1500, go)
app.exec()
