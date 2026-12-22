"""OpenStreetMap data access, road snapping, and damage state."""

from __future__ import annotations

import random
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator, List, Optional, Tuple

import numpy as np
import osmnx as ox
import shapely

from core.algorithms import ANY_DAMAGE, DRIVABLE, HEAVY, NO_DAMAGE, WALKABLE
from core.coordinate_sys import CoordinateTransformer, haversine

# Resolve the cache from the project folder so it is found from any working directory.
ox.settings.cache_folder = str(Path(__file__).resolve().parent.parent / "cache")

MAX_SNAP_DISTANCE_M = 100.0

# Ids of the temporary nodes; OpenStreetMap ids are positive.
START_NODE, END_NODE = -1, -2

Edge = Tuple[Any, Any, int]


def load_graph(place_name: str) -> Any:
    """Fetch the unprojected street network of a place."""

    return ox.graph_from_place(place_name, network_type="all", simplify=False)


def load_buildings(place_name: str) -> Any:
    """Fetch building footprints (GeoDataFrame). Raises if they cannot be fetched."""

    return ox.features_from_place(place_name, tags={"building": True})


@dataclass(frozen=True)
class Snap:
    """A clicked location tied to the nearest road."""

    lat: float
    lon: float
    road_lat: float
    road_lon: float
    u: Any  # end nodes of the road segment
    v: Any

    @property
    def access_m(self) -> float:
        return haversine(self.lat, self.lon, self.road_lat, self.road_lon)


class RoadNetwork:
    """Street graph plus a spatial index, measured in metres."""

    def __init__(self, graph: Any) -> None:
        self.graph = graph
        self.transformer = CoordinateTransformer(graph)
        self._edges: List[Edge] = list(graph.edges(keys=True))

        xy = {
            node: self.transformer.geo_to_screen(data["y"], data["x"])
            for node, data in graph.nodes(data=True)
        }
        self._lines = shapely.linestrings(np.array([(xy[u], xy[v]) for u, v, _ in self._edges]))
        self._tree = shapely.STRtree(self._lines)

    def _edges_within(self, lat: float, lon: float, radius_m: float):
        point = shapely.Point(self.transformer.geo_to_screen(lat, lon))
        return point, self._tree.query(point, predicate="dwithin", distance=radius_m)

    def damage_level(self, edge: Edge) -> int:
        return self.graph.edges[edge].get("damage", NO_DAMAGE)

    @property
    def has_damage(self) -> bool:
        return any(self.damage_level(edge) != NO_DAMAGE for edge in self._edges)

    def snap(
        self,
        lat: float,
        lon: float,
        allowed: Tuple[int, ...] = WALKABLE,
        max_distance_m: float = MAX_SNAP_DISTANCE_M,
    ) -> Optional[Snap]:
        """Nearest road whose damage level is allowed, or None when none is close enough."""

        point, candidates = self._edges_within(lat, lon, max_distance_m)
        candidates = [i for i in candidates if self.damage_level(self._edges[i]) in allowed]
        if not candidates:
            return None

        best = candidates[int(np.argmin(shapely.distance(self._lines[candidates], point)))]
        line = self._lines[best]
        u, v, _ = self._edges[best]
        on_road = line.interpolate(line.project(point))
        road_lat, road_lon = self.transformer.screen_to_geo(on_road.x, on_road.y)
        return Snap(lat, lon, road_lat, road_lon, u, v)

    def snap_start(self, lat: float, lon: float) -> Optional[Snap]:
        """The car waits on an undamaged road; without one the trip starts on foot."""

        return self.snap(lat, lon, DRIVABLE) or self.snap(lat, lon, WALKABLE)

    def snap_end(self, lat: float, lon: float) -> Optional[Snap]:
        """Nearest passable road. If all are closed, the closed one, so that a route can
        still lead as close to the target as possible."""

        return self.snap(lat, lon, WALKABLE) or self.snap(lat, lon, ANY_DAMAGE)

    @contextmanager
    def connected(self, start: Snap, end: Snap) -> Iterator[Tuple[int, int]]:
        """Temporarily add both road points to the graph and yield their node ids.

        Searching between the real points, not the nearest junctions, keeps the first and
        last stretch in the comparison. The added pieces inherit direction and damage.
        """

        graph = self.graph
        segments = {
            node: (snap, [(a, b, data.get("damage", NO_DAMAGE))
                          for a, b in ((snap.u, snap.v), (snap.v, snap.u))
                          for data in (graph.get_edge_data(a, b) or {}).values()])
            for node, snap in ((START_NODE, start), (END_NODE, end))
        }

        def length(a: Any, b: Any) -> float:
            p, q = graph.nodes[a], graph.nodes[b]
            return haversine(p["y"], p["x"], q["y"], q["x"])

        def link(a: Any, b: Any, damage: int) -> None:
            graph.add_edge(a, b, length=length(a, b), damage=damage)

        try:
            for node, (snap, pieces) in segments.items():
                graph.add_node(node, y=snap.road_lat, x=snap.road_lon)
                for a, b, damage in pieces:
                    link(a, node, damage)
                    link(node, b, damage)
            if {start.u, start.v} == {end.u, end.v}:
                for a, _, damage in segments[START_NODE][1]:
                    forward = length(a, START_NODE) <= length(a, END_NODE)
                    link(*((START_NODE, END_NODE) if forward else (END_NODE, START_NODE)), damage)
            yield START_NODE, END_NODE
        finally:
            graph.remove_nodes_from((START_NODE, END_NODE))

    def damage_area(self, lat: float, lon: float, radius_m: float, level: int = HEAVY) -> int:
        """Damage every road segment touching the circle; return how many got worse.

        Light damage never repairs heavy damage. The two directions of a road count as one.
        """

        _, hits = self._edges_within(lat, lon, radius_m)
        worsened = set()
        for i in hits:
            edge = self._edges[i]
            if self.damage_level(edge) < level:
                self.graph.edges[edge]["damage"] = level
                worsened.add(frozenset(edge[:2]))
        return len(worsened)

    def scatter_damage(
        self, count: int, level: int = HEAVY, rng: Optional[random.Random] = None
    ) -> Tuple[List[Tuple[float, float, float]], int]:
        """Damage small areas (15-20 m) centred on random road segments.

        Returns the (lat, lon, radius_m) areas and the number of segments that got worse.
        """

        rng = rng or random.Random()
        areas = []
        worsened = 0
        for i in rng.sample(range(len(self._edges)), min(count, len(self._edges))):
            middle = self._lines[i].interpolate(0.5, normalized=True)
            lat, lon = self.transformer.screen_to_geo(middle.x, middle.y)
            radius = rng.uniform(15.0, 20.0)
            worsened += self.damage_area(lat, lon, radius, level)
            areas.append((lat, lon, radius))
        return areas, worsened

    def clear_damage(self) -> None:
        for edge in self._edges:
            self.graph.edges[edge].pop("damage", None)
