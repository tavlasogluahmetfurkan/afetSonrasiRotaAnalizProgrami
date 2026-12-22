"""Interactive map canvas built on QGraphicsView. One scene unit is one metre."""

from __future__ import annotations

from typing import Any, Iterable, List, Optional, Tuple

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QWheelEvent,
)
from PyQt6.QtWidgets import (
    QApplication,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
)

from core.algorithms import HEAVY, LIGHT
from core.data_manager import RoadNetwork, Snap
from core.routing import Route
from ui import theme

LatLon = Tuple[float, float]

MAJOR_ROADS = ("motorway", "trunk", "primary", "secondary", "tertiary")
FOOT_WAYS = ("footway", "steps", "path", "pedestrian", "cycleway", "corridor", "track")

DAMAGE_COLORS = {LIGHT: theme.LIGHT_DAMAGE, HEAVY: theme.DAMAGE}

# Drawing order
Z_BUILDING, Z_ROAD, Z_BLOCKED, Z_DAMAGE, Z_BASELINE, Z_ROUTE, Z_PIN = range(7)


def _road_class(highway: Any) -> str:
    name = highway[0] if isinstance(highway, list) else str(highway)
    if name.startswith(MAJOR_ROADS):
        return "major"
    return "foot" if name in FOOT_WAYS else "minor"


