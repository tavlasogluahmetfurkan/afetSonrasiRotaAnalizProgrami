"""Static line charts for the report, drawn with Qt so no plotting package is needed."""

from __future__ import annotations

import math
import os
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QImage, QPainter, QPen

# Light palette for print; validated for colour-blind separation on white. The orange and
# aqua sit below 3:1 contrast, so every line is named at its end and the report has tables.
COLORS = {
    "Dijkstra": "#257de0",
    "A*": "#f47230",
    "Greedy": "#00b894",
    "Held–Karp": "#6a4ce2",
}
TEXT, TEXT_MUTED, GRID, SURFACE = "#191919", "#666666", "#e3e3e3", "#ffffff"

WIDTH, HEIGHT, SCALE = 900, 520, 2  # logical pixels; saved at twice the size

_app = None


def _ensure_app() -> None:
    global _app
    if QGuiApplication.instance() is None:
        _app = QGuiApplication([])


def _font(size: float, bold: bool = False) -> QFont:
    font = QFont("Segoe UI")
    font.setPixelSize(round(size))
    font.setBold(bold)
    return font


def _nice_ticks(low: float, high: float, log: bool) -> List[float]:
    if log:
        first, last = math.floor(math.log10(low)), math.ceil(math.log10(high))
        return [10.0 ** power for power in range(first, last + 1)]
    step = 10 ** (math.floor(math.log10(max(high, 1e-12))) - 1)
    for factor in (1, 2, 5, 10, 20, 50):
        if high / (step * factor) <= 6:
            step *= factor
            break
    return [step * index for index in range(0, math.ceil(high / step - 1e-9) + 1)]


def line_chart(
    path: Path,
    title: str,
    subtitle: str,
    x_labels: Sequence[str],
    series: Dict[str, Sequence[Optional[float]]],
    y_title: str,
    log: bool = False,
    x_values: Optional[Sequence[float]] = None,
    y_format: Callable[[float], str] = lambda v: f"{v:g}",
) -> None:
    """One axis, 2 px lines, 8 px markers, names at the line ends, recessive grid.

    With x_values the points sit on a logarithmic x scale (for sizes such as 100 to
    50 000); otherwise they are evenly spaced.
    """

    _ensure_app()
    image = QImage(WIDTH * SCALE, HEIGHT * SCALE, QImage.Format.Format_ARGB32)
    image.setDevicePixelRatio(SCALE)
    image.fill(QColor(SURFACE))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    painter.setPen(QColor(TEXT))
    painter.setFont(_font(20, bold=True))
    painter.drawText(QPointF(32, 42), title)
    painter.setPen(QColor(TEXT_MUTED))
    painter.setFont(_font(14))
    painter.drawText(QPointF(32, 66), subtitle)

    def drawn(v: Optional[float]) -> bool:
        return v is not None and (v > 0 or not log)

    values = [v for points in series.values() for v in points if drawn(v)]
    low, high = min(values), max(values)
    ticks = _nice_ticks(low, high, log)
    if log:
        ticks = [t for t in ticks if t <= high * 10] or ticks
        y_low, y_high = math.log10(ticks[0]), math.log10(ticks[-1])
    else:
        y_low, y_high = 0.0, ticks[-1]

    label_font = _font(13)
    metrics = QFontMetricsF(label_font)
    left = 40 + max(metrics.horizontalAdvance(y_format(t)) for t in ticks)
    name_width = max(metrics.horizontalAdvance(name) for name in series) + 24
    plot = QRectF(left, 100, WIDTH - left - name_width - 24, HEIGHT - 100 - 64)

    def y_of(value: float) -> float:
        v = math.log10(value) if log else value
        return plot.bottom() - (v - y_low) / (y_high - y_low) * plot.height()

    def x_of(index: int) -> float:
        if len(x_labels) == 1:
            return plot.center().x()
        if x_values:
            first, last = math.log10(x_values[0]), math.log10(x_values[-1])
            share = (math.log10(x_values[index]) - first) / (last - first)
        else:
            share = index / (len(x_labels) - 1)
        return plot.left() + share * plot.width()

    painter.setFont(label_font)
    for tick in ticks:
        y = y_of(tick)
        painter.setPen(QPen(QColor(GRID), 1))
        painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
        painter.setPen(QColor(TEXT_MUTED))
        text = y_format(tick)
        painter.drawText(QPointF(plot.left() - 10 - metrics.horizontalAdvance(text), y + 4), text)
    for index, text in enumerate(x_labels):
        x = x_of(index)
        painter.drawText(QPointF(x - metrics.horizontalAdvance(text) / 2, plot.bottom() + 24), text)

    painter.save()
    painter.translate(16, plot.center().y() + metrics.horizontalAdvance(y_title) / 2)
    painter.rotate(-90)
    painter.drawText(QPointF(0, 0), y_title)
    painter.restore()

    for name, points in series.items():
        color = QColor(COLORS.get(name, TEXT))
        pen = QPen(color, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        known = [(x_of(i), y_of(v)) for i, v in enumerate(points) if drawn(v)]
        painter.setPen(pen)
        for (x1, y1), (x2, y2) in zip(known, known[1:]):
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        for x, y in known:
            painter.setPen(QPen(QColor(SURFACE), 2))  # surface ring keeps markers apart
            painter.setBrush(color)
            painter.drawEllipse(QPointF(x, y), 5, 5)
        if known:
            x, y = known[-1]
            painter.setPen(QColor(TEXT))
            painter.drawText(QPointF(x + 12, y + 5), name)

    painter.end()
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(str(path))
