"""Custom widgets: album-art placeholder, icon buttons, waveform seek bar,
app icon."""

from __future__ import annotations

import hashlib

from PySide6.QtCore import QEvent, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QGradient,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QLabel,
    QPushButton,
    QSlider,
    QStyledItemDelegate,
    QStyle,
    QTreeWidget,
    QWidget,
)

from . import icons
from .scanner import Track, embedded_art
from .style import palette

_ACCENT = QColor("#8b5cf6")
_ACCENT_2 = QColor("#22d3ee")

# Global "show real album pictures from file tags" switch (settings dialog).
# Off => AlbumArt always paints the generated gradient placeholder.
_real_art_enabled = True


def set_real_art_enabled(enabled: bool):
    global _real_art_enabled
    _real_art_enabled = bool(enabled)


def real_art_enabled() -> bool:
    return _real_art_enabled


class AlbumArt(QWidget):
    """Rounded artwork tile: real embedded picture when available (and the
    setting allows it), otherwise a gradient placeholder seeded from the
    track identity."""

    def __init__(self, size: int = 56, parent=None):
        super().__init__(parent)
        self._size = size
        self._seed = 0
        self._label = ""
        self._pm: QPixmap | None = None
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_OpaquePaintEvent, False)

    def set_track(self, track: Track | None):
        self._pm = None
        if track is None:
            self._seed = 0
            self._label = ""
        else:
            self._seed = int(hashlib.md5(track.path.encode("utf-8", "replace")).hexdigest(), 16)
            self._label = track.display_title.strip()
            if _real_art_enabled:
                self.set_real_art(embedded_art(track.path))
        self.update()

    def set_seed_text(self, text: str):
        """Seed the gradient from an arbitrary label (playlists, albums)."""
        self._seed = int(hashlib.md5((text or "").encode("utf-8", "replace")).hexdigest(), 16)
        self._label = (text or "").strip()
        self.update()

    def set_real_art(self, data: bytes | None):
        """Show raw picture bytes (embedded album art), or None for gradient."""
        self._pm = None
        if data and _real_art_enabled:
            pm = QPixmap()
            if pm.loadFromData(data):
                self._pm = pm
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        s = self._size
        radius = max(6, s // 6)

        if self._pm is not None and not self._pm.isNull():
            # real album picture: centre-cropped to the square tile
            path = QPainterPath()
            path.addRoundedRect(QRectF(0, 0, s, s), radius, radius)
            p.setClipPath(path)
            pw, ph = self._pm.width(), self._pm.height()
            if pw > 0 and ph > 0:
                scale = max(s / pw, s / ph)
                sw, sh = s / scale, s / scale
                sx, sy = (pw - sw) / 2.0, (ph - sh) / 2.0
                p.drawPixmap(
                    QRect(0, 0, s, s),
                    self._pm,
                    QRect(int(sx), int(sy), max(1, int(sw)), max(1, int(sh))),
                )
            p.end()
            return

        if self._seed:
            hue_a = self._seed % 360
            hue_b = (hue_a + 70) % 360
            grad = QLinearGradient(0, 0, s, s)
            grad.setColorAt(0.0, QColor.fromHslF(hue_a / 360, 0.55, 0.42))
            grad.setColorAt(1.0, QColor.fromHslF(hue_b / 360, 0.60, 0.30))
        else:
            grad = QLinearGradient(0, 0, s, s)
            grad.setColorAt(0.0, QColor("#241b3d"))
            grad.setColorAt(1.0, QColor("#0f2430"))

        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(QRectF(0, 0, s, s), radius, radius)

        # subtle note glyph
        note = icons.note_icon(s, "#ffffff").pixmap(s, s)
        p.setOpacity(0.16)
        p.drawPixmap(0, 0, note)
        p.setOpacity(1.0)

        # initials
        if self._label:
            words = [w for w in self._label.split() if w]
            initials = "".join(w[0] for w in words[:2]).upper()
            if initials:
                p.setPen(QColor(255, 255, 255, 230))
                font = p.font()
                font.setPixelSize(max(10, s // 3))
                font.setBold(True)
                p.setFont(font)
                p.drawText(self.rect(), Qt.AlignCenter, initials)
        p.end()


class IconButton(QPushButton):
    """Flat, borderless icon button with hover/check states."""

    def __init__(self, icon: QIcon, size: int = 40, parent=None, checkable: bool = False):
        super().__init__(parent)
        self.setObjectName("GhostButton")
        self.setIcon(icon)
        self.setIconSize(QSize(size, size))
        self.setFixedSize(size, size)
        self.setFlat(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setCheckable(checkable)
        self.setToolTip("")

    def set_icon(self, icon: QIcon):
        self.setIcon(icon)


def art_pixmap(size: int, seed_text: str) -> QPixmap:
    """Small gradient artwork tile for a seed string (playlist/album rows)."""
    w = AlbumArt(size)
    w.set_seed_text(seed_text)
    return w.grab()


def icon_from_art(data: bytes | None) -> QIcon | None:
    """QIcon from raw embedded-art bytes, or None when the pictures setting
    is off / there is no picture."""
    if not data or not _real_art_enabled:
        return None
    pm = QPixmap()
    if pm.loadFromData(data):
        return QIcon(pm)
    return None


def app_icon_pixmap(size: int = 512) -> QPixmap:
    """PMMP logo: rounded-square gradient with a music note."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)

    s = size
    radius = s * 0.22
    grad = QLinearGradient(0, 0, s, s)
    grad.setColorAt(0.0, QColor("#8b5cf6"))
    grad.setColorAt(1.0, QColor("#22d3ee"))
    p.setPen(Qt.NoPen)
    p.setBrush(grad)
    p.drawRoundedRect(QRectF(s * 0.04, s * 0.04, s * 0.92, s * 0.92), radius, radius)

    # note glyph
    note = icons.note_icon(int(s * 0.62), "#ffffff")
    p.drawPixmap(int(s * 0.19), int(s * 0.19), note.pixmap(int(s * 0.62), int(s * 0.62)))
    p.end()
    return pm


def app_icon() -> QIcon:
    return QIcon(app_icon_pixmap(512))


class ElidedLabel(QLabel):
    """QLabel that elides long text with an ellipsis instead of clipping it.

    The full text is kept on the widget tooltip so nothing is lost.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._full_text = ""

    def setText(self, text):  # noqa: N802 (Qt naming)
        self._full_text = text or ""
        super().setText(text or "")
        self.setToolTip(self._full_text)
        self._elide()

    def text(self) -> str:
        return super().text()

    def resizeEvent(self, event):
        self._elide()
        super().resizeEvent(event)

    def _elide(self):
        w = self.width()
        if w <= 0 or not self._full_text:
            return
        fm = self.fontMetrics()
        elided = fm.elidedText(self._full_text, Qt.ElideRight, w)
        if elided != super().text():
            super().setText(elided)


class ClickSlider(QSlider):
    """Horizontal slider you can click *or drag* anywhere on to set a value —
    no need to grab the little handle dot."""

    def __init__(self, orientation: Qt.Orientation = Qt.Horizontal, parent=None):
        super().__init__(orientation, parent)
        self._scrubbing = False

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.orientation() == Qt.Horizontal:
            self._scrubbing = True
            self._scrub_to(int(event.position().x()))
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._scrubbing:
            self._scrub_to(int(event.position().x()))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._scrubbing:
            self._scrubbing = False
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _scrub_to(self, x: int):
        span = self.maximum() - self.minimum()
        if span <= 0 or self.width() <= 0:
            return
        frac = min(1.0, max(0.0, x / self.width()))
        self.setValue(self.minimum() + int(round(frac * span)))


class SourceTree(QTreeWidget):
    """Sidebar library tree.

    - Clicking the already-current entry toggles its filter off — QTreeWidget
      doesn't re-emit selection for an unchanged current item, so we intercept
      that click ourselves.
    - The expand/collapse arrow gets a generous click block (the default hit
      area is tiny): any click in the left zone of a row that has children
      toggles its expansion.
    - Row hover/selection backgrounds are painted by us across the *full* row
      width: Qt's stylesheet item backgrounds only cover the text column,
      which left the branch/arrow column looking detached and off-centre.
    """

    reclicked = Signal(object)  # QTreeWidgetItem

    BRANCH_HIT = 32  # px of row-left reserved for the arrow's click block

    def __init__(self, parent=None):
        super().__init__(parent)
        self._hover_item: QTreeWidgetItem | None = None
        self.viewport().installEventFilter(self)

    def _depth(self, item: QTreeWidgetItem) -> int:
        depth = 0
        while item.parent() is not None:
            depth += 1
            item = item.parent()
        return depth

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            pos = event.position().toPoint()
            item = self.itemAt(pos)
            if item is not None:
                if item.childCount() > 0 and pos.x() < (
                    self._depth(item) * self.indentation() + self.BRANCH_HIT
                ):
                    self.setExpanded(
                        self.indexFromItem(item), not item.isExpanded()
                    )
                    event.accept()
                    return
                if item is self.currentItem():
                    self.reclicked.emit(item)
                    event.accept()
                    return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        item = self.itemAt(event.position().toPoint())
        if item is not self._hover_item:
            self._hover_item = item
            self.viewport().update()

    def leaveEvent(self, event):
        if self._hover_item is not None:
            self._hover_item = None
            self.viewport().update()
        super().leaveEvent(event)

    def eventFilter(self, obj, event):
        if obj is self.viewport() and event.type() == QEvent.Paint:
            self._paint_row_backgrounds()
        return super().eventFilter(obj, event)

    def _paint_row_backgrounds(self):
        """Full-width hover/selection highlight behind the row text."""
        vp = self.viewport()
        w = vp.width()
        if w <= 0:
            return
        pal = palette()
        rows = []
        cur = self.currentItem()
        if cur is not None:
            rows.append((cur, True))
        hov = self._hover_item
        if hov is not None and hov is not cur:
            rows.append((hov, False))
        if not rows:
            return
        painter = QPainter(vp)
        try:
            for item, selected in rows:
                rect = self.visualItemRect(item)
                if not rect.isValid() or rect.height() <= 0:
                    continue
                full = QRect(0, rect.top(), w, rect.height())
                if selected:
                    grad = QLinearGradient(0, 0, w, 0)
                    c1 = QColor(pal["ACCENT"])
                    c2 = QColor(pal["ACCENT_2"])
                    c1.setAlphaF(0.35)
                    c2.setAlphaF(0.20)
                    grad.setColorAt(0.0, c1)
                    grad.setColorAt(1.0, c2)
                    painter.fillRect(full, grad)
                else:
                    painter.fillRect(full, QColor(pal["HOVER"]))
        finally:
            painter.end()


class QueueItemDelegate(QStyledItemDelegate):
    """Paints queue rows as two lines: a big track title with the artist
    underneath, and roomy vertical spacing between songs."""

    ROLE_TRACK = Qt.UserRole + 1
    ROLE_CURRENT = Qt.UserRole + 2
    ROLE_SEP = Qt.UserRole + 3
    ROLE_INDEX = Qt.UserRole + 4

    ROW_HEIGHT = 58

    def sizeHint(self, option, index):
        return QSize(max(180, option.rect.width()), self.ROW_HEIGHT)

    def paint(self, painter, option, index):
        pal = palette()
        rect = option.rect
        painter.save()
        painter.setRenderHint(QPainter.TextAntialiasing, True)

        if index.data(self.ROLE_SEP):
            # visual marker: a fresh queue started here (repeat-all wrap)
            painter.setPen(QColor(pal["TEXT_DIM"]))
            font = painter.font()
            font.setPixelSize(10)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(rect, Qt.AlignCenter, "— new queue —")
            painter.restore()
            return

        selected = bool(option.state & QStyle.State_Selected)
        current = bool(index.data(self.ROLE_CURRENT))
        if selected:
            grad = QLinearGradient(rect.left(), 0, rect.right(), 0)
            c1 = QColor(pal["ACCENT"])
            c2 = QColor(pal["ACCENT_2"])
            c1.setAlphaF(0.35)
            c2.setAlphaF(0.20)
            grad.setColorAt(0.0, c1)
            grad.setColorAt(1.0, c2)
            painter.fillRect(rect, grad)
        elif current:
            tint = QColor(pal["ACCENT"])
            tint.setAlphaF(0.14)
            painter.fillRect(rect, tint)
        elif option.state & QStyle.State_MouseOver:
            painter.fillRect(rect, QColor(pal["HOVER"]))

        track = index.data(self.ROLE_TRACK)
        if track is None:
            painter.restore()
            return

        left = rect.left() + 12
        width = rect.width() - 24
        # title line (bigger)
        title_font = painter.font()
        title_font.setPixelSize(15)
        title_font.setBold(current or selected)
        painter.setFont(title_font)
        painter.setPen(QColor(pal["TEXT"] if (current or selected) else pal["TEXT"]))
        fm = painter.fontMetrics()
        title = fm.elidedText(track.display_title, Qt.ElideMiddle, width)
        painter.drawText(
            QRect(left, rect.top() + 8, width, 24), Qt.AlignLeft | Qt.AlignVCenter, title
        )
        # artist line (smaller, dimmed, underneath)
        artist_font = painter.font()
        artist_font.setPixelSize(11)
        artist_font.setBold(False)
        painter.setFont(artist_font)
        painter.setPen(QColor(pal["TEXT_DIM"]))
        afm = painter.fontMetrics()
        artist = afm.elidedText(track.display_artist, Qt.ElideMiddle, width)
        painter.drawText(
            QRect(left, rect.top() + 32, width, 18), Qt.AlignLeft | Qt.AlignVCenter, artist
        )
        painter.restore()


class WaveformSeek(QWidget):
    """Seek bar that doubles as a loudness waveform.

    - Click or drag anywhere to seek to that point in the track.
    - Draws the track's RMS loudness envelope (from :mod:`peaks`) behind the
      progress; the played portion is tinted with the accent gradient.
    - Falls back to a plain groove when no waveform data is available.
    """

    seek_committed = Signal(int)   # final position (ms) — set player here
    seek_preview = Signal(int)     # live position (ms) while dragging

    def __init__(self, parent=None):
        super().__init__(parent)
        self._duration_ms = 0
        self._position_ms = 0
        self._peaks: list[float] = []
        self._dragging = False
        self._hover_x = -1
        self.setMinimumHeight(34)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_Hover, True)

    # ------------------------------------------------------------------ API
    def set_duration(self, ms: int):
        self._duration_ms = max(0, int(ms))
        self._position_ms = 0
        self.update()

    def set_position(self, ms: int):
        """Update the playhead (does not trigger seek signals)."""
        if self._dragging:
            return
        self._position_ms = max(0, int(ms))
        self.update()

    def position(self) -> int:
        return self._position_ms

    def set_peaks(self, peaks: list[float]):
        self._peaks = list(peaks) if peaks else []
        self.update()

    def clear_peaks(self):
        self._peaks = []
        self.update()

    # -------------------------------------------------------------- helpers
    def _x_to_ms(self, x: int) -> int:
        if self._duration_ms <= 0 or self.width() <= 0:
            return 0
        frac = min(1.0, max(0.0, x / self.width()))
        return int(frac * self._duration_ms)

    def _ms_to_x(self, ms: int) -> float:
        if self._duration_ms <= 0 or self.width() <= 0:
            return 0.0
        return (ms / self._duration_ms) * self.width()

    # ----------------------------------------------------------------- mouse
    def mousePressEvent(self, event):
        if self._duration_ms <= 0:
            return
        self._dragging = True
        ms = self._x_to_ms(int(event.position().x()))
        self._position_ms = ms
        self.seek_preview.emit(ms)
        self.update()
        event.accept()

    def mouseMoveEvent(self, event):
        self._hover_x = int(event.position().x())
        if self._dragging and self._duration_ms > 0:
            ms = self._x_to_ms(int(event.position().x()))
            self._position_ms = ms
            self.seek_preview.emit(ms)
            self.update()
        else:
            self.update()
        event.accept()

    def mouseReleaseEvent(self, event):
        if self._dragging and self._duration_ms > 0:
            self._dragging = False
            ms = self._x_to_ms(int(event.position().x()))
            self._position_ms = ms
            self.seek_committed.emit(ms)
        self.update()
        event.accept()

    def leaveEvent(self, event):
        self._hover_x = -1
        self.update()
        super().leaveEvent(event)

    # ------------------------------------------------------------------ paint
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        pal = palette()
        w = self.width()
        h = self.height()
        if w <= 0 or h <= 0:
            return

        mid = h / 2.0
        accent = QColor(pal["ACCENT"])
        accent2 = QColor(pal["ACCENT_2"])
        groove = QColor(pal["GROOVE"])
        dim = QColor(pal["TEXT_DIM"])

        progress_x = self._ms_to_x(self._position_ms)

        if self._peaks:
            self._paint_waveform(p, w, h, mid, accent, accent2, groove, progress_x)
        else:
            self._paint_plain(p, w, h, mid, accent, accent2, groove, progress_x)

        # playhead handle
        if self._duration_ms > 0:
            hx = min(w - 1, max(0, progress_x))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(pal["TEXT"]))
            r = 5.0
            p.drawEllipse(QRectF(hx - r, mid - r, 2 * r, 2 * r))

        # hover hint line
        if self._hover_x >= 0 and not self._dragging:
            hc = QColor(pal["TEXT"])
            hc.setAlpha(60)
            p.setPen(QPen(hc, 1))
            p.drawLine(self._hover_x, 4, self._hover_x, h - 4)
        p.end()

    def _paint_waveform(self, p, w, h, mid, accent, accent2, groove, progress_x):
        peaks = self._peaks
        n = len(peaks)
        # bar layout
        gap = 1.0
        bar_w = max(1.0, (w / n) - gap) if n else 1.0
        max_amp = (h / 2.0) - 3.0
        grad = QLinearGradient(0, 0, w, 0)
        grad.setColorAt(0.0, accent)
        grad.setColorAt(1.0, accent2)

        p.setPen(Qt.NoPen)
        for i, amp in enumerate(peaks):
            x = i * (bar_w + gap)
            if x > w:
                break
            bar_h = max(2.0, amp * max_amp * 2.0)
            y = mid - bar_h / 2.0
            rect = QRectF(x, y, bar_w, bar_h)
            if x + bar_w <= progress_x:
                p.setBrush(grad)
            else:
                c = QColor(groove)
                c.setAlphaF(0.9)
                p.setBrush(c)
            p.drawRoundedRect(rect, min(bar_w / 2, 1.5), min(bar_w / 2, 1.5))

    def _paint_plain(self, p, w, h, mid, accent, accent2, groove, progress_x):
        # subtle groove line
        p.setPen(Qt.NoPen)
        p.setBrush(groove)
        p.drawRoundedRect(QRectF(0, mid - 1.5, w, 3), 1.5, 1.5)
        # progress fill
        if progress_x > 0:
            grad = QLinearGradient(0, 0, w, 0)
            grad.setColorAt(0.0, accent)
            grad.setColorAt(1.0, accent2)
            p.setBrush(grad)
            p.drawRoundedRect(QRectF(0, mid - 2, min(progress_x, w), 4), 2, 2)