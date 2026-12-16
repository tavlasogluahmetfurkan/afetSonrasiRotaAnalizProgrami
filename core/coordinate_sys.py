"""Coordinate helpers: geographic distance and the metric map plane."""

from __future__ import annotations

from dataclasses import dataclass
from math import asin, cos, pi, radians, sin, sqrt
from typing import Any, Tuple

# Same radius OSMnx uses for edge lengths. Keeping them equal guarantees that the
# straight-line distance never exceeds the road length (A* needs this).
EARTH_RADIUS_M = 6_371_009.0
METERS_PER_DEGREE = EARTH_RADIUS_M * pi / 180.0


@dataclass(frozen=True)
class GeoPoint:
    lat: float
    lon: float


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres."""

    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_M * asin(min(1.0, sqrt(a)))


class CoordinateTransformer:
    """Convert lat/lon <-> a flat plane where one unit is one metre.

    A degree of longitude is shorter than a degree of latitude (about 25% shorter
    in Istanbul), so the two axes need separate scales. x grows to the east and
    y grows to the south, matching Qt scene coordinates.
    """

    def __init__(self, graph: Any) -> None:
        lons = [data["x"] for _, data in graph.nodes(data=True)]
        lats = [data["y"] for _, data in graph.nodes(data=True)]
        if not lons:
            raise ValueError("Yol ağı boş")

        self.min_lon, self.max_lon = min(lons), max(lons)
        self.min_lat, self.max_lat = min(lats), max(lats)

        self._y_scale = METERS_PER_DEGREE
        self._x_scale = METERS_PER_DEGREE * cos(radians((self.min_lat + self.max_lat) / 2))
        self.width = (self.max_lon - self.min_lon) * self._x_scale
        self.height = (self.max_lat - self.min_lat) * self._y_scale

    def geo_to_screen(self, lat: float, lon: float) -> Tuple[float, float]:
        return (lon - self.min_lon) * self._x_scale, (self.max_lat - lat) * self._y_scale

    def screen_to_geo(self, x: float, y: float) -> Tuple[float, float]:
        return self.max_lat - y / self._y_scale, x / self._x_scale + self.min_lon
