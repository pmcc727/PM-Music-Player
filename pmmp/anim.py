"""Subtle UI animation helpers.

Design rule: *entrances* animate (fade / slide in), *exits* stay instant, so
synchronous visibility checks in tests and snappy feel are both preserved.
Everything can be switched off globally (Settings → "Subtle animations");
when off, every helper is a no-op that just shows the widget.
"""

from __future__ import annotations

from PySide6.QtCore import QPropertyAnimation, QEasingCurve
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

_enabled = True
# QPropertyAnimation objects are GC'd when unreferenced; keep them alive
# until they finish.
_keepalive: list = []
# one running animation per widget id, so rapid refreshes cancel instead of
# stacking competing animations on the same property
_running: dict = {}


def set_enabled(enabled: bool) -> None:
    global _enabled
    _enabled = bool(enabled)


def enabled() -> bool:
    return _enabled


def _keep(obj) -> None:
    _keepalive.append(obj)
    if len(_keepalive) > 64:
        del _keepalive[: 32]


def _opacity_effect(widget: QWidget) -> QGraphicsOpacityEffect:
    eff = widget.graphicsEffect()
    if eff is None:
        eff = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(eff)
    return eff


def _start(widget, anim) -> None:
    prev = _running.pop(id(widget), None)
    if prev is not None:
        prev.stop()
    _running[id(widget)] = anim

    def done():
        _running.pop(id(widget), None)

    anim.finished.connect(done)
    _keep(anim)
    anim.start()


def fade_in(widget, ms: int = 260) -> None:
    """Fade a widget in from transparent (instant when disabled)."""
    if widget is None:
        return
    if not _enabled or ms <= 0:
        widget.setGraphicsEffect(None)
        return
    eff = _opacity_effect(widget)
    eff.setOpacity(0.0)
    anim = QPropertyAnimation(eff, b"opacity")
    anim.setDuration(ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.OutCubic)

    def done():
        widget.setGraphicsEffect(None)

    anim.finished.connect(done)
    _start(widget, anim)


def slide_open(widget, ms: int = 240) -> None:
    """Grow a widget's height open (0 → natural), then release the cap.
    Instant when disabled."""
    if widget is None:
        return
    if not _enabled or ms <= 0:
        widget.setMaximumHeight(16777215)
        widget.setVisible(True)
        return
    target = max(1, widget.sizeHint().height())
    widget.setMaximumHeight(0)
    widget.setVisible(True)
    anim = QPropertyAnimation(widget, b"maximumHeight")
    anim.setDuration(ms)
    anim.setStartValue(0)
    anim.setEndValue(target)
    anim.setEasingCurve(QEasingCurve.OutCubic)

    def done():
        widget.setMaximumHeight(16777215)

    anim.finished.connect(done)
    _start(widget, anim)
