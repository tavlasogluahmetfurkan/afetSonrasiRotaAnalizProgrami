"""OpenStreetMap data access, road snapping, and damage state."""

from __future__ import annotations

import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any, List, Optional, Tuple

import numpy as np
import osmnx as ox
import shapely

from core.coordinate_sys import CoordinateTransformer, haversine

# Resolve the cache from the project folder so it is found from any working directory.
ox.settings.cache_folder = str(Path(__file__).resolve().parent.parent / "cache")

MAX_SNAP_DISTANCE_M = 100.0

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
    node: Any  # closer endpoint of the road segment
    other: Any  # farther endpoint

    @property
    def walk_m(self) -> float:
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

    def is_blocked(self, edge: Edge) -> bool:
        return bool(self.graph.edges[edge].get("blocked", False))

    @property
    def has_damage(self) -> bool:
        return any(self.is_blocked(edge) for edge in self._edges)

    def snap(
        self,
        lat: float,
        lon: float,
        ignore_damage: bool = False,
        max_distance_m: float = MAX_SNAP_DISTANCE_M,
    ) -> Optional[Snap]:
        """Nearest open road to a location, or None when there is none close enough."""

        point, candidates = self._edges_within(lat, lon, max_distance_m)
        if not ignore_damage:
            candidates = [i for i in candidates if not self.is_blocked(self._edges[i])]
        if len(candidates) == 0:
            return None

        best = candidates[int(np.argmin(shapely.distance(self._lines[candidates], point)))]
        line = self._lines[best]
        u, v, _ = self._edges[best]
        along = line.project(point)
        on_road = line.interpolate(along)
        road_lat, road_lon = self.transformer.screen_to_geo(on_road.x, on_road.y)
        node, other = (u, v) if along <= line.length / 2 else (v, u)
        return Snap(lat, lon, road_lat, road_lon, node, other)

    def damage_area(self, lat: float, lon: float, radius_m: float) -> int:
        """Block every road segment touching the circle; return how many were newly blocked.

        The two directions of a road count as one segment.
        """

        _, hits = self._edges_within(lat, lon, radius_m)
        newly_blocked = set()
        for i in hits:
            u, v, _ = edge = self._edges[i]
            data = self.graph.edges[edge]
            if not data.get("blocked", False):
                data["blocked"] = True
                newly_blocked.add(frozenset((u, v)))
        return len(newly_blocked)

    def scatter_damage(
        self, count: int = 10, rng: Optional[random.Random] = None
    ) -> Tuple[List[Tuple[float, float, float]], int]:
        """Block small debris pockets (15-20 m) centred on random road segments.

        Returns the (lat, lon, radius_m) pockets and the number of blocked segments.
        """

        rng = rng or random.Random()
        pockets = []
        blocked = 0
        for i in rng.sample(range(len(self._edges)), min(count, len(self._edges))):
            middle = self._lines[i].interpolate(0.5, normalized=True)
            lat, lon = self.transformer.screen_to_geo(middle.x, middle.y)
            radius = rng.uniform(15.0, 20.0)
            blocked += self.damage_area(lat, lon, radius)
            pockets.append((lat, lon, radius))
        return pockets, blocked

    def clear_damage(self) -> None:
        for edge in self._edges:
            self.graph.edges[edge].pop("blocked", None)