def _pen(color: str, width: float, style=Qt.PenStyle.SolidLine, cosmetic=True) -> QPen:
    pen = QPen(QColor(color), width, style, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    pen.setCosmetic(cosmetic)  # cosmetic: width in pixels; otherwise in metres
    return pen


class InteractiveMap(QGraphicsView):
    clicked = pyqtSignal(float, float)  # lat, lon; only while picking is on

    MAX_SCALE = 12.0  # pixels per metre

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setBackgroundBrush(QColor(theme.GROUND))

        self._network: Optional[RoadNetwork] = None
        self._extent = QRectF()
        self._fitted = True  # keep fitting on resize until the user zooms or pans
        self._picking = False
        self._press_pos: Optional[QPointF] = None
        self._route_items: List[QGraphicsItem] = []
        self._damage_items: List[QGraphicsItem] = []
        self._road_damage_items: List[QGraphicsItem] = []
        self._pins = {}

    # --- Base map ---------------------------------------------------------

    def render_map(self, network: RoadNetwork, buildings: Any = None) -> None:
        self.scene().clear()
        self._route_items, self._damage_items, self._pins = [], [], {}
        self._road_damage_items = []
        self._network = network

        if buildings is not None:
            for geometry in buildings.geometry:
                self._add_building(geometry)

        paths = {"foot": QPainterPath(), "minor": QPainterPath(), "major": QPainterPath()}
        drawn = set()
        for u, v, data in network.graph.edges(data=True):
            if (v, u) in drawn or (u, v) in drawn:
                continue
            drawn.add((u, v))
            path = paths[_road_class(data.get("highway"))]
            path.moveTo(self._node_point(u))
            path.lineTo(self._node_point(v))

        self._add_path(paths["foot"], _pen(theme.ROAD_FOOT, 2.0, cosmetic=False), Z_ROAD)
        self._add_path(paths["minor"], _pen(theme.ROAD_MINOR, 5.0, cosmetic=False), Z_ROAD)
        self._add_path(paths["major"], _pen(theme.ROAD_MAJOR, 9.0, cosmetic=False), Z_ROAD)

        transformer = network.transformer
        self._extent = QRectF(0, 0, transformer.width, transformer.height)
        pad = max(transformer.width, transformer.height) / 2
        self.setSceneRect(self._extent.adjusted(-pad, -pad, pad, pad))
        self.fit_map()

    def _point(self, lat: float, lon: float) -> QPointF:
        return QPointF(*self._network.transformer.geo_to_screen(lat, lon))

    def _node_point(self, node: Any) -> QPointF:
        data = self._network.graph.nodes[node]
        return self._point(data["y"], data["x"])

    def _add_building(self, geometry: Any) -> None:
        if geometry is None:
            return
        if geometry.geom_type == "MultiPolygon":
            for part in geometry.geoms:
                self._add_building(part)
            return
        if geometry.geom_type != "Polygon":
            return
        path = QPainterPath()  # odd-even fill keeps courtyards open
        for ring in (geometry.exterior, *geometry.interiors):
            path.addPolygon(QPolygonF([self._point(lat, lon) for lon, lat, *_ in ring.coords]))
        item = self._add_path(path, _pen(theme.BUILDING_EDGE, 1), Z_BUILDING)
        item.setBrush(QBrush(QColor(theme.BUILDING)))

    def _add_path(self, path: QPainterPath, pen: QPen, z: float) -> QGraphicsPathItem:
        item = self.scene().addPath(path, pen)
        item.setZValue(z)
        return item

    # --- Route ------------------------------------------------------------

    def _polyline(self, coords: Iterable[LatLon]) -> QPainterPath:
        path = QPainterPath()
        path.addPolygon(QPolygonF([self._point(lat, lon) for lat, lon in coords]))
        return path

    def show_route(
        self, route: Route, start: Snap, end: Snap, baseline: Optional[Route] = None
    ) -> None:
        self.clear_route()
        if baseline is not None:
            for leg in baseline.legs:
                self._add_line(leg.coords, _pen(theme.GROUND, 6), Z_BASELINE)
                self._add_line(leg.coords, _pen(theme.BASELINE, 2.5, Qt.PenStyle.DashLine), Z_BASELINE)
        self._draw_route(route, start, end)
        self._set_parking([route.parking])

    def show_tour(self, legs: List[Tuple[Route, Snap, Snap]]) -> None:
        """Draw every leg of a multi-site trip."""

        self.clear_route()
        for route, start, end in legs:
            self._draw_route(route, start, end)
        self._set_parking([route.parking for route, _, _ in legs])

    def _add_line(self, coords: Iterable[LatLon], pen: QPen, z: float = Z_ROUTE) -> None:
        self._route_items.append(self._add_path(self._polyline(coords), pen, z))

    def _draw_route(self, route: Route, start: Snap, end: Snap) -> None:
        walks = [[(start.lat, start.lon), (start.road_lat, start.road_lon)]]
        walks += [leg.coords for leg in route.legs if leg.on_foot]
        if route.reached:
            walks.append([(end.road_lat, end.road_lon), (end.lat, end.lon)])
        for coords in walks:
            self._add_line(coords, _pen(theme.GROUND, 8))
            self._add_line(coords, _pen(theme.ROUTE, 4.5, Qt.PenStyle.DotLine))

        for leg in route.legs:
            if not leg.on_foot:
                self._add_line(leg.coords, _pen(theme.GROUND, 9))
                self._add_line(leg.coords, _pen(theme.ROUTE, 5))

        if not route.reached:
            gap = _pen(theme.DAMAGE, 2.5, Qt.PenStyle.DotLine)
            self._add_line([route.end_point, (end.lat, end.lon)], gap)

    def _set_parking(self, places: List[Optional[LatLon]]) -> None:
        for index, place in enumerate(p for p in places if p is not None):
            self.set_pin(f"P{index}", place, text="P")

    def clear_route(self) -> None:
        self._remove(self._route_items)
        for key in [key for key in self._pins if key.startswith("P")]:
            self.set_pin(key, None)

    def _remove(self, items: List[QGraphicsItem]) -> None:
        for item in items:
            self.scene().removeItem(item)
        items.clear()

    # --- Pins -------------------------------------------------------------

    def set_pin(self, label: str, position: Optional[LatLon], text: Optional[str] = None) -> None:
        """Add, move or (position None) remove the pin called label; text defaults to label."""

        old = self._pins.pop(label, None)
        if old is not None:
            self.scene().removeItem(old)
        if position is None:
            return

        shape = QPainterPath()
        shape.setFillRule(Qt.FillRule.WindingFill)
        shape.addPolygon(QPolygonF([QPointF(0, 0), QPointF(-8, -13), QPointF(8, -13)]))
        shape.addEllipse(QPointF(0, -20), 11, 11)
        pin = self._add_path(shape.simplified(), _pen(theme.GROUND, 2), Z_PIN)
        pin.setBrush(QBrush(QColor(theme.TEXT)))
        pin.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        pin.setPos(self._point(*position))

        caption = QGraphicsSimpleTextItem(text or label, pin)
        font = QFont("Segoe UI")
        font.setPixelSize(13)
        font.setBold(True)
        caption.setFont(font)
        caption.setBrush(QBrush(QColor(theme.GROUND)))
        bounds = caption.boundingRect()
        caption.setPos(-bounds.width() / 2, -20 - bounds.height() / 2)
        self._pins[label] = pin

    # --- Damage -----------------------------------------------------------

    def add_damage(self, lat: float, lon: float, radius_m: float, level: int) -> None:
        circle = QPainterPath()
        circle.addEllipse(self._point(lat, lon), radius_m, radius_m)
        item = self._add_path(circle, _pen(DAMAGE_COLORS[level], 1.5), Z_DAMAGE + level / 10)
        fill = QColor(DAMAGE_COLORS[level])
        fill.setAlpha(60)
        item.setBrush(QBrush(fill))
        self._damage_items.append(item)

    def refresh_damaged_roads(self) -> None:
        """Paint the damaged segments in the colour of their current level."""

        self._remove(self._road_damage_items)
        paths = {level: QPainterPath() for level in DAMAGE_COLORS}
        for u, v, data in self._network.graph.edges(data=True):
            path = paths.get(data.get("damage"))
            if path is not None:
                path.moveTo(self._node_point(u))
                path.lineTo(self._node_point(v))
        for level, path in paths.items():
            if not path.isEmpty():
                item = self._add_path(path, _pen(DAMAGE_COLORS[level], 2.5), Z_BLOCKED + level / 10)
                self._road_damage_items.append(item)

    def clear_damage(self) -> None:
        self._remove(self._damage_items)
        self.refresh_damaged_roads()

    # --- View -------------------------------------------------------------

    def fit_map(self) -> None:
        self._fitted = True
        if not self._extent.isEmpty():
            self.fitInView(self._extent.adjusted(-30, -30, 30, 30), Qt.AspectRatioMode.KeepAspectRatio)

    def _fit_scale(self) -> float:
        return min(
            self.viewport().width() / max(self._extent.width(), 1),
            self.viewport().height() / max(self._extent.height(), 1),
        )

    def zoom(self, factor: float) -> None:
        if self._network is None:
            return
        current = self.transform().m11()
        target = min(max(current * factor, self._fit_scale() * 0.7), self.MAX_SCALE)
        self.scale(target / current, target / current)
        self._fitted = False

    def zoom_centered(self, factor: float) -> None:
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.zoom(factor)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)

    def wheelEvent(self, event: QWheelEvent) -> None:
        # Scale with the actual delta so touchpads zoom smoothly.
        self.zoom(1.15 ** (event.angleDelta().y() / 120))
        event.accept()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._fitted:
            self.fit_map()

    # --- Clicking ---------------------------------------------------------

    def set_picking(self, enabled: bool) -> None:
        self._picking = enabled
        self._update_cursor()

    def _update_cursor(self) -> None:
        shape = Qt.CursorShape.CrossCursor if self._picking else Qt.CursorShape.OpenHandCursor
        self.viewport().setCursor(shape)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        super().mouseReleaseEvent(event)
        self._update_cursor()  # the drag mode resets the cursor
        if event.button() != Qt.MouseButton.LeftButton or self._press_pos is None:
            return
        moved = (event.position() - self._press_pos).manhattanLength()
        self._press_pos = None
        if moved >= QApplication.startDragDistance():
            self._fitted = False  # that was a pan, not a click
        elif self._picking and self._network is not None:
            spot = self.mapToScene(event.position().toPoint())
            self.clicked.emit(*self._network.transformer.screen_to_geo(spot.x(), spot.y()))
