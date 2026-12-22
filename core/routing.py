"""Turn a graph search between two snapped locations into a drawable route."""

from __future__ import annotations

import statistics
import time
import tracemalloc
from dataclasses import dataclass
from typing import List, Optional, Tuple

from core.algorithms import ALGORITHMS, travel_time
from core.coordinate_sys import haversine
from core.data_manager import RoadNetwork, Snap

LatLon = Tuple[float, float]


def _length(coords: List[LatLon]) -> float:
    return sum(haversine(*a, *b) for a, b in zip(coords, coords[1:]))


@dataclass(frozen=True)
class Leg:
    """A stretch of road covered in one way, by car or on foot."""

    on_foot: bool
    coords: List[LatLon]

    @property
    def meters(self) -> float:
        return _length(self.coords)


@dataclass(frozen=True)
class Route:
    algorithm: str
    legs: List[Leg]  # on-road, from road point to road point; at most car then foot
    access_m: float  # walking between the chosen points and the road
    wrong_way_m: float  # part of the drive against a one-way road
    duration_s: float
    visited: int
    reached: bool
    gap_m: float  # straight-line distance left when the target is unreachable

    @property
    def drive_m(self) -> float:
        return sum(leg.meters for leg in self.legs if not leg.on_foot)

    @property
    def walk_m(self) -> float:
        return self.access_m + sum(leg.meters for leg in self.legs if leg.on_foot)

    @property
    def total_m(self) -> float:
        return self.drive_m + self.walk_m

    @property
    def parking(self) -> Optional[LatLon]:
        """Where the car is left, or None when it is never left on the way."""

        return self.legs[1].coords[0] if len(self.legs) > 1 else None

    @property
    def end_point(self) -> LatLon:
        return self.legs[-1].coords[-1]


@dataclass(frozen=True)
class Benchmark:
    algorithm: str
    visited: int
    time_ms: float
    memory_kb: float
    duration_s: float
    success: bool


def plan_route(
    network: RoadNetwork,
    start: Snap,
    end: Snap,
    algorithm: str = "Dijkstra",
    ignore_damage: bool = False,
) -> Route:
    """Fastest route between two snapped points."""

    graph = network.graph
    with network.connected(start, end) as ends:
        result = ALGORITHMS[algorithm](graph, *ends, ignore_damage)
        points = [(graph.nodes[n]["y"], graph.nodes[n]["x"]) for n in result.path]

    legs: List[Leg] = []
    for a, b, on_foot in zip(points, points[1:], result.on_foot):
        if a == b:
            continue
        if legs and legs[-1].on_foot == on_foot:
            legs[-1].coords.append(b)
        else:
            legs.append(Leg(on_foot, [a, b]))
    if not legs:  # already there, or nowhere to go
        legs = [Leg(False, [points[0], points[0]])]

    access_m = start.access_m + (end.access_m if result.success else 0.0)
    return Route(
        algorithm=algorithm,
        legs=legs,
        access_m=access_m,
        wrong_way_m=result.wrong_way,
        duration_s=result.duration + travel_time(access_m, on_foot=True),
        visited=result.visited,
        reached=result.success,
        gap_m=0.0 if result.success else haversine(*points[-1], end.lat, end.lon),
    )


def benchmark(network: RoadNetwork, start: Snap, end: Snap, repeats: int = 15) -> List[Benchmark]:
    """Measure every algorithm on the same pair of points.

    Time is the median of several runs. Memory is the real peak allocation, taken in a
    separate run because tracing slows the search down.
    """

    results = []
    with network.connected(start, end) as ends:
        for name, search in ALGORITHMS.items():
            samples = []
            for _ in range(repeats):
                began = time.perf_counter()
                result = search(network.graph, *ends)
                samples.append((time.perf_counter() - began) * 1000)

            tracemalloc.start()
            try:
                search(network.graph, *ends)
                _, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()

            results.append(
                Benchmark(
                    algorithm=name,
                    visited=result.visited,
                    time_ms=statistics.median(samples),
                    memory_kb=peak / 1024,
                    duration_s=result.duration,
                    success=result.success,
                )
            )
    return results
