"""Tests for the per-row '⋮' actions column:
- dots column exists and is clickable (full mouse path)
- popup block: add to queue as next / at end / delete from disk / add to playlist
- right-click context menu works again (indexAt bug fix)
- clicking a playlist opens it in the central table
"""
import os
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PMMP_PLAYLIST_FILE"] = "/tmp/opencode/playlists_dots_test.json"
if os.path.exists(os.environ["PMMP_PLAYLIST_FILE"]):
    os.remove(os.environ["PMMP_PLAYLIST_FILE"])
sys.path.insert(0, "/root/PM-Music")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_fixtures

make_fixtures.build_all()

from PySide6.QtCore import QSettings, Qt, QPoint, QTimer

QSettings("PMMP", "PM-Music-Player").clear()

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)
app.setStyle("Fusion")

from pmmp import style

app.setStyleSheet(style.qss())

from pmmp.model import TrackTableModel
from pmmp.window import MainWindow

win = MainWindow()
win.resize(1120, 720)
win.show()
win.add_source("/tmp/opencode/testlib", select=False)

results = []


def check(name, cond):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name, flush=True)


# ---- instance-level seams: capture the '⋮' popup, control the delete ask ----
captured_menus = []
_real_row_actions_menu = win._row_actions_menu


def spy_row_actions_menu(tracks):
    menu = _real_row_actions_menu(tracks)
    # neutralize the modal exec so the test doesn't block in a nested loop
    menu.exec = lambda *a, **k: None
    captured_menus.append(menu)
    return menu


win._row_actions_menu = spy_row_actions_menu
confirm_answer = {"value": False}
win._confirm_files_deleted = lambda n: confirm_answer["value"]


def dots_menu_for_row(row):
    """Click the '⋮' cell of a row via a real mouse event; return the menu."""
    captured_menus.clear()
    idx = win._model.index(row, TrackTableModel.DOTS_COL)
    rect = win._table.visualRect(idx)
    QTest.mouseClick(
        win._table.viewport(), Qt.LeftButton,
        pos=QPoint(rect.center().x(), rect.center().y()),
    )
    app.processEvents()
    return captured_menus[-1] if captured_menus else None


def menu_texts(menu):
    out = []
    for act in menu.actions():
        if act.isSeparator():
            out.append("---")
        else:
            out.append(act.text())
            if act.menu() is not None:
                out.append("  [" + act.menu().objectName() + "]")
    return out


def submenu_of(menu, title):
    for act in menu.actions():
        if act.text() == title and act.menu() is not None:
            return act.menu()
    return None


def trigger_action(menu, text):
    """Fire the action with the given label, as a click would."""
    if menu is None:
        return False
    for act in menu.actions():
        if act.text() == text:
            act.trigger()
            return True
    return False


def find_track_row(needle):
    m = win._model
    for r in range(m.rowCount()):
        t = m.track_at(r)
        if t is not None and needle in t.display_title:
            return r
    return -1


