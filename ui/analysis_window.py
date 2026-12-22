"""Algorithm comparison page with natively drawn charts (works offline)."""

from __future__ import annotations

from typing import List, Optional, Tuple

from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStackedLayout,
    QTableWidget,
    QTableWidgetItem,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from core.routing import Benchmark
from ui import theme


def label(text: str = "", role: str = "", wrap: bool = False) -> QLabel:
    widget = QLabel(text)
    widget.setProperty("role", role)
    widget.setWordWrap(wrap)
    return widget


class BarChart(QWidget):
    """Horizontal bars from a zero baseline; each bar carries its name and value."""

    BAR = 20
    ROW = 52

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._rows: List[Tuple[str, float, str]] = []
        self.setMouseTracking(True)

    def set_rows(self, rows: List[Tuple[str, float, str]]) -> None:
        self._rows = rows
        self.setFixedHeight(self.ROW * len(rows))
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        metrics = painter.fontMetrics()
        value_width = max((metrics.horizontalAdvance(text) for *_, text in self._rows), default=0)
        plot_width = self.width() - value_width - 12
        largest = max((value for _, value, _ in self._rows), default=0) or 1

        for index, (name, value, text) in enumerate(self._rows):
            top = index * self.ROW
            painter.setPen(QColor(theme.TEXT_MUTED))
            painter.drawText(0, top + metrics.ascent(), name)

            width = max(plot_width * value / largest, 3)
            bar = QRectF(0, top + 21, width, self.BAR)
            # Rounded at the data end, square at the baseline.
            shape = QPainterPath()
            shape.setFillRule(Qt.FillRule.WindingFill)
            shape.addRoundedRect(bar, 4, 4)
            shape.addRect(QRectF(0, bar.top(), min(width, 5) / 2, self.BAR))
            painter.fillPath(shape, QColor(theme.SERIES[name]))

            painter.setPen(QColor(theme.TEXT))
            baseline = bar.center().y() + (metrics.ascent() - metrics.descent()) / 2
            painter.drawText(int(width + 8), int(baseline), text)

        painter.setPen(QColor(theme.LINE))
        painter.drawLine(0, 16, 0, self.height())

    def mouseMoveEvent(self, event) -> None:
        row = int(event.position().y() // self.ROW)
        if 0 <= row < len(self._rows):
            name, _, text = self._rows[row]
            QToolTip.showText(event.globalPosition().toPoint(), f"{name}: {text}", self)


class AnalysisView(QWidget):
    """Compares the algorithms on the selected route."""

    back_requested = pyqtSignal()
    rerun_requested = pyqtSignal()

    CHARTS = (
        ("Ziyaret edilen düğüm", "Aramanın taradığı alan"),
        ("Hesaplama süresi", "15 çalıştırmanın ortancası"),
        ("En yüksek bellek", "Arama sırasında ayrılan bellek"),
    )

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._stack = QStackedLayout(self)
        self._stack.addWidget(self._build_empty())
        self._stack.addWidget(self._build_results())

    def _build_empty(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.addStretch()
        box.addWidget(label("Karşılaştırılacak rota yok", "title"), 0, Qt.AlignmentFlag.AlignHCenter)
        self._empty_text = label("", "muted")
        box.addWidget(self._empty_text, 0, Qt.AlignmentFlag.AlignHCenter)
        back = QPushButton("Haritaya dön")
        back.clicked.connect(self.back_requested)
        box.addSpacing(8)
        box.addWidget(back, 0, Qt.AlignmentFlag.AlignHCenter)
        box.addStretch()
        return page

    def _build_results(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(28, 24, 28, 24)
        box.setSpacing(16)

        header = QHBoxLayout()
        header.addWidget(label("Dijkstra ve A* aynı rotada", "title"), 1)
        rerun = QPushButton("Yeniden ölç")
        rerun.clicked.connect(self.rerun_requested)
        header.addWidget(rerun)
        box.addLayout(header)

        self._summary = label("", wrap=True)
        box.addWidget(self._summary)

        charts = QHBoxLayout()
        charts.setSpacing(16)
        self._charts = []
        for title, note in self.CHARTS:
            card = QFrame()
            card.setObjectName("card")
            card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
            inner = QVBoxLayout(card)
            inner.setContentsMargins(18, 16, 18, 10)
            inner.addWidget(label(title, "heading"))
            inner.addWidget(label(note, "muted", wrap=True))
            inner.addStretch()
            inner.addSpacing(10)
            chart = BarChart()
            inner.addWidget(chart)
            self._charts.append(chart)
            charts.addWidget(card, 1)
        box.addLayout(charts)

        self._table = QTableWidget(0, 5)
        self._table.setHorizontalHeaderLabels(
            ["Algoritma", "Düğüm", "Hesaplama (ms)", "Bellek (KB)", "Yoldaki süre"]
        )
        self._table.verticalHeader().hide()
        self._table.verticalHeader().setDefaultSectionSize(36)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self._table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._table.setShowGrid(False)
        self._table.setFixedHeight(114)
        box.addWidget(self._table)
        box.addStretch()
        return page

    def show_empty(self, reason: str) -> None:
        self._empty_text.setText(reason)
        self._stack.setCurrentIndex(0)

    def show_results(self, rows: List[Benchmark]) -> None:
        self._summary.setText(self._describe(rows))
        number = theme.format_number
        self._charts[0].set_rows([(r.algorithm, r.visited, number(r.visited)) for r in rows])
        self._charts[1].set_rows(
            [(r.algorithm, r.time_ms, f"{number(r.time_ms, 2)} ms") for r in rows]
        )
        self._charts[2].set_rows(
            [(r.algorithm, r.memory_kb, f"{number(r.memory_kb)} KB") for r in rows]
        )

        self._table.setRowCount(len(rows))
        for row, r in enumerate(rows):
            cells = (
                r.algorithm,
                number(r.visited),
                number(r.time_ms, 2),
                number(r.memory_kb),
                theme.format_duration(r.duration_s),
            )
            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)
                side = Qt.AlignmentFlag.AlignLeft if column == 0 else Qt.AlignmentFlag.AlignRight
                item.setTextAlignment(side | Qt.AlignmentFlag.AlignVCenter)
                self._table.setItem(row, column, item)
        for column in range(self._table.columnCount()):
            side = Qt.AlignmentFlag.AlignLeft if column == 0 else Qt.AlignmentFlag.AlignRight
            self._table.horizontalHeaderItem(column).setTextAlignment(
                side | Qt.AlignmentFlag.AlignVCenter
            )
        self._stack.setCurrentIndex(1)

    @staticmethod
    def _describe(rows: List[Benchmark]) -> str:
        dijkstra, astar = rows
        if not dijkstra.success:
            return (
                "Hedefe açık yol yok. İki algoritma da ulaşabildiği bütün düğümleri taradı, "
                "bu yüzden A* burada avantaj sağlamaz."
            )

        def change(new: float, old: float) -> Optional[int]:
            return round((new / old - 1) * 100) if old else None

        nodes, speed = change(astar.visited, dijkstra.visited), change(astar.time_ms, dijkstra.time_ms)
        text = "İki algoritma da aynı sürede varan en hızlı rotayı buldu. "
        if nodes:
            text += f"A*, Dijkstra'dan %{abs(nodes)} daha {'az' if nodes < 0 else 'çok'} düğüm ziyaret etti"
        else:
            text += "İkisi de aynı sayıda düğüm ziyaret etti"
        if speed and abs(speed) >= 5:  # smaller gaps are measurement noise
            text += f" ve %{abs(speed)} daha {'kısa' if speed < 0 else 'uzun'} sürede hesapladı."
        else:
            text += " ve neredeyse aynı sürede hesapladı."
        if speed and speed >= 5 and nodes and nodes < 0:
            text += (
                " A* her düğüm için hedefe uzaklık da hesaplar; kısa rotalarda bu ek iş "
                "daha az düğüm gezmenin kazancını aşabilir."
            )
        return text
