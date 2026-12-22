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

from core.algorithms import INF
from core.routing import Benchmark
from core.tour import TourBenchmark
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


Chart = Tuple[str, str, List[Tuple[str, float, str]]]  # title, note, (name, value, text)


class AnalysisView(QWidget):
    """Compares algorithms that solve the same problem: three charts and a table."""

    back_requested = pyqtSignal()
    rerun_requested = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._stack = QStackedLayout(self)
        self._stack.addWidget(self._build_empty())
        self._stack.addWidget(self._build_results())

    def _build_empty(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.addStretch()
        box.addWidget(label("Karşılaştırılacak sonuç yok", "title"), 0, Qt.AlignmentFlag.AlignHCenter)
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
        self._title = label("", "title")
        header.addWidget(self._title, 1)
        rerun = QPushButton("Yeniden ölç")
        rerun.clicked.connect(self.rerun_requested)
        header.addWidget(rerun)
        box.addLayout(header)

        self._summary = label("", wrap=True)
        box.addWidget(self._summary)

        charts = QHBoxLayout()
        charts.setSpacing(16)
        self._charts = []
        for _ in range(3):
            card = QFrame()
            card.setObjectName("card")
            card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
            inner = QVBoxLayout(card)
            inner.setContentsMargins(18, 16, 18, 10)
            heading, note, chart = label("", "heading"), label("", "muted", wrap=True), BarChart()
            for widget in (heading, note):
                inner.addWidget(widget)
            inner.addStretch()
            inner.addSpacing(10)
            inner.addWidget(chart)
            self._charts.append((heading, note, chart))
            charts.addWidget(card, 1)
        box.addLayout(charts)

        self._table = QTableWidget(0, 0)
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

    def show_comparison(
        self, title: str, summary: str, charts: List[Chart], headers: List[str], rows: List[List[str]]
    ) -> None:
        self._title.setText(title)
        self._summary.setText(summary)
        for (heading, note, chart), (chart_title, chart_note, bars) in zip(self._charts, charts):
            heading.setText(chart_title)
            note.setText(chart_note)
            chart.set_rows(bars)

        self._table.clear()
        self._table.setColumnCount(len(headers))
        self._table.setRowCount(len(rows))
        self._table.setHorizontalHeaderLabels(headers)
        for row, cells in enumerate(rows):
            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setTextAlignment(self._alignment(column))
                self._table.setItem(row, column, item)
        for column in range(len(headers)):
            self._table.horizontalHeaderItem(column).setTextAlignment(self._alignment(column))
        self._stack.setCurrentIndex(1)

    @staticmethod
    def _alignment(column: int) -> Qt.AlignmentFlag:
        side = Qt.AlignmentFlag.AlignLeft if column == 0 else Qt.AlignmentFlag.AlignRight
        return side | Qt.AlignmentFlag.AlignVCenter

    # --- Path search: Dijkstra and A* -------------------------------------

    def show_results(self, rows: List[Benchmark]) -> None:
        number = theme.format_number
        self.show_comparison(
            "Dijkstra ve A* aynı rotada",
            self._describe(rows),
            [
                ("Ziyaret edilen düğüm", "Aramanın taradığı alan",
                 [(r.algorithm, r.visited, number(r.visited)) for r in rows]),
                ("Hesaplama süresi", "15 çalıştırmanın ortancası",
                 [(r.algorithm, r.time_ms, f"{number(r.time_ms, 2)} ms") for r in rows]),
                ("En yüksek bellek", "Arama sırasında ayrılan bellek",
                 [(r.algorithm, r.memory_kb, f"{number(r.memory_kb)} KB") for r in rows]),
            ],
            ["Algoritma", "Düğüm", "Hesaplama (ms)", "Bellek (KB)", "Yoldaki süre"],
            [
                [r.algorithm, number(r.visited), number(r.time_ms, 2), number(r.memory_kb),
                 theme.format_duration(r.duration_s)]
                for r in rows
            ],
        )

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

    # --- Visiting order: Greedy and Held-Karp -----------------------------

    def show_tour_results(self, rows: List[TourBenchmark], sites: int, note: Optional[str]) -> None:
        number = theme.format_number
        reachable = [r for r in rows if r.duration_s < INF]
        best = min((r.duration_s for r in reachable), default=INF)

        def gap(r: TourBenchmark) -> str:
            if r.duration_s == INF:
                return "Sıra bulunamadı"
            return f"%{number((r.duration_s / best - 1) * 100, 1)}" if best else "%0"

        self.show_comparison(
            f"Greedy ve Held–Karp: {sites} enkaz noktası",
            self._describe_tour(rows, note),
            [
                ("Toplam yol süresi", "Bulunan sıranın süresi; kısa olan daha iyi",
                 [(r.method, r.duration_s, theme.format_duration(r.duration_s)) for r in reachable]),
                ("Hesaplama süresi", "5 çalıştırmanın ortancası",
                 [(r.method, r.time_ms, f"{number(r.time_ms, 3)} ms") for r in rows]),
                ("En yüksek bellek", "Hesap sırasında ayrılan bellek",
                 [(r.method, r.memory_kb, f"{number(r.memory_kb, 1)} KB") for r in rows]),
            ],
            ["Yöntem", "Toplam süre", "Optimale uzaklık", "Hesaplama (ms)", "Bellek (KB)"],
            [
                [r.method,
                 theme.format_duration(r.duration_s) if r.duration_s < INF else "—",
                 gap(r), number(r.time_ms, 3), number(r.memory_kb, 1)]
                for r in rows
            ],
        )

    @staticmethod
    def _describe_tour(rows: List[TourBenchmark], note: Optional[str]) -> str:
        by_name = {r.method: r for r in rows}
        greedy, exact = by_name.get("Greedy"), by_name.get("Held–Karp")
        if exact is None:
            return note or ""
        if exact.duration_s == INF:
            return "Bütün noktaları dolaşan bir sıra yok; bazı noktalar arasında açık yol bulunmuyor."
        text = "Held–Karp bütün olası sıraları dinamik programlamayla tarayıp en kısa olanı buldu. "
        if greedy.duration_s == INF:
            text += "Greedy her adımda en yakın noktaya gittiği için bir çıkmaza girdi ve sırayı tamamlayamadı."
        elif greedy.duration_s - exact.duration_s < 0.5:
            text += "Greedy her adımda en yakın noktaya giderek bu kez de en iyi sırayı buldu."
        else:
            extra = theme.format_duration(greedy.duration_s - exact.duration_s)
            text += f"Greedy'nin sırası {extra} daha uzun sürüyor; en yakın noktaya gitmek her zaman en iyisi değil."
        speed = exact.time_ms / greedy.time_ms if greedy.time_ms else 0
        if speed >= 2:
            text += f" Buna karşılık Held–Karp {theme.format_number(speed)} kat daha uzun hesapladı."
        return text
