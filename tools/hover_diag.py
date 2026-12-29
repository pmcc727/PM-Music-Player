"""Reproduce the tree-arrow hover bug: screenshot with mouse hovering arrows."""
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
win.resize(1280, 760)
win.show()
win.add_source("/tmp/opencode/testlib", select=False)

def go():
    sl = win._source_list
    root = sl.topLevelItem(0)
    root.setExpanded(True)
    app.processEvents()
    # hover the root row's arrow zone (left edge)
    vr = sl.visualItemRect(root)
    print("root row rect:", vr.getRect(), flush=True)
    QTest.mouseMove(sl.viewport(), QPoint(14, vr.center().y()))
    app.processEvents()
    win.grab().save("/tmp/opencode/hover_root.png")
    # hover a child with sub-folders (alpha)
    alpha = next((root.child(i) for i in range(root.childCount())
                  if root.child(i).text(0) == "alpha"), None)
    if alpha:
        vr2 = sl.visualItemRect(alpha)
        print("alpha row rect:", vr2.getRect(), flush=True)
        QTest.mouseMove(sl.viewport(), QPoint(24, vr2.center().y()))
        app.processEvents()
        win.grab().save("/tmp/opencode/hover_child.png")
    # also hover a leaf child (beta) for comparison
    beta = next((root.child(i) for i in range(root.childCount())
                 if root.child(i).text(0) == "beta"), None)
    if beta:
        vr3 = sl.visualItemRect(beta)
        QTest.mouseMove(sl.viewport(), QPoint(24, vr3.center().y()))
        app.processEvents()
        win.grab().save("/tmp/opencode/hover_leaf.png")
    app.quit()

QTimer.singleShot(1500, go)
app.exec()
