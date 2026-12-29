"""PMMP stylesheet engine.

Themes are palette dicts; the QSS template is rendered from the active palette
at runtime so themes (and a custom accent color) can be switched live and
persisted.
"""

from __future__ import annotations

from PySide6.QtGui import QColor

# --------------------------------------------------------------------- themes

THEMES: dict[str, dict[str, str]] = {
    "Violet": {  # the classic PMMP look
        "BG": "#0e0e15",
        "PANEL": "#15151f",
        "PANEL_2": "#1b1b28",
        "BORDER": "#26263a",
        "TEXT": "#ececf4",
        "TEXT_DIM": "#8a8aa0",
        "ACCENT": "#8b5cf6",
        "ACCENT_2": "#22d3ee",
        "HOVER": "#20202e",
        "SELECTED": "#2a2140",
        "GROOVE": "#2b2b3d",
        "SCROLL": "#2e2e42",
        "SCROLL_HOVER": "#3d3d58",
        "DISABLED": "#2b2b3d",
        "PRESSED": "#14141e",
    },
    "Midnight": {
        "BG": "#0a0e1a",
        "PANEL": "#0f1526",
        "PANEL_2": "#151d33",
        "BORDER": "#22304d",
        "TEXT": "#e6ecf7",
        "TEXT_DIM": "#7f8cab",
        "ACCENT": "#3b82f6",
        "ACCENT_2": "#38bdf8",
        "HOVER": "#182138",
        "SELECTED": "#1c2a4a",
        "GROOVE": "#243049",
        "SCROLL": "#26334f",
        "SCROLL_HOVER": "#33456b",
        "DISABLED": "#243049",
        "PRESSED": "#0c1120",
    },
    "Forest": {
        "BG": "#0c1210",
        "PANEL": "#111a16",
        "PANEL_2": "#17231d",
        "BORDER": "#24382e",
        "TEXT": "#e8f2ec",
        "TEXT_DIM": "#84a091",
        "ACCENT": "#10b981",
        "ACCENT_2": "#a3e635",
        "HOVER": "#182720",
        "SELECTED": "#1d3529",
        "GROOVE": "#25392f",
        "SCROLL": "#274034",
        "SCROLL_HOVER": "#35594a",
        "DISABLED": "#25392f",
        "PRESSED": "#0a0f0d",
    },
    "Sunset": {
        "BG": "#150e12",
        "PANEL": "#1e1418",
        "PANEL_2": "#281a20",
        "BORDER": "#3d2830",
        "TEXT": "#f7ecec",
        "TEXT_DIM": "#a68a90",
        "ACCENT": "#fb7185",
        "ACCENT_2": "#fbbf24",
        "HOVER": "#2c1e24",
        "SELECTED": "#3a232c",
        "GROOVE": "#3a2830",
        "SCROLL": "#3f2c34",
        "SCROLL_HOVER": "#57404a",
        "DISABLED": "#3a2830",
        "PRESSED": "#120b0e",
    },
    "Light": {
        "BG": "#f4f4f7",
        "PANEL": "#ffffff",
        "PANEL_2": "#e9e9ef",
        "BORDER": "#d7d7e0",
        "TEXT": "#1b1b22",
        "TEXT_DIM": "#6d6d7d",
        "ACCENT": "#7c3aed",
        "ACCENT_2": "#0891b2",
        "HOVER": "#e2e2ea",
        "SELECTED": "#e4dcfa",
        "GROOVE": "#d2d2dc",
        "SCROLL": "#c9c9d4",
        "SCROLL_HOVER": "#b3b3c2",
        "DISABLED": "#e0e0e8",
        "PRESSED": "#f0f0f5",
    },
}

_state_name = "Midnight"
_state_accent: str | None = None  # custom accent override (hex or None)
_palette: dict[str, str] = dict(THEMES["Midnight"])


def _rgba(hex_color: str, alpha: float) -> str:
    c = QColor(hex_color)
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha})"


def _lighten(hex_color: str, amount: float) -> str:
    c = QColor(hex_color)
    hsl = c.getHslF()
    c.setHslF(hsl[0], min(1.0, hsl[1] * 1.05), min(1.0, hsl[2] + amount))
    return c.name()


