"""Main window wiring map, controls, and routing."""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple, Union

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from config import (
    DAMAGE_RADIUS_M,
    DEFAULT_LOCATION,
    MAX_SITES,
    RANDOM_DAMAGE_COUNT,
    WINDOW_SIZE,
    WINDOW_TITLE,
)
from core.algorithms import ALGORITHMS, ANY_DAMAGE, HEAVY, INF, LIGHT
from core.data_manager import MAX_SNAP_DISTANCE_M, RoadNetwork, Snap
from core.routing import Route, benchmark, plan_route
from core.tour import ORDERINGS, Tour, benchmark_tour, plan_tour
from ui import theme
from ui.analysis_window import AnalysisView, label
from ui.loader import MapLoader
from ui.map_canvas import InteractiveMap

START, END = "A", "B"
SITE = "site"  # picking mode for rescue sites
PANEL_WIDTH = 340
PANEL_TEXT_WIDTH = PANEL_WIDTH - 2 * 18 - 12  # minus margins and scroll bar
POINT_NAMES = {START: "Başlangıç", END: "Bitiş"}
DAMAGE_NAMES = {HEAVY: "Ağır hasar", LIGHT: "Az hasar"}


def divider() -> QFrame:
    line = QFrame()
    line.setObjectName("divider")
    return line


def segmented(names) -> Tuple[QHBoxLayout, QButtonGroup]:
    """Two joined buttons of which exactly one is on."""

    row = QHBoxLayout()
    row.setSpacing(0)
    group = QButtonGroup()
    for index, name in enumerate(names):
        button = QPushButton(name)
        button.setCheckable(True)
        button.setChecked(index == 0)
        button.setProperty("segment", "first" if index == 0 else "last")
        group.addButton(button, index)
        row.addWidget(button, 1)
    return row, group


