"""Custom item delegate: hover / selection painting + 'now playing' accent."""

from __future__ import annotations

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QTableView

from .style import palette


def _row_kind(index) -> str:
    from .model import TrackTableModel

    kind = index.data(TrackTableModel.ROW_KIND_ROLE)
    return kind or "track"


def _dots_col() -> int:
    from .model import TrackTableModel

    return TrackTableModel.DOTS_COL


class TrackDelegate(QStyledItemDelegate):
    """Paints rows directly: subtle hover, accent-tinted selection, and a
    left accent bar + brighter text on the currently playing row. The last
    column carries a per-row '⋮' actions button on real track rows."""

    def __init__(self, get_hover_row, get_playing_path, parent=None):
        super().__init__(parent)
        self._get_hover_row = get_hover_row
        self._get_playing_path = get_playing_path

    def paint(self, painter: QPainter, option, index):
        painter.save()
        pal = palette()
        col = index.column()
        view = self.parent()
        vp_x = view.viewport().rect().x() if view is not None else option.rect.x()
        vp_w = view.viewport().rect().width() if view is not None else option.rect.width()
        bg = QRect(vp_x, option.rect.top(), vp_w, option.rect.height())

        selected = bool(option.state & QStyle.State_Selected)
        playing_path = self._get_playing_path()
        track = index.data(Qt.UserRole + 1)
        is_folder = _row_kind(index) == "folder"
        is_playing = bool(playing_path) and track is not None and track.path == playing_path

        # Row-wide backgrounds are painted once, on the first column only —
        # painting them per column would erase text drawn by earlier columns.
        if col == 0:
            if selected:
                painter.fillRect(bg, QColor(pal["SELECTED"]))
            elif index.row() == self._get_hover_row():
                painter.fillRect(bg, QColor(pal["HOVER"]))
            if is_folder:
                painter.fillRect(bg, QColor(pal["PANEL"]))
                painter.fillRect(
                    QRect(bg.left(), bg.top(), bg.width(), 1), QColor(pal["BORDER"])
                )
                painter.fillRect(
                    QRect(bg.left(), bg.bottom(), bg.width(), 1), QColor(pal["BORDER"])
                )
            if is_playing and not is_folder:
                painter.fillRect(
                    QRect(bg.left(), bg.top() + 4, 3, bg.height() - 8),
                    QColor(pal["ACCENT"]),
                )

        # '⋮' actions button on the last column of real track rows
        if col == _dots_col() and not is_folder and track is not None:
            self._paint_dots(painter, option, index, selected, pal)
            painter.restore()
            return

        # text for this column only
        value = index.data(Qt.DisplayRole)
        if value is None:
            painter.restore()
            return

        painter.setClipRect(option.rect)
        fm = QFontMetrics(option.font)
        text = str(value)
        cell = option.rect.adjusted(10, 0, -10, 0)

        if col == 0:
            painter.setPen(QColor(pal["TEXT_DIM"]))
            painter.drawText(cell, Qt.AlignLeft | Qt.AlignVCenter, text)
        elif col == 3:
            painter.setPen(QColor(pal["TEXT_DIM"]))
            painter.drawText(cell, Qt.AlignRight | Qt.AlignVCenter, text)
        elif col == 1 and is_folder:
            painter.setPen(QColor(pal["ACCENT"]))
            painter.setFont(_bold(option.font))
            painter.drawText(cell, Qt.AlignLeft | Qt.AlignVCenter, text)
        elif col == 1 and is_playing:
            painter.setPen(QColor(pal["ACCENT_2"]))
            painter.setFont(_bold(option.font))
            painter.drawText(cell, Qt.AlignLeft | Qt.AlignVCenter, fm.elidedText(text, Qt.ElideRight, cell.width()))
        elif col == 1:
            painter.setPen(QColor(pal["TEXT"]))
            painter.drawText(cell, Qt.AlignLeft | Qt.AlignVCenter, fm.elidedText(text, Qt.ElideRight, cell.width()))
        else:
            painter.setPen(QColor(pal["TEXT_DIM"]))
            painter.drawText(cell, Qt.AlignLeft | Qt.AlignVCenter, fm.elidedText(text, Qt.ElideRight, cell.width()))
        painter.setClipping(False)
        painter.restore()

    def _paint_dots(self, painter, option, index, selected, pal):
        """Three vertical dots, right-aligned in the row's action column."""
        r = option.rect
        cx = r.right() - 16
        cy = r.center().y()
        gap = 5.0
        rad = 1.7
        hovered = index.row() == self._get_hover_row()
        color = pal["TEXT"] if (hovered or selected) else pal["TEXT_DIM"]
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(color))
        for dy in (-gap, 0.0, gap):
            painter.drawEllipse(
                int(cx - rad), int(cy + dy - rad), int(rad * 2) + 1, int(rad * 2) + 1
            )


def _bold(font):
    f = QFont(font)
    f.setBold(True)
    return f


class HoverTableView(QTableView):
    """QTableView that reports the cursor row for hover painting and calls
    `dots_cb(row)` when the '⋮' actions column of a track row is clicked."""

    def __init__(self, hover_cb, dots_cb=None, parent=None):
        super().__init__(parent)
        self._hover_cb = hover_cb
        self._dots_cb = dots_cb
        self.setMouseTracking(True)

    def mouseMoveEvent(self, event):
        idx = self.indexAt(event.position().toPoint())
        self._hover_cb(idx.row() if idx.isValid() else -1)
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        from PySide6.QtCore import Qt
        from .model import TrackTableModel

        if event.button() == Qt.LeftButton and self._dots_cb is not None:
            idx = self.indexAt(event.position().toPoint())
            if (
                idx.isValid()
                and idx.column() == TrackTableModel.DOTS_COL
                and self.model().row_kind(idx.row()) == "track"
            ):
                self._dots_cb(idx.row())
                event.accept()
                return
        super().mousePressEvent(event)

    def leaveEvent(self, event):
        self._hover_cb(-1)
        super().leaveEvent(event)