"""Vector icons drawn with QPainter so PMMP looks identical on every system,
no icon theme required."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
)

_ACCENT = QColor("#8b5cf6")


def _canvas(size: int = 24):
    pm = QPixmap(size, size)
    pm.setDevicePixelRatio(1)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    return pm, p


def _pen(color: QColor, width: float) -> QPen:
    pen = QPen(color)
    pen.setWidthF(width)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen


def _finish(pm: QPixmap, p: QPainter) -> QIcon:
    p.end()
    return QIcon(pm)


def play_icon(size: int = 24, color: str = "#ffffff") -> QIcon:
    pm, p = _canvas(size)
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    s = size
    tri = QPolygonF(
        [QPointF(s * 0.36, s * 0.26), QPointF(s * 0.76, s * 0.5), QPointF(s * 0.36, s * 0.74)]
    )
    p.drawPolygon(tri)
    return _finish(pm, p)


def pause_icon(size: int = 24, color: str = "#ffffff") -> QIcon:
    pm, p = _canvas(size)
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    s = size
    w = s * 0.13
    p.drawRoundedRect(QRectF(s * 0.31, s * 0.26, w, s * 0.48), w * 0.4, w * 0.4)
    p.drawRoundedRect(QRectF(s * 0.56, s * 0.26, w, s * 0.48), w * 0.4, w * 0.4)
    return _finish(pm, p)


def prev_icon(size: int = 24, color: str = "#e8e8f2") -> QIcon:
    pm, p = _canvas(size)
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    s = size
    bar = s * 0.10
    p.drawRoundedRect(QRectF(s * 0.24, s * 0.28, bar, s * 0.44), bar * 0.4, bar * 0.4)
    tri = QPolygonF(
        [QPointF(s * 0.72, s * 0.28), QPointF(s * 0.38, s * 0.5), QPointF(s * 0.72, s * 0.72)]
    )
    p.drawPolygon(tri)
    return _finish(pm, p)


def next_icon(size: int = 24, color: str = "#e8e8f2") -> QIcon:
    pm, p = _canvas(size)
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    s = size
    bar = s * 0.10
    p.drawRoundedRect(QRectF(s * 0.66, s * 0.28, bar, s * 0.44), bar * 0.4, bar * 0.4)
    tri = QPolygonF(
        [QPointF(s * 0.28, s * 0.28), QPointF(s * 0.62, s * 0.5), QPointF(s * 0.28, s * 0.72)]
    )
    p.drawPolygon(tri)
    return _finish(pm, p)


def shuffle_icon(size: int = 24, color: str = "#e8e8f2") -> QIcon:
    pm, p = _canvas(size)
    pen = _pen(QColor(color), size * 0.085)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    s = size
    # two crossing arrows
    p.drawLine(QPointF(s * 0.18, s * 0.30), QPointF(s * 0.42, s * 0.30))
    p.drawLine(QPointF(s * 0.58, s * 0.70), QPointF(s * 0.82, s * 0.70))
    p.drawLine(QPointF(s * 0.18, s * 0.70), QPointF(s * 0.42, s * 0.70))
    p.drawLine(QPointF(s * 0.58, s * 0.30), QPointF(s * 0.82, s * 0.30))
    p.drawLine(QPointF(s * 0.42, s * 0.30), QPointF(s * 0.58, s * 0.70))
    p.drawLine(QPointF(s * 0.42, s * 0.70), QPointF(s * 0.58, s * 0.30))
    # arrow heads
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    ah = s * 0.11
    p.drawPolygon(QPolygonF([QPointF(s * 0.82, s * 0.30 - ah), QPointF(s * 0.82 + ah, s * 0.30), QPointF(s * 0.82, s * 0.30 + ah)]))
    p.drawPolygon(QPolygonF([QPointF(s * 0.82, s * 0.70 - ah), QPointF(s * 0.82 + ah, s * 0.70), QPointF(s * 0.82, s * 0.70 + ah)]))
    return _finish(pm, p)


def _arrow_head(p: QPainter, s: int, cx: float, cy: float, r: float,
                 angle_deg: float, tangent_sign: float = 1.0):
    """Filled triangular arrowhead sitting on a circle, pointing along the
    tangent (direction of travel)."""
    a = math.radians(angle_deg)
    px, py = cx + r * math.cos(a), cy + r * math.sin(a)
    # tangent unit vector (screen coords, y down)
    tx, ty = -math.sin(a) * tangent_sign, math.cos(a) * tangent_sign
    # outward normal
    nx, ny = math.cos(a), math.sin(a)
    ah = s * 0.115  # arrow size
    tip = QPointF(px + tx * ah * 1.15, py + ty * ah * 1.15)
    left = QPointF(px - tx * ah * 0.35 + nx * ah * 0.85,
                   py - ty * ah * 0.35 + ny * ah * 0.85)
    right = QPointF(px - tx * ah * 0.35 - nx * ah * 0.85,
                    py - ty * ah * 0.35 - ny * ah * 0.85)
    p.setPen(Qt.NoPen)
    pen_color = p.pen().color()
    p.setBrush(pen_color)
    p.drawPolygon(QPolygonF([tip, left, right]))


def repeat_icon(size: int = 24, color: str = "#e8e8f2") -> QIcon:
    """Classic two-arc loop with arrowheads (repeat all)."""
    pm, p = _canvas(size)
    pen = _pen(QColor(color), size * 0.085)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    s = size
    cx = cy = s * 0.5
    r = s * 0.27
    rect = QRectF(cx - r, cy - r, 2 * r, 2 * r)
    # two opposite arcs leaving gaps for the arrowheads
    p.drawArc(rect, 30 * 16, 120 * 16)
    p.drawArc(rect, 210 * 16, 120 * 16)
    # arrowheads at the arc ends (tangent direction)
    _arrow_head(p, s, cx, cy, r, 150, tangent_sign=1.0)
    _arrow_head(p, s, cx, cy, r, 330, tangent_sign=1.0)
    return _finish(pm, p)


def repeat_one_icon(size: int = 24, color: str = "#e8e8f2") -> QIcon:
    """Loop arrows with a bold '1' in the middle (repeat one)."""
    pm, p = _canvas(size)
    pen = _pen(QColor(color), size * 0.085)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    s = size
    cx = cy = s * 0.5
    r = s * 0.30
    rect = QRectF(cx - r, cy - r, 2 * r, 2 * r)
    p.drawArc(rect, 30 * 16, 120 * 16)
    p.drawArc(rect, 210 * 16, 120 * 16)
    _arrow_head(p, s, cx, cy, r, 150, tangent_sign=1.0)
    _arrow_head(p, s, cx, cy, r, 330, tangent_sign=1.0)
    # the "1"
    p.setPen(QColor(color))
    font = p.font()
    font.setPixelSize(int(size * 0.34))
    font.setBold(True)
    p.setFont(font)
    p.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, "1")
    p.end()
    return QIcon(pm)


def theme_icon(size: int = 24, color: str = "#e8e8f2") -> QIcon:
    """Artist-palette glyph: circle with paint dots."""
    pm, p = _canvas(size)
    s = size
    pen = _pen(QColor(color), s * 0.085)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    # palette blob: circle with a bite
    p.drawEllipse(QRectF(s * 0.18, s * 0.18, s * 0.64, s * 0.64))
    # dots
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    d = s * 0.075
    for (fx, fy) in ((0.36, 0.38), (0.52, 0.32), (0.66, 0.44)):
        p.drawEllipse(QRectF(s * fx - d, s * fy - d, 2 * d, 2 * d))
    return _finish(pm, p)


def folder_icon(size: int = 24, color: str = "#8a8a9e") -> QIcon:
    """Small folder glyph for sidebar sub-folder entries."""
    pm, p = _canvas(size)
    pen = _pen(QColor(color), size * 0.08)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    s = size
    p.drawRoundedRect(QRectF(s * 0.18, s * 0.30, s * 0.64, s * 0.44), s * 0.07, s * 0.07)
    p.drawLine(QPointF(s * 0.18, s * 0.34), QPointF(s * 0.42, s * 0.22))
    p.drawLine(QPointF(s * 0.42, s * 0.22), QPointF(s * 0.58, s * 0.34))
    return _finish(pm, p)


def volume_icon(size: int = 24, color: str = "#e8e8f2", muted: bool = False) -> QIcon:
    pm, p = _canvas(size)
    s = size
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    # speaker body
    body = QPolygonF(
        [
            QPointF(s * 0.16, s * 0.38),
            QPointF(s * 0.30, s * 0.38),
            QPointF(s * 0.46, s * 0.22),
            QPointF(s * 0.46, s * 0.78),
            QPointF(s * 0.30, s * 0.62),
            QPointF(s * 0.16, s * 0.62),
        ]
    )
    p.drawPolygon(body)
    pen = _pen(QColor(color), s * 0.08)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    if not muted:
        p.drawArc(QRectF(s * 0.34, s * 0.26, s * 0.44, s * 0.48), -60 * 16, 120 * 16)
        p.drawArc(QRectF(s * 0.22, s * 0.14, s * 0.68, s * 0.72), -55 * 16, 110 * 16)
    else:
        p.drawLine(QPointF(s * 0.58, s * 0.38), QPointF(s * 0.80, s * 0.62))
        p.drawLine(QPointF(s * 0.80, s * 0.38), QPointF(s * 0.58, s * 0.62))
    return _finish(pm, p)


def search_icon(size: int = 24, color: str = "#8a8a9e") -> QIcon:
    pm, p = _canvas(size)
    pen = _pen(QColor(color), size * 0.09)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    s = size
    p.drawEllipse(QRectF(s * 0.20, s * 0.20, s * 0.44, s * 0.44))
    p.drawLine(QPointF(s * 0.60, s * 0.60), QPointF(s * 0.82, s * 0.82))
    return _finish(pm, p)


def folder_plus_icon(size: int = 24, color: str = "#e8e8f2") -> QIcon:
    pm, p = _canvas(size)
    pen = _pen(QColor(color), size * 0.085)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    s = size
    # folder outline
    path_w, path_h = s * 0.62, s * 0.44
    x, y = s * 0.16, s * 0.30
    p.drawRoundedRect(QRectF(x, y, path_w, path_h), s * 0.06, s * 0.06)
    p.drawLine(QPointF(x, y + s * 0.02), QPointF(x + path_w * 0.38, y))
    p.drawLine(QPointF(x + path_w * 0.38, y), QPointF(x + path_w * 0.62, y))
    # plus
    cx, cy = s * 0.78, s * 0.62
    r = s * 0.14
    p.drawLine(QPointF(cx - r, cy), QPointF(cx + r, cy))
    p.drawLine(QPointF(cx, cy - r), QPointF(cx, cy + r))
    return _finish(pm, p)


def note_icon(size: int = 24, color: str = "#ffffff") -> QIcon:
    """Eighth note - used for the logo and empty-art placeholder."""
    pm, p = _canvas(size)
    s = size
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    # note head
    p.drawEllipse(QRectF(s * 0.22, s * 0.62, s * 0.30, s * 0.22))
    # stem
    stem_w = s * 0.075
    p.drawRoundedRect(QRectF(s * 0.44, s * 0.18, stem_w, s * 0.55), stem_w * 0.5, stem_w * 0.5)
    # flag
    flag = QPolygonF(
        [
            QPointF(s * 0.44 + stem_w, s * 0.18),
            QPointF(s * 0.74, s * 0.26),
            QPointF(s * 0.74, s * 0.44),
            QPointF(s * 0.44 + stem_w, s * 0.36),
        ]
    )
    p.drawPolygon(flag)
    return _finish(pm, p)


def close_icon(size: int = 24, color: str = "#8a8a9e") -> QIcon:
    pm, p = _canvas(size)
    pen = _pen(QColor(color), size * 0.09)
    p.setPen(pen)
    s = size
    m = s * 0.30
    p.drawLine(QPointF(m, m), QPointF(s - m, s - m))
    p.drawLine(QPointF(s - m, m), QPointF(m, s - m))
    return _finish(pm, p)


def chevron_icon(size: int = 24, color: str = "#8a8a9e", direction: str = "left") -> QIcon:
    """Small chevron used by the sidebar hide/show toggle buttons."""
    pm, p = _canvas(size)
    pen = _pen(QColor(color), size * 0.10)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.setRenderHint(QPainter.Antialiasing, True)
    s = size
    if direction == "left":
        p.drawPolyline(
            QPolygonF(
                [
                    QPointF(s * 0.62, s * 0.26),
                    QPointF(s * 0.38, s * 0.50),
                    QPointF(s * 0.62, s * 0.74),
                ]
            )
        )
    else:
        p.drawPolyline(
            QPolygonF(
                [
                    QPointF(s * 0.38, s * 0.26),
                    QPointF(s * 0.62, s * 0.50),
                    QPointF(s * 0.38, s * 0.74),
                ]
            )
        )
    return _finish(pm, p)

def gear_icon(size: int = 24, color: str = "#e8e8f2") -> QIcon:
    """Settings gear glyph."""
    pm, p = _canvas(size)
    s = size
    pen = _pen(QColor(color), s * 0.09)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    # gear teeth: 8 short radial strokes around a ring
    import math as _math

    cx = cy = s / 2
    r_in = s * 0.20
    r_out = s * 0.34
    for i in range(8):
        a = _math.pi * 2 * i / 8
        x1 = cx + r_in * _math.cos(a)
        y1 = cy + r_in * _math.sin(a)
        x2 = cx + r_out * _math.cos(a)
        y2 = cy + r_out * _math.sin(a)
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
    p.drawEllipse(QRectF(cx - r_in, cy - r_in, 2 * r_in, 2 * r_in))
    # center hole
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    hole = s * 0.07
    p.drawEllipse(QRectF(cx - hole, cy - hole, 2 * hole, 2 * hole))
    return _finish(pm, p)


def disc_icon(size: int = 24, color: str = "#8a8a9e") -> QIcon:
    """Album-disc glyph for album-mode tree entries."""
    pm, p = _canvas(size)
    s = size
    pen = _pen(QColor(color), s * 0.08)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    cx = cy = s / 2
    r = s * 0.32
    p.drawEllipse(QRectF(cx - r, cy - r, 2 * r, 2 * r))
    hole = s * 0.07
    p.drawEllipse(QRectF(cx - hole, cy - hole, 2 * hole, 2 * hole))
    return _finish(pm, p)


def playlist_icon(size: int = 24, color: str = "#e8e8f2") -> QIcon:
    """List-with-play glyph for the Playlists tab."""
    pm, p = _canvas(size)
    s = size
    pen = _pen(QColor(color), s * 0.085)
    p.setPen(pen)
    # three list lines
    for fy in (0.30, 0.50, 0.70):
        p.drawLine(QPointF(s * 0.18, s * fy), QPointF(s * 0.58, s * fy))
    # small play triangle
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    p.drawPolygon(
        QPolygonF(
            [
                QPointF(s * 0.68, s * 0.38),
                QPointF(s * 0.86, s * 0.50),
                QPointF(s * 0.68, s * 0.62),
            ]
        )
    )
    return _finish(pm, p)