class OperationWindow(QMainWindow):
    """Control panel on the left; map or analysis on the right."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(WINDOW_TITLE)
        self.setStyleSheet(theme.STYLESHEET)
        self.resize(*WINDOW_SIZE)
        self.setMinimumSize(960, 600)

        self.network: Optional[RoadNetwork] = None
        self.points: Dict[str, Tuple[float, float]] = {}
        self.route: Optional[Route] = None
        self.sites: List[Tuple[float, float]] = []
        self.tour: Optional[Tour] = None
        self._mode: Union[str, int, None] = None  # START, END, SITE, HEAVY, LIGHT or None

        content = QWidget()
        content.setObjectName("content")
        layout = QHBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_panel())
        layout.addWidget(self._build_pages(), 1)
        self.setCentralWidget(content)

        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, lambda: self._set_mode(None))

        self._banner_timer = QTimer(self)
        self._banner_timer.setSingleShot(True)
        self._banner_timer.timeout.connect(self._show_mode_hint)

        self.loader = MapLoader(self)
        self.loader.loaded.connect(self._on_map_loaded)
        self.loader.failed.connect(self._on_map_failed)
        self._load_map()

    # --- Layout -----------------------------------------------------------

    def _build_panel(self) -> QWidget:
        panel = QWidget()
        panel.setObjectName("panel")
        box = QVBoxLayout(panel)
        box.setContentsMargins(18, 18, 18, 18)
        box.setSpacing(10)

        box.addWidget(label("Afet rota planlama", "title"))
        box.addWidget(label(DEFAULT_LOCATION, "muted"))
        tabs, self.page_group = segmented(["Harita", "Analiz"])
        self.page_group.idClicked.connect(self._show_page)
        box.addLayout(tabs)
        box.addWidget(divider())

        # Everything that needs a loaded map is enabled together.
        self.controls = QWidget()
        inner = QVBoxLayout(self.controls)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(10)
        self._build_route_section(inner)
        inner.addWidget(divider())
        self._build_damage_section(inner)
        self.controls.setEnabled(False)
        box.addWidget(self.controls)
        box.addWidget(divider())
        self._build_result_section(box)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMinimumHeight(70)
        self.log_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.log_view.setMaximumBlockCount(500)
        self.log_view.setAccessibleName("Olay günlüğü")
        box.addWidget(label("Olay günlüğü", "muted"))
        box.addWidget(self.log_view, 1)

        scroll = QScrollArea()
        scroll.setObjectName("panelScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFixedWidth(PANEL_WIDTH)
        scroll.setWidget(panel)
        return scroll

    def _build_route_section(self, box: QVBoxLayout) -> None:
        self.inputs: Dict[str, QLineEdit] = {}
        self.pick_buttons: Dict[str, QPushButton] = {}
        self.end_row: List[QWidget] = []

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        for row, key in enumerate((START, END)):
            name = POINT_NAMES[key]
            field = QLineEdit()
            field.setPlaceholderText(f"{name}: enlem, boylam")
            field.setAccessibleName(f"{name} koordinatı")
            field.returnPressed.connect(self.run_algorithm)
            pick = QPushButton("Seç")
            pick.setCheckable(True)
            pick.setToolTip(f"{name} noktasını haritadan seç")
            pick.setAccessibleName(f"{name} noktasını haritadan seç")
            pick.clicked.connect(lambda on, k=key: self._set_mode(k if on else None))
            name_label = label(key, "heading")
            grid.addWidget(name_label, row, 0)
            grid.addWidget(field, row, 1)
            grid.addWidget(pick, row, 2)
            self.inputs[key], self.pick_buttons[key] = field, pick
            if key == END:
                self.end_row = [name_label, field, pick]

        kinds, self.kind_group = segmented(["Tek hedef", "Çok hedef"])
        self.kind_group.idClicked.connect(self._set_kind)
        box.addLayout(kinds)

        header = QHBoxLayout()
        header.addWidget(label("Rota", "heading"), 1)
        self.swap_button = QPushButton("Yer değiştir")
        self.swap_button.setToolTip("Başlangıç ve bitişi değiştir")
        self.swap_button.clicked.connect(self._swap_points)
        header.addWidget(self.swap_button)
        box.addLayout(header)
        box.addLayout(grid)
        box.addWidget(self._build_sites())

        row, self.algorithm_group = segmented(list(ALGORITHMS))
        self.algorithm_group.idClicked.connect(lambda _id: self._refresh_route())
        box.addLayout(row)

        self.compute_button = QPushButton("Rota hesapla")
        self.compute_button.setProperty("role", "primary")
        self.compute_button.clicked.connect(self.run_algorithm)
        box.addWidget(self.compute_button)

    def _build_sites(self) -> QWidget:
        """Rescue sites of a multi-site trip and how to order them."""

        self.sites_box = QWidget()
        box = QVBoxLayout(self.sites_box)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(8)
        self.sites_label = label("", "muted")
        box.addWidget(self.sites_label)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.site_button = QPushButton("Nokta ekle")
        self.site_button.setCheckable(True)
        self.site_button.setToolTip("Haritaya tıklayarak enkaz noktası ekle")
        self.site_button.clicked.connect(lambda on: self._set_mode(SITE if on else None))
        self.clear_sites_button = QPushButton("Noktaları sil")
        self.clear_sites_button.clicked.connect(self._clear_sites)
        row.addWidget(self.site_button, 1)
        row.addWidget(self.clear_sites_button, 1)
        box.addLayout(row)

        box.addWidget(label("Ziyaret sırası", "muted"))
        orderings, self.ordering_group = segmented(list(ORDERINGS))
        self.ordering_group.button(1).setChecked(True)
        self.ordering_group.idClicked.connect(lambda _id: self._refresh_route())
        box.addLayout(orderings)
        box.addWidget(label("Yollar aşağıdaki algoritmayla bulunur", "muted"))
        self.sites_box.hide()
        self._update_sites_label()
        return self.sites_box

    def _build_damage_section(self, box: QVBoxLayout) -> None:
        box.addWidget(label("Hasar", "heading"))
        self.damage_buttons: Dict[int, QPushButton] = {}
        kinds = QHBoxLayout()
        kinds.setSpacing(8)
        for level, role, tip in (
            (HEAVY, "heavy", "Yolu herkese kapatır"),
            (LIGHT, "light", "Yolu araca kapatır, yaya geçebilir"),
        ):
            button = QPushButton(f"{DAMAGE_NAMES[level]} ekle")
            button.setCheckable(True)
            button.setProperty("role", role)
            button.setToolTip(tip)
            button.clicked.connect(lambda on, kind=level: self._set_mode(kind if on else None))
            kinds.addWidget(button, 1)
            self.damage_buttons[level] = button
        box.addLayout(kinds)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.random_button = QPushButton("Rastgele deprem")
        self.random_button.clicked.connect(self._simulate_random_disaster)
        self.clear_button = QPushButton("Hasarı temizle")
        self.clear_button.setEnabled(False)
        self.clear_button.clicked.connect(self._clear_damage)
        row.addWidget(self.random_button, 1)
        row.addWidget(self.clear_button, 1)
        box.addLayout(row)

    def _build_result_section(self, box: QVBoxLayout) -> None:
        self.result_figure = label("", "figure")
        self.result_detail = label("", "muted", wrap=True)
        self.result_warning = label("", "warning", wrap=True)
        for widget in (self.result_figure, self.result_detail, self.result_warning):
            box.addWidget(widget)
        self._show_result(None)

    def _build_pages(self) -> QWidget:
        self.pages = QStackedWidget()

        map_page = QWidget()
        stack = QGridLayout(map_page)
        stack.setContentsMargins(0, 0, 0, 0)
        self.map_view = InteractiveMap()
        self.map_view.clicked.connect(self._on_map_clicked)
        stack.addWidget(self.map_view, 0, 0)

        # Overlays share the grid cell with the map and sit on top of it.
        self.banner = label("", "banner")
        self.banner.setObjectName("overlay")
        self.banner.setMargin(10)
        self.banner.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.banner.hide()
        top = Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter
        stack.addWidget(self._with_margin(self.banner), 0, 0, top)

        self.status_box = QFrame()
        self.status_box.setObjectName("overlay")
        status = QVBoxLayout(self.status_box)
        status.setContentsMargins(24, 20, 24, 20)
        self.status_text = label("", wrap=True)
        self.status_text.setMinimumWidth(320)
        self.retry_button = QPushButton("Yeniden dene")
        self.retry_button.clicked.connect(self._load_map)
        status.addWidget(self.status_text)
        status.addWidget(self.retry_button)
        stack.addWidget(self.status_box, 0, 0, Qt.AlignmentFlag.AlignCenter)

        bottom_left = Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft
        stack.addWidget(self._with_margin(self._build_legend()), 0, 0, bottom_left)
        bottom_right = Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight
        stack.addWidget(self._with_margin(self._build_zoom()), 0, 0, bottom_right)

        self.analysis_view = AnalysisView()
        self.analysis_view.back_requested.connect(lambda: self._show_page(0))
        self.analysis_view.rerun_requested.connect(self._run_analysis)

        self.pages.addWidget(map_page)
        self.pages.addWidget(self.analysis_view)
        return self.pages

    @staticmethod
    def _with_margin(widget: QWidget) -> QWidget:
        holder = QWidget()
        box = QVBoxLayout(holder)
        box.setContentsMargins(14, 14, 14, 14)
        box.addWidget(widget)
        return holder

    def _build_legend(self) -> QWidget:
        self.legend = QFrame()
        self.legend.setObjectName("overlay")
        grid = QGridLayout(self.legend)
        grid.setContentsMargins(12, 10, 12, 10)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(4)
        entries = (
            (theme.ROUTE, "solid", "Araçla"),
            (theme.ROUTE, "dotted", "Yürüyerek"),
            (theme.BASELINE, "dashed", "Hasar öncesi rota"),
            (theme.DAMAGE, "solid", "Ağır hasar, kapalı"),
            (theme.LIGHT_DAMAGE, "solid", "Az hasar, yalnız yaya"),
        )
        for row, (color, style, text) in enumerate(entries):
            key = QLabel()
            key.setFixedSize(24, 3)
            key.setStyleSheet(f"border: none; border-top: 3px {style} {color};")
            grid.addWidget(key, row, 0, Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(label(text, "muted"), row, 1)
        self.legend.hide()
        return self.legend

    def _build_zoom(self) -> QWidget:
        holder = QWidget()
        box = QVBoxLayout(holder)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        for text, tip, action in (
            ("+", "Yakınlaştır", lambda: self.map_view.zoom_centered(1.4)),
            ("−", "Uzaklaştır", lambda: self.map_view.zoom_centered(1 / 1.4)),
            ("Sığdır", "Haritanın tamamını göster", self.map_view.fit_map),
        ):
            button = QPushButton(text)
            button.setToolTip(tip)
            button.setAccessibleName(tip)
            button.clicked.connect(lambda _checked, run=action: run())
            box.addWidget(button, 0, Qt.AlignmentFlag.AlignRight)
        credit = label("© OpenStreetMap katkıcıları")
        credit.setObjectName("attribution")
        box.addWidget(credit)
        return holder

    # --- Map loading ------------------------------------------------------

    def _load_map(self) -> None:
        self.status_text.setText("Harita yükleniyor. İlk açılışta veriler internetten indirilir.")
        self.retry_button.hide()
        self.status_box.show()
        self._log(f"Harita yükleniyor: {DEFAULT_LOCATION}")
        self.loader.start(DEFAULT_LOCATION)

    def _on_map_loaded(self, network: RoadNetwork, buildings, warning: str) -> None:
        self.network = network
        self.map_view.render_map(network, buildings)
        self.status_box.hide()
        self.legend.show()
        self.controls.setEnabled(True)
        if warning:
            self._log(warning)
        self._log(f"Harita hazır: {theme.format_number(len(network.graph))} düğüm")
        self._set_mode(START)

    def _on_map_failed(self, reason: str) -> None:
        self.status_text.setText(
            "Harita yüklenemedi. İnternet bağlantını kontrol edip yeniden dene."
        )
        self.retry_button.show()
        self._log(f"Harita yüklenemedi: {reason}")

    # --- Modes and messages -------------------------------------------------

    def _set_mode(self, mode: Union[str, int, None]) -> None:
        if self.network is None:
            return
        self._mode = mode
        for key, button in self.pick_buttons.items():
            button.setChecked(mode == key)
        self.site_button.setChecked(mode == SITE)
        for level, button in self.damage_buttons.items():
            button.setChecked(mode == level)
        self.map_view.set_picking(mode is not None)
        if mode is not None:
            self._show_page(0)
        self._show_mode_hint()

    def _show_mode_hint(self) -> None:
        hints = {
            START: "Başlangıç noktası için haritaya tıkla",
            END: "Bitiş noktası için haritaya tıkla",
            SITE: f"Enkaz noktaları için haritaya tıkla (en çok {MAX_SITES}). Bitirmek için Esc",
            HEAVY: "Herkese kapanan yerlere tıkla. Bitirmek için Esc",
            LIGHT: "Yalnız yayanın geçebileceği yerlere tıkla. Bitirmek için Esc",
        }
        self._banner_timer.stop()
        self.banner.setText(hints.get(self._mode, ""))
        self.banner.setVisible(self._mode is not None)

    def _notify(self, message: str) -> None:
        """Show a message over the map for a few seconds and keep it in the log."""

        self._log(message)
        self.banner.setText(message)
        self.banner.show()
        self._banner_timer.start(5000)

    def _log(self, message: str) -> None:
        self.log_view.appendPlainText(f"{datetime.now():%H:%M:%S}  {message}")

    # --- Points -----------------------------------------------------------

    def _on_map_clicked(self, lat: float, lon: float) -> None:
        if self._mode in DAMAGE_NAMES:
            self._add_damage(lat, lon, self._mode)
        elif self._mode == SITE:
            self._add_site(lat, lon)
        elif self._mode in (START, END):
            key = self._mode
            if not self._set_point(key, lat, lon):
                return
            # After the start, go straight on to what is still missing.
            if key == START and self.multi:
                self._set_mode(SITE if not self.sites else None)
            else:
                self._set_mode(END if key == START and END not in self.points else None)
            self._refresh_route()

    def _set_point(self, key: str, lat: float, lon: float) -> bool:
        if self.network.snap(lat, lon, ANY_DAMAGE) is None:
            self._notify(
                f"{POINT_NAMES[key]} noktasının {MAX_SNAP_DISTANCE_M:.0f} m yakınında yol yok"
            )
            return False
        self.points[key] = (lat, lon)
        self.inputs[key].setText(f"{lat:.6f}, {lon:.6f}")
        self.map_view.set_pin(key, (lat, lon))
        return True

    def _read_inputs(self, keys: Sequence[str]) -> bool:
        for key in keys:
            field = self.inputs[key]
            try:
                lat, lon = (float(part) for part in field.text().split(","))
                if not (-90 <= lat <= 90 and -180 <= lon <= 180):  # also rejects nan
                    raise ValueError("out of range")
            except ValueError:
                self._notify(f"{POINT_NAMES[key]} noktasını haritadan seç ya da 40.98, 29.02 gibi yaz")
                return False
            if not self._set_point(key, lat, lon):
                return False
        return True

    def _swap_points(self) -> None:
        self.points = {
            new: self.points[old] for new, old in ((START, END), (END, START)) if old in self.points
        }
        for key, field in self.inputs.items():
            point = self.points.get(key)
            field.setText(f"{point[0]:.6f}, {point[1]:.6f}" if point else "")
            self.map_view.set_pin(key, point)
        self._refresh_route()

    # --- Routing ----------------------------------------------------------

    @property
    def algorithm(self) -> str:
        return self.algorithm_group.checkedButton().text()

    @property
    def multi(self) -> bool:
        """True when planning a trip to several rescue sites."""

        return self.kind_group.checkedId() == 1

    @property
    def ordering(self) -> str:
        return self.ordering_group.checkedButton().text()

    def run_algorithm(self) -> None:
        if not self._read_inputs([START] if self.multi else [START, END]):
            return
        if self.multi and not self.sites:
            self._notify("Önce haritaya en az bir enkaz noktası ekle")
            self._set_mode(SITE)
            return
        self._set_mode(None)
        self._calculate()

    def _refresh_route(self) -> None:
        """Keep a route that is already on screen in step with every change."""

        if (self.tour if self.multi else self.route) is not None:
            self._calculate()
        elif self.pages.currentIndex() == 1:
            self._run_analysis()

    def _set_kind(self, index: int) -> None:
        """Switch between one target and several rescue sites."""

        self._set_mode(None)
        self.route, self.tour = None, None
        self.map_view.clear_route()
        self._show_result(None)
        multi = index == 1
        for widget in self.end_row:
            widget.setVisible(not multi)
        self.swap_button.setVisible(not multi)
        self.sites_box.setVisible(multi)
        self.map_view.set_pin(END, None if multi else self.points.get(END))
        for number, site in enumerate(self.sites, 1):
            self.map_view.set_pin(str(number), site if multi else None)
        self.compute_button.setText("Sırayı hesapla" if multi else "Rota hesapla")
        if self.pages.currentIndex() == 1:
            self._run_analysis()

    def _add_site(self, lat: float, lon: float) -> None:
        if len(self.sites) >= MAX_SITES:
            self._notify(f"En çok {MAX_SITES} enkaz noktası eklenebilir")
            return
        if self.network.snap(lat, lon, ANY_DAMAGE) is None:
            self._notify(f"Bu noktanın {MAX_SNAP_DISTANCE_M:.0f} m yakınında yol yok")
            return
        self.sites.append((lat, lon))
        self.map_view.set_pin(str(len(self.sites)), (lat, lon))
        self._update_sites_label()
        self._log(f"Enkaz noktası {len(self.sites)} eklendi")
        self._refresh_route()

    def _clear_sites(self) -> None:
        for number in range(1, len(self.sites) + 1):
            self.map_view.set_pin(str(number), None)
        self.sites, self.tour = [], None
        self.map_view.clear_route()
        self._show_result(None)
        self._update_sites_label()
        if self.pages.currentIndex() == 1:
            self._run_analysis()

    def _update_sites_label(self) -> None:
        self.sites_label.setText(f"Enkaz noktaları: {len(self.sites)} / {MAX_SITES}")
        self.clear_sites_button.setEnabled(bool(self.sites))

    def _snap_points(self) -> Optional[Tuple[Snap, Snap]]:
        start = self.network.snap_start(*self.points[START])
        if start is None:
            self._notify(
                f"{POINT_NAMES[START]} noktasının {MAX_SNAP_DISTANCE_M:.0f} m yakınında "
                "geçilebilen yol kalmadı"
            )
            return None
        return start, self.network.snap_end(*self.points[END])

    def _calculate(self) -> None:
        if self.multi:
            self._calculate_tour()
        else:
            self._calculate_route()
        if self.pages.currentIndex() == 1:
            self._run_analysis()

    def _snap_tour(self) -> Optional[Tuple[Snap, List[Snap]]]:
        base = self.network.snap_start(*self.points[START])
        if base is None:
            self._notify(
                f"{POINT_NAMES[START]} noktasının {MAX_SNAP_DISTANCE_M:.0f} m yakınında "
                "geçilebilen yol kalmadı"
            )
            return None
        return base, [self.network.snap_end(*site) for site in self.sites]

    def _calculate_tour(self) -> None:
        snapped = self._snap_tour()
        if snapped is None:
            self.map_view.clear_route()
            self._show_result(None)
            return
        base, sites = snapped
        self.tour = plan_tour(self.network, base, sites, self.ordering, self.algorithm)
        snaps = [base, *sites]
        stops = [0, *self.tour.order]
        self.map_view.show_tour(
            [(leg, snaps[a], snaps[b]) for leg, a, b in zip(self.tour.legs, stops, stops[1:])]
        )
        self._show_tour_result(self.tour)
        total = "sıra bulunamadı" if self.tour.duration_s == INF else theme.format_duration(self.tour.duration_s)
        self._log(f"{self.tour.method} sırası: {self._order_text(self.tour)}, {total}")

    @staticmethod
    def _order_text(tour: Tour) -> str:
        return " → ".join([START, *map(str, tour.order)])

    def _show_tour_result(self, tour: Tour) -> None:
        legs = tour.legs
        complete = tour.duration_s < INF
        self.result_figure.setVisible(complete)
        self.result_figure.setText(theme.format_duration(tour.duration_s) if complete else "")
        distance = theme.format_distance
        drive = sum(leg.drive_m for leg in legs)
        walk = sum(leg.walk_m for leg in legs)
        lines = [f"Sıra: {self._order_text(tour)}"]
        lines.append(f"Araçla {distance(drive)}, yürüyerek {distance(walk)}" if drive >= 1 else f"Yürüyerek {distance(walk)}")
        wrong_way = sum(leg.wrong_way_m for leg in legs)
        if wrong_way >= 1:
            lines.append(f"Tek yönlü yolda {distance(wrong_way)} ters yönde gidiliyor")
        left = next((i for i, leg in enumerate(legs) if leg.legs[-1].on_foot), None)
        if left is not None:
            site = tour.order[left]
            rest = "" if left == len(legs) - 1 else "; sonraki noktalara yürünüyor"
            lines.append(f"Araç {site} numaralı noktaya giderken P'de bırakılıyor{rest}")
        lines.append(f"Sıra {tour.method} ile, yollar {self.algorithm} ile bulundu")
        self._set_wrapped(self.result_detail, "\n".join(lines))

        problems = []
        if tour.unreachable:
            names = ", ".join(map(str, tour.unreachable))
            problems.append(f"{names} numaralı noktaya açık yol yok; sıraya alınmadı.")
        if not complete:
            problems.append(
                "Bütün noktaları dolaşan bir sıra bulunamadı."
                + (" Greedy bir çıkmaza girdi; Held–Karp'ı dene." if tour.method == "Greedy" else "")
            )
        self.result_warning.setVisible(bool(problems))
        if problems:
            self._set_wrapped(self.result_warning, " ".join(problems))

    def _calculate_route(self) -> None:
        snaps = self._snap_points()
        if snaps is None:
            # Keep self.route so the route comes back once the damage is cleared.
            self.map_view.clear_route()
            self._show_result(None)
        else:
            start, end = snaps
            self.route = plan_route(self.network, start, end, self.algorithm)

            baseline = None
            if self.network.has_damage:
                before = [self.network.snap(*self.points[k], ANY_DAMAGE) for k in (START, END)]
                baseline = plan_route(self.network, *before, self.algorithm, ignore_damage=True)

            self.map_view.show_route(self.route, start, end, baseline)
            self._show_result(self.route, baseline)
            state = "" if self.route.reached else ", hedefe ulaşılamadı"
            self._log(
                f"{self.route.algorithm}: {theme.format_duration(self.route.duration_s)}, "
                f"{theme.format_distance(self.route.total_m)}, "
                f"{theme.format_number(self.route.visited)} düğüm ziyaret edildi{state}"
            )

    def _show_result(self, route: Optional[Route], baseline: Optional[Route] = None) -> None:
        self.result_figure.setVisible(route is not None)
        self.result_warning.setVisible(route is not None and not route.reached)
        if route is None:
            self._set_wrapped(self.result_detail, "Rota hesaplandığında süresi ve uzunluğu burada görünür.")
            self.result_figure.setVisible(False)
            self.result_warning.setVisible(False)
            return

        distance = theme.format_distance
        self.result_figure.setText(theme.format_duration(route.duration_s))
        lines = [f"Yürüyerek {distance(route.walk_m)}"]
        if route.drive_m >= 1:
            lines = [f"Araçla {distance(route.drive_m)}, yürüyerek {distance(route.walk_m)}"]
        if route.wrong_way_m >= 1:
            lines.append(f"Tek yönlü yolda {distance(route.wrong_way_m)} ters yönde gidiliyor")
        if route.parking is not None:
            lines.append("Araç P noktasında bırakılıyor, kalanı yürünüyor")
        elif route.legs[0].on_foot:
            lines.append("Rotanın tamamı yürünüyor")
        if baseline is not None and baseline.reached and route.reached:
            extra = route.duration_s - baseline.duration_s
            if abs(extra) < 1:
                lines.append("Hasar öncesiyle aynı sürede")
            else:
                word = "uzun" if extra > 0 else "kısa"
                lines.append(f"Hasar öncesinden {theme.format_duration(abs(extra))} daha {word}")
        lines.append(f"{route.algorithm} {theme.format_number(route.visited)} düğüm ziyaret etti")
        self._set_wrapped(self.result_detail, "\n".join(lines))
        self._set_wrapped(
            self.result_warning,
            "Hedefe açık yol yok. Rota ulaşılabilen en yakın noktada bitiyor; "
            f"hedefe kuş uçuşu {distance(route.gap_m)} kalıyor.",
        )

    @staticmethod
    def _set_wrapped(widget: QLabel, text: str) -> None:
        """Set text and reserve its full height.

        A scroll area ignores the height that wrapped text needs and would squeeze the
        other controls to make room for it.
        """

        widget.ensurePolished()
        widget.setText(text)
        widget.setFixedHeight(widget.heightForWidth(PANEL_TEXT_WIDTH))

    # --- Damage -----------------------------------------------------------

    def _add_damage(self, lat: float, lon: float, level: int) -> None:
        affected = self.network.damage_area(lat, lon, DAMAGE_RADIUS_M, level)
        self.map_view.add_damage(lat, lon, DAMAGE_RADIUS_M, level)
        self._log(f"{DAMAGE_NAMES[level]} eklendi: {affected} yol parçası etkilendi")
        self._after_damage_change()

    def _simulate_random_disaster(self) -> None:
        self.network.clear_damage()
        self.map_view.clear_damage()
        for level in (HEAVY, LIGHT):
            areas, _ = self.network.scatter_damage(RANDOM_DAMAGE_COUNT, level)
            for area in areas:
                self.map_view.add_damage(*area, level)
        self._notify(
            f"Deprem simülasyonu: {RANDOM_DAMAGE_COUNT} ağır, {RANDOM_DAMAGE_COUNT} az hasarlı nokta"
        )
        self._after_damage_change()

    def _clear_damage(self) -> None:
        self.network.clear_damage()
        self.map_view.clear_damage()
        self._log("Hasar temizlendi")
        self._after_damage_change(has_damage=False)

    def _after_damage_change(self, has_damage: bool = True) -> None:
        self.clear_button.setEnabled(has_damage)
        self.map_view.refresh_damaged_roads()
        self._refresh_route()

    # --- Analysis ---------------------------------------------------------

    def _show_page(self, index: int) -> None:
        self.page_group.button(index).setChecked(True)
        self.pages.setCurrentIndex(index)
        if index == 1:
            self._set_mode(None)
            self._run_analysis()

    def _run_analysis(self) -> None:
        if self.multi:
            self._run_tour_analysis()
            return
        if self.network is None or len(self.points) < 2:
            self.analysis_view.show_empty("Önce haritadan başlangıç ve bitiş noktası seç.")
            return
        snaps = self._snap_points()
        if snaps is None:
            self.analysis_view.show_empty("Başlangıç noktasının yakınında geçilebilen yol kalmadı.")
            return
        self.analysis_view.show_results(benchmark(self.network, *snaps))

    def _run_tour_analysis(self) -> None:
        if self.network is None or START not in self.points or len(self.sites) < 2:
            self.analysis_view.show_empty("Önce başlangıç noktası ve en az iki enkaz noktası seç.")
            return
        snapped = self._snap_tour()
        if snapped is None:
            self.analysis_view.show_empty("Başlangıç noktasının yakınında geçilebilen yol kalmadı.")
            return
        rows, note = benchmark_tour(self.network, *snapped)
        self.analysis_view.show_tour_results(rows, len(self.sites), note)