def phase_sync():
    m = win._model

    # --- the dots column exists ---
    check("model has 6 columns", m.columnCount() == 6)
    check("dots column header empty", m.headerData(5, Qt.Horizontal) == "")
    check("dots column width fixed",
          win._table.columnWidth(TrackTableModel.DOTS_COL) >= 30)

    row = find_track_row("track1")
    check("found a track row", row >= 0)

    # --- clicking the dots opens the block with the right options ---
    menu = dots_menu_for_row(row)
    check("dots click opens a menu", menu is not None)
    texts = menu_texts(menu) if menu else []
    check("block offers 'Add to Queue as Next'",
          "Add to Queue as Next" in texts)
    check("block offers 'Add to Queue at End'",
          "Add to Queue at End" in texts)
    check("block offers 'Add to Playlist' submenu",
          submenu_of(menu, "Add to Playlist") is not None)
    check("block offers 'Delete from Disk'",
          any("Delete" in t and "Disk" in t for t in texts))

    # --- add as next / at end through the block ---
    win._clear_queue()
    menu = dots_menu_for_row(row)
    trigger_action(menu, "Add to Queue as Next")
    check("as-next filled the queue", len(win._queue) == 1)
    row2 = find_track_row("track2")
    menu = dots_menu_for_row(row2)
    trigger_action(menu, "Add to Queue at End")
    check("at-end appended to the queue", len(win._queue) == 2)

    # --- add to playlist through the block's submenu ---
    win._playlist_store.create("DotsFaves")
    win._refresh_playlist_panel()
    menu = dots_menu_for_row(row)
    sub = submenu_of(menu, "Add to Playlist")
    picked = None
    if sub is not None:
        for act in sub.actions():
            if act.text() == "DotsFaves":
                act.trigger()
                picked = act
                break
    check("playlist submenu lists the playlist", picked is not None)
    idents = win._playlist_store.identities("DotsFaves")
    check("track landed in the playlist", len(idents) >= 1)

    # --- delete from disk: declined confirmation keeps the file ---
    t1 = m.track_at(find_track_row("track1"))
    path1 = t1.path if t1 else None
    n_before = len(m.tracks())
    confirm_answer["value"] = False
    menu = dots_menu_for_row(find_track_row("track1"))
    trigger_action(menu, "Delete from Disk")
    check("declined delete keeps the file",
          path1 and os.path.exists(path1) and len(m.tracks()) == n_before)

    # --- delete from disk: accepted confirmation removes it everywhere ---
    confirm_answer["value"] = True
    count_before = win._count_label.text()
    menu = dots_menu_for_row(find_track_row("track1"))
    trigger_action(menu, "Delete from Disk")
    app.processEvents()
    check("accepted delete removed the file",
          path1 and not os.path.exists(path1))
    check("deleted track left the model",
          all(not (t.path == path1) for t in m.tracks()))
    check("deleted track left the queue",
          all(t.path != path1 for t in win._queue))
    check("count label reflects the deletion",
          win._count_label.text() != count_before)
    confirm_answer["value"] = False

    # --- right-click context menu works again (indexAt fix) ---
    # The real QMenu.exec() nests an event loop; a closer timer pops it.
    row = find_track_row("track2")
    if row >= 0:
        rect = win._table.visualRect(win._model.index(row, 1))
        captured_ctx = {}

        def closer():
            w = QApplication.activePopupWidget()
            captured_ctx["menu"] = w
            if w is not None:
                w.close()

        QTimer.singleShot(150, closer)
        raised = None
        try:
            win._on_table_context_menu(
                QPoint(rect.center().x(), rect.center().y())
            )
        except Exception as exc:  # noqa: BLE001
            raised = exc
        check("right-click on a track row raises no error", raised is None)
        ctx = captured_ctx.get("menu")
        texts = menu_texts(ctx) if ctx is not None else []
        check("right-click menu has queue options",
              "Add to Queue as Next" in texts
              and "Add to Queue at End" in texts)

    # --- clicking a playlist opens it in the central table ---
    win._playlist_store.create("OpenMe")
    for needle in ("track2", "ballad"):
        r = find_track_row(needle)
        if r >= 0:
            win._add_table_tracks_to_playlist("OpenMe", r)
    win._refresh_playlist_panel()
    app.processEvents()
    # select the playlist row in the sidebar list
    for i in range(win._playlist_list.count()):
        it = win._playlist_list.item(i)
        if it.data(Qt.UserRole) == "OpenMe":
            win._playlist_list.setCurrentItem(it)
            break
    app.processEvents()
    check("playlist click filters the central table",
          win._active_playlist == "OpenMe"
          and win._model._identity_filter is not None)
    shown = {t.display_title for t in win._model.visible_tracks()}
    check("central table shows exactly the playlist's tracks",
          shown == {"track2", "ballad"})
    # deselecting restores the full table
    win._playlist_list.clearSelection()
    app.processEvents()
    check("clearing playlist selection restores the table",
          win._active_playlist == ""
          and len(win._model.visible_tracks()) > 0)

    finish()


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