def _rotate_hue(hex_color: str, degrees: float) -> str:
    c = QColor(hex_color)
    hsl = c.getHslF()
    c.setHslF((hsl[0] + degrees / 360.0) % 1.0, hsl[1], hsl[2])
    return c.name()


def palette() -> dict[str, str]:
    """The currently active palette (mutable copy — do not modify in place)."""
    return dict(_palette)


def theme_name() -> str:
    return _state_name


def custom_accent() -> str | None:
    return _state_accent


def set_theme(name: str, accent: str | None = None) -> None:
    """Activate a theme preset, optionally overriding the accent color."""
    global _state_name, _state_accent, _palette
    base = THEMES.get(name) or THEMES["Midnight"]
    _state_name = name if name in THEMES else "Midnight"
    _state_accent = accent
    pal = dict(base)
    if accent:
        pal["ACCENT"] = accent
        # derive a pleasing secondary from the custom accent
        pal["ACCENT_2"] = _rotate_hue(accent, 55)
        pal["SELECTED"] = _rgba(accent, 0.22) if base["BG"] == THEMES["Violet"]["BG"] else _mix(pal["BG"], accent, 0.18)
    _palette = pal


def _mix(a: str, b: str, t: float) -> str:
    ca, cb = QColor(a), QColor(b)
    r = round(ca.red() + (cb.red() - ca.red()) * t)
    g = round(ca.green() + (cb.green() - ca.green()) * t)
    bl = round(ca.blue() + (cb.blue() - ca.blue()) * t)
    return QColor(r, g, bl).name()


# --------------------------------------------------------------------- QSS


