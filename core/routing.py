"""Turn a graph search between two snapped locations into a drawable route."""

from __future__ import annotations

import statistics
import time
import tracemalloc
from dataclasses import dataclass
from typing import Any, Callable, List, Optional, Tuple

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


def route_between(
    network: RoadNetwork,
    nodes: Tuple[int, int],
    snaps: Tuple[Snap, Snap],
    algorithm: str = "Dijkstra",
    ignore_damage: bool = False,
    on_foot: bool = False,
    keep_car: bool = False,
) -> Route:
    """Fastest route between two points already added with RoadNetwork.connected.

    on_foot: the team has no car and walks all the way.
    keep_car: the car must still be with the team at the end (it is needed later).
    """

    graph = network.graph
    start, end = snaps
    result = ALGORITHMS[algorithm](graph, *nodes, ignore_damage, on_foot, keep_car)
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
        legs = [Leg(on_foot, [points[0], points[0]])]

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


def plan_route(
    network: RoadNetwork,
    start: Snap,
    end: Snap,
    algorithm: str = "Dijkstra",
    ignore_damage: bool = False,
) -> Route:
    """Fastest route between two snapped points."""

    with network.connected(start, end) as nodes:
        return route_between(network, tuple(nodes), (start, end), algorithm, ignore_damage)


def measure(function: Callable[[], Any], repeats: int) -> Tuple[Any, float, float]:
    """Run a function; return its result, the median time (ms) and the peak memory (KB).

    Memory is the real peak allocation, taken in a separate run because tracing slows
    the code down.
    """

    samples = []
    for _ in range(repeats):
        began = time.perf_counter()
        result = function()
        samples.append((time.perf_counter() - began) * 1000)

    tracemalloc.start()
    try:
        function()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return result, statistics.median(samples), peak / 1024


def benchmark(network: RoadNetwork, start: Snap, end: Snap, repeats: int = 15) -> List[Benchmark]:
    """Measure every algorithm on the same pair of points."""

    results = []
    with network.connected(start, end) as nodes:
        for name, search in ALGORITHMS.items():
            result, time_ms, memory_kb = measure(lambda: search(network.graph, *nodes), repeats)
            results.append(
                Benchmark(name, result.visited, time_ms, memory_kb, result.duration, result.success)
            )
    return results
