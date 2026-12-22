"""Colours, stylesheet, and Turkish number formatting shared by the interface."""

from __future__ import annotations

# Surfaces and text
GROUND = "#171b1f"
PANEL = "#1f2429"
RAISED = "#2b3138"
RAISED_HOVER = "#353c44"
LINE = "#3a424a"
TEXT = "#e9ecee"
TEXT_MUTED = "#a3adb6"

# Map
BUILDING = "#3d4f60"
BUILDING_EDGE = "#5f7890"
ROAD_MAJOR = "#a3abb2"
ROAD_MINOR = "#7b848c"
ROAD_FOOT = "#565e66"
ROUTE = "#4cb8ff"
BASELINE = "#b4bdc5"
DAMAGE = "#eb6263"  # heavy: closed to everyone
LIGHT_DAMAGE = "#ffd23f"  # light: passable on foot only

# Interface accents
ACCENT = ROUTE
ACCENT_HOVER = "#86cfff"
ON_ACCENT = "#06202f"

# Chart series. Validated for colour-blind separation on PANEL.
SERIES = {"Dijkstra": "#3987e5", "A*": "#d95926", "Greedy": "#00a888", "Held–Karp": "#9887ef"}

STYLESHEET = f"""
* {{ font-family: "Segoe UI"; font-size: 13px; color: {TEXT}; }}
QMainWindow, #content {{ background: {GROUND}; }}
#panel, #panelScroll {{ background: {PANEL}; border: none; }}
#panelScroll {{ border-right: 1px solid {LINE}; }}

QLabel {{ background: transparent; }}
QLabel[role="title"] {{ font-size: 18px; font-weight: 600; }}
QLabel[role="heading"] {{ font-size: 14px; font-weight: 600; }}
QLabel[role="muted"] {{ color: {TEXT_MUTED}; }}
QLabel[role="figure"] {{ font-size: 30px; font-weight: 600; }}
QLabel[role="warning"] {{
    background: #3a2527; border: 1px solid {DAMAGE}; border-radius: 6px; padding: 8px;
}}

QPushButton {{
    background: {RAISED}; border: 1px solid {LINE}; border-radius: 6px;
    padding: 7px 12px; min-height: 18px;
}}
QPushButton:hover {{ background: {RAISED_HOVER}; }}
QPushButton:pressed {{ background: {LINE}; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: #6f7983; background: {PANEL}; }}
QPushButton:checked {{ background: {TEXT}; border-color: {TEXT}; color: {GROUND}; }}
QPushButton[role="primary"] {{
    background: {ACCENT}; border-color: {ACCENT}; color: {ON_ACCENT};
    font-size: 14px; font-weight: 600; padding: 10px 12px;
}}
QPushButton[role="primary"]:hover {{ background: {ACCENT_HOVER}; }}
QPushButton[role="primary"]:focus {{ border-color: {TEXT}; }}
QPushButton[role="primary"]:disabled {{
    background: {RAISED}; border-color: {LINE}; color: #6f7983;
}}
QPushButton[role="heavy"]:checked {{
    background: {DAMAGE}; border-color: {DAMAGE}; color: #1d0b0b; font-weight: 600;
}}
QPushButton[role="light"]:checked {{
    background: {LIGHT_DAMAGE}; border-color: {LIGHT_DAMAGE}; color: #1f1a05; font-weight: 600;
}}
QPushButton[segment="first"] {{ border-top-right-radius: 0; border-bottom-right-radius: 0; }}
QPushButton[segment="last"] {{
    border-top-left-radius: 0; border-bottom-left-radius: 0; border-left: none;
}}

QLineEdit {{
    background: {GROUND}; border: 1px solid {LINE}; border-radius: 6px; padding: 7px 8px;
    min-height: 18px;
    selection-background-color: {ACCENT}; selection-color: {ON_ACCENT};
}}
QLineEdit:focus {{ border-color: {ACCENT}; }}

QPlainTextEdit {{
    background: {GROUND}; border: 1px solid {LINE}; border-radius: 6px; padding: 4px;
    color: {TEXT_MUTED}; font-size: 12px;
}}

#card {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 8px; }}
#overlay {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 8px; }}
#divider {{ background: {LINE}; max-height: 1px; min-height: 1px; border: none; }}
#attribution {{ color: {TEXT_MUTED}; font-size: 11px; }}

QTableWidget {{
    background: {PANEL}; border: 1px solid {LINE}; border-radius: 8px; gridline-color: {LINE};
}}
QTableWidget::item {{ padding: 0 10px; border: none; }}
QHeaderView::section {{
    background: {PANEL}; color: {TEXT_MUTED}; border: none;
    border-bottom: 1px solid {LINE}; padding: 8px 10px;
}}

QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 5px; min-height: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QToolTip {{ background: {RAISED}; color: {TEXT}; border: 1px solid {LINE}; padding: 4px; }}
"""


def format_number(value: float, decimals: int = 0) -> str:
    """1234.5 -> '1.234,5' (Turkish separators)."""

    text = f"{value:,.{decimals}f}"
    return text.translate(str.maketrans(",.", ".,"))


def format_distance(meters: float) -> str:
    if round(meters) >= 1000:
        return f"{format_number(meters / 1000, 2)} km"
    return f"{format_number(meters)} m"


def format_duration(seconds: float) -> str:
    """45 -> '45 sn', 260 -> '4 dk 20 sn', 4000 -> '1 sa 7 dk'."""

    seconds = round(seconds)
    if seconds < 60:
        return f"{seconds} sn"
    if seconds < 600:
        minutes, rest = divmod(seconds, 60)
        return f"{minutes} dk {rest} sn" if rest else f"{minutes} dk"
    minutes = round(seconds / 60)
    if minutes < 60:
        return f"{minutes} dk"
    hours, rest = divmod(minutes, 60)
    return f"{hours} sa {rest} dk" if rest else f"{hours} sa"