def qss() -> str:
    """Render the full stylesheet for the active palette."""
    p = _palette
    ACCENT = p["ACCENT"]
    ACCENT_2 = p["ACCENT_2"]
    accent_grad = (
        "qlineargradient(x1:0, y1:0, x2:1, y2:1, "
        f"stop:0 {ACCENT}, stop:1 {ACCENT_2})"
    )
    accent_grad_h = (
        "qlineargradient(x1:0, y1:0, x2:1, y2:0, "
        f"stop:0 {ACCENT}, stop:1 {ACCENT_2})"
    )
    accent_grad_hh = (
        "qlineargradient(x1:0, y1:0, x2:1, y2:0, "
        f"stop:0 {_lighten(ACCENT, 0.08)}, stop:1 {_lighten(ACCENT_2, 0.08)})"
    )
    return f"""
* {{
    outline: none;
    color: {p['TEXT']};
    selection-background-color: {ACCENT};
    selection-color: #ffffff;
}}

QMainWindow, QDialog {{
    background: {p['BG']};
}}

QWidget#Sidebar {{
    background: {p['PANEL']};
    border-right: 1px solid {p['BORDER']};
}}

QWidget#QueueSidebar {{
    background: {p['PANEL']};
    border-left: 1px solid {p['BORDER']};
}}

QTabWidget#RightTabs::pane {{
    border: none;
}}

QTabWidget#RightTabs QTabBar {{
    background: {p['PANEL']};
}}

QTabWidget#RightTabs QTabBar::tab {{
    background: transparent;
    color: {p['TEXT_DIM']};
    padding: 7px 16px;
    border: none;
    border-bottom: 2px solid transparent;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 1px;
}}

QTabWidget#RightTabs QTabBar::tab:selected {{
    color: {p['TEXT']};
    border-bottom: 2px solid {ACCENT};
}}

QTabWidget#RightTabs QTabBar::tab:hover {{
    color: {p['TEXT']};
}}

QListWidget#PlaylistList {{
    background: transparent;
    border: none;
    padding: 4px 8px;
}}

QListWidget#PlaylistList::item {{
    padding: 6px 8px;
    border-radius: 8px;
    color: {p['TEXT_DIM']};
}}

QListWidget#PlaylistList::item:hover {{
    background: {p['HOVER']};
    color: {p['TEXT']};
}}

QListWidget#PlaylistList::item:selected {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {_rgba(ACCENT, 0.35)}, stop:1 {_rgba(ACCENT_2, 0.20)});
    color: {p['TEXT']};
}}

QWidget#PlaylistBanner {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {_rgba(ACCENT, 0.32)}, stop:1 {_rgba(ACCENT_2, 0.14)});
    border-bottom: 1px solid {p['BORDER']};
}}

QLabel#PlaylistBannerTitle {{
    font-size: 20px;
    font-weight: 800;
    color: {p['TEXT']};
}}

QLabel#PlaylistBannerSub {{
    font-size: 11px;
    color: {p['TEXT_DIM']};
    letter-spacing: 1px;
}}

QWidget#PlayerBar {{
    background: {p['PANEL']};
    border-top: 1px solid {p['BORDER']};
}}

QLabel {{
    background: transparent;
    color: {p['TEXT']};
    font-size: 13px;
}}

QLabel#AppName {{
    font-size: 19px;
    font-weight: 800;
    letter-spacing: 1px;
    color: {p['TEXT']};
}}

QLabel#AppTag {{
    font-size: 11px;
    color: {p['TEXT_DIM']};
    letter-spacing: 2px;
}}

QLabel#SectionTitle {{
    font-size: 11px;
    font-weight: 700;
    color: {p['TEXT_DIM']};
    letter-spacing: 2px;
    padding: 14px 16px 6px 16px;
}}

QLabel#TrackTitle {{
    font-size: 14px;
    font-weight: 700;
}}

QLabel#TrackArtist {{
    font-size: 12px;
    color: {p['TEXT_DIM']};
}}

QLabel#TimeLabel {{
    font-size: 11px;
    color: {p['TEXT_DIM']};
}}

QLabel#StatusDim {{
    color: {p['TEXT_DIM']};
    font-size: 12px;
}}

/* ---------- sidebar directory list ---------- */

QTreeWidget#SourceList {{
    background: transparent;
    border: none;
    padding: 4px 8px;
}}

QTreeWidget#SourceList::item {{
    padding: 7px 10px;
    margin: 1px 6px;
    border-radius: 8px;
    color: {p['TEXT_DIM']};
    font-size: 13px;
}}

/* Row backgrounds for the tree are painted by SourceTree itself (full row
   width, including the branch/arrow column) — see widgets.SourceTree.
   The transparent backgrounds here suppress Fusion's default (mis-aligned)
   item backgrounds for the hover/selected states. */
QTreeWidget#SourceList::item:hover {{
    background: transparent;
    color: {p['TEXT']};
}}

QTreeWidget#SourceList::item:selected {{
    background: transparent;
    color: {p['TEXT']};
}}

/* ---------- queue sidebar ---------- */

QListWidget#QueueList {{
    background: transparent;
    border: none;
    padding: 4px 8px;
}}

/* Queue rows are painted by QueueItemDelegate (two-line layout: big title,
   artist underneath, roomy spacing) — see widgets.QueueItemDelegate. */

/* ---------- search ---------- */

QLineEdit#SearchBox {{
    background: {p['PANEL_2']};
    border: 1px solid {p['BORDER']};
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 13px;
    color: {p['TEXT']};
}}

QLineEdit#SearchBox:focus {{
    border: 1px solid {ACCENT};
}}

/* ---------- buttons ---------- */

QPushButton {{
    background: {p['PANEL_2']};
    border: 1px solid {p['BORDER']};
    border-radius: 10px;
    padding: 8px 14px;
    font-size: 13px;
    font-weight: 600;
    color: {p['TEXT']};
}}

QPushButton:hover {{
    background: {p['HOVER']};
    border-color: {_lighten(p['BORDER'], 0.06)};
}}

QPushButton:pressed {{
    background: {p['PRESSED']};
}}

QPushButton#AccentButton {{
    background: {accent_grad_h};
    border: none;
    color: #ffffff;
}}

QPushButton#AccentButton:hover {{
    background: {accent_grad_hh};
}}

QPushButton#GhostButton {{
    background: transparent;
    border: none;
    border-radius: 20px;
    padding: 6px;
}}

QPushButton#GhostButton:hover {{
    background: {p['HOVER']};
}}

QPushButton#GhostButton:checked {{
    background: {_rgba(ACCENT, 0.22)};
}}

QPushButton#PlayButton {{
    background: {accent_grad};
    border: none;
    border-radius: 24px;
}}

QPushButton#PlayButton:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {_lighten(ACCENT, 0.10)}, stop:1 {_lighten(ACCENT_2, 0.10)});
}}

QPushButton#PlayButton:pressed {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {_mix(ACCENT, '#000000', 0.2)}, stop:0.99 {_mix(ACCENT_2, '#000000', 0.2)});
}}

QPushButton#PlayButton:disabled {{
    background: {p['DISABLED']};
}}

/* ---------- track table ---------- */

QTableView#TrackTable {{
    background: {p['BG']};
    border: none;
    alternate-background-color: {_mix(p['BG'], p['PANEL'], 0.35)};
    gridline-color: transparent;
}}

QTableView#TrackTable::item {{
    padding: 0px 8px;
    border: none;
    font-size: 13px;
}}

QTableView#TrackTable QLineEdit {{
    background: {p['PANEL_2']};
    selection-background-color: {ACCENT};
}}

QHeaderView {{
    background: {p['BG']};
    border: none;
}}

QHeaderView::section {{
    background: {p['BG']};
    color: {p['TEXT_DIM']};
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1px;
    padding: 8px;
    border: none;
    border-bottom: 1px solid {p['BORDER']};
}}

QHeaderView::section:hover {{
    color: {p['TEXT']};
}}

QTableCornerButton::section {{
    background: {p['BG']};
    border: none;
}}

/* ---------- sliders ---------- */

QSlider#SeekSlider {{
    background: transparent;
    border: none;
}}

QSlider#VolumeSlider {{
    background: transparent;
    border: none;
}}

QSlider::groove:horizontal {{
    height: 4px;
    border-radius: 2px;
    background: {p['GROOVE']};
}}

QSlider::sub-page:horizontal {{
    background: {accent_grad_h};
    border-radius: 2px;
}}

QSlider::handle:horizontal {{
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 6px;
    background: #ffffff;
}}

QSlider::handle:horizontal:hover {{
    background: {ACCENT_2};
}}

/* ---------- scrollbars ---------- */

QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: {p['SCROLL']};
    border-radius: 4px;
    min-height: 30px;
}}

QScrollBar::handle:vertical:hover {{
    background: {p['SCROLL_HOVER']};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}

QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    margin: 2px;
}}

QScrollBar::handle:horizontal {{
    background: {p['SCROLL']};
    border-radius: 4px;
    min-width: 30px;
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}

QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: transparent;
}}

/* ---------- menus / tooltips / status ---------- */

QMenu {{
    background: {p['PANEL_2']};
    border: 1px solid {p['BORDER']};
    border-radius: 10px;
    padding: 6px;
}}

QMenu::item {{
    padding: 7px 18px;
    border-radius: 6px;
    font-size: 13px;
}}

QMenu::item:selected {{
    background: {_rgba(ACCENT, 0.30)};
}}

QToolTip {{
    background: {p['PANEL_2']};
    color: {p['TEXT']};
    border: 1px solid {p['BORDER']};
    border-radius: 6px;
    padding: 6px 8px;
}}

QStatusBar {{
    background: {p['PANEL']};
    border-top: 1px solid {p['BORDER']};
    color: {p['TEXT_DIM']};
    font-size: 12px;
}}

QStatusBar::item {{
    border: none;
}}

QStatusBar QLabel {{
    color: {p['TEXT_DIM']};
    font-size: 12px;
}}

QProgressBar {{
    background: {p['PANEL_2']};
    border: none;
    border-radius: 4px;
    height: 8px;
    text-align: center;
}}

QProgressBar::chunk {{
    border-radius: 4px;
    background: {accent_grad_h};
}}
"""


def __getattr__(name):
    # backwards compat: `from .style import QSS`
    if name == "QSS":
        return qss()
    raise AttributeError(name)