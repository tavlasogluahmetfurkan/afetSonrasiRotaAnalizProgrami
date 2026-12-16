"""Turn a graph search between two snapped locations into a drawable route."""

from __future__ import annotations

import statistics
import time
import tracemalloc
from dataclasses import dataclass
from typing import Any, List, Tuple

from core.algorithms import ALGORITHMS, INF, SearchResult, get_best_edge_weight
from core.coordinate_sys import haversine
from core.data_manager import RoadNetwork, Snap

LatLon = Tuple[float, float]


@dataclass(frozen=True)
class Route:
    algorithm: str
    coords: List[LatLon]  # on-road polyline, from road point to road point
    road_m: float
    walk_m: float  # off-road access at both ends
    visited: int
    reached: bool
    gap_m: float  # straight-line distance left when the target is unreachable

    @property
    def total_m(self) -> float:
        return self.road_m + self.walk_m


@dataclass(frozen=True)
class Benchmark:
    algorithm: str
    visited: int
    time_ms: float
    memory_kb: float
    road_m: float
    success: bool


def _length(coords: List[LatLon]) -> float:
    return sum(haversine(*a, *b) for a, b in zip(coords, coords[1:]))


def _direct_on_same_segment(graph: Any, start: Snap, end: Snap, ignore_damage: bool) -> bool:
    """True when both points sit on one open segment and it may be driven start -> end."""

    if {start.node, start.other} != {end.node, end.other}:
        return False
    u, v = start.node, start.other
    origin = graph.nodes[u]
    start_at = haversine(origin["y"], origin["x"], start.road_lat, start.road_lon)
    end_at = haversine(origin["y"], origin["x"], end.road_lat, end.road_lon)
    if start_at > end_at:
        u, v = v, u
    return get_best_edge_weight(graph, u, v, ignore_damage) < INF


def plan_route(
    network: RoadNetwork,
    start: Snap,
    end: Snap,
    algorithm: str = "Dijkstra",
    ignore_damage: bool = False,
) -> Route:
    graph = network.graph
    result: SearchResult = ALGORITHMS[algorithm](graph, start.node, end.node, ignore_damage)
    nodes = list(result.path)
    start_road = (start.road_lat, start.road_lon)
    end_road = (end.road_lat, end.road_lon)

    # When every road near the target is closed, `end` sits on a closed segment.
    end_open = (
        min(
            get_best_edge_weight(graph, end.node, end.other, ignore_damage),
            get_best_edge_weight(graph, end.other, end.node, ignore_damage),
        )
        < INF
    )

    if _direct_on_same_segment(graph, start, end, ignore_damage):
        nodes = []
    else:
        # The search runs node to node. If it leaves through the segment we are already
        # standing on, skip the detour back to the node; same on arrival.
        if len(nodes) > 1 and nodes[1] == start.other:
            nodes = nodes[1:]
        if result.success and len(nodes) > 1 and nodes[-2] == end.other:
            nodes = nodes[:-1]

    reached = end_open and (result.success or not nodes)
    coords = [start_road]
    coords += [(graph.nodes[n]["y"], graph.nodes[n]["x"]) for n in nodes]
    if reached:
        coords.append(end_road)

    return Route(
        algorithm=algorithm,
        coords=coords,
        road_m=_length(coords),
        walk_m=start.walk_m + (end.walk_m if reached else 0.0),
        visited=result.visited,
        reached=reached,
        gap_m=0.0 if reached else haversine(*coords[-1], end.lat, end.lon),
    )


def benchmark(network: RoadNetwork, start: Any, end: Any, repeats: int = 15) -> List[Benchmark]:
    """Measure every algorithm on the same node pair.

    Time is the median of several runs. Memory is the real peak allocation, taken in a
    separate run because tracing slows the search down.
    """

    results = []
    for name, search in ALGORITHMS.items():
        samples = []
        for _ in range(repeats):
            began = time.perf_counter()
            result = search(network.graph, start, end)
            samples.append((time.perf_counter() - began) * 1000)

        tracemalloc.start()
        try:
            search(network.graph, start, end)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()

        results.append(
            Benchmark(
                algorithm=name,
                visited=result.visited,
                time_ms=statistics.median(samples),
                memory_kb=peak / 1024,
                road_m=result.distance,
                success=result.success,
            )
        )
    return results
