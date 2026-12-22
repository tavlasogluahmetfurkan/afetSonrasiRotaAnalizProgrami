"""Order in which a rescue team visits several sites.

The team starts at the base (index 0 of the matrix) and visits every site once, without
returning. This is the open, asymmetric travelling salesman problem: one-way roads make
the travel time from i to j differ from j to i.

    greedy_order     Greedy Nearest Neighbor: O(n^2) time, O(n) memory. Fast, approximate.
    held_karp_order  Held-Karp dynamic programming: O(2^n * n^2) time, O(2^n * n) memory.
                     Always optimal; only usable for small n.

Each matrix entry is a travel time from the road search; see travel_matrix. The team is
assumed to have its vehicle at every site (it is brought along or another one waits
there), so each leg is planned on its own.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from core.algorithms import INF, dijkstra_all, travel_time
from core.data_manager import RoadNetwork, Snap
from core.routing import Route, measure, route_between

Matrix = Sequence[Sequence[float]]

MAX_HELD_KARP_SITES = 12  # 2^12 * 12 table entries; larger inputs take seconds


def tour_cost(matrix: Matrix, order: Sequence[int]) -> float:
    """Total time of visiting the sites in this order, starting from the base (0)."""

    stops = [0, *order]
    return sum(matrix[a][b] for a, b in zip(stops, stops[1:]))


def greedy_order(matrix: Matrix) -> Tuple[List[int], float]:
    """Greedy Nearest Neighbor: always go to the closest site not visited yet.

    Each step is the best local choice, but an early short hop can force long ones later,
    so the result is not always optimal. If the closest remaining site is unreachable the
    tour stops there; the order is then incomplete and the cost infinite.
    """

    unvisited = set(range(1, len(matrix)))
    order: List[int] = []
    current, cost = 0, 0.0
    while unvisited:
        nearest = min(unvisited, key=lambda site: (matrix[current][site], site))
        if matrix[current][nearest] == INF:
            return order, INF
        cost += matrix[current][nearest]
        order.append(nearest)
        unvisited.remove(nearest)
        current = nearest
    return order, cost


def held_karp_order(matrix: Matrix) -> Tuple[List[int], float]:
    """Held-Karp: the optimal order by dynamic programming over subsets.

    best[mask][j] is the shortest time that starts at the base, visits exactly the sites in
    mask (a bit set over sites 1..n) and ends at site j. Every state is built from the
    states with one site fewer:

        best[{j}][j]  = matrix[0][j]
        best[mask][j] = min over k in mask - {j} of best[mask - {j}][k] + matrix[k][j]

    The answer is the smallest best[all sites][j]; following the stored choices backwards
    gives the order.
    """

    sites = len(matrix) - 1
    if sites == 0:
        return [], 0.0
    full = (1 << sites) - 1
    best = [[INF] * sites for _ in range(full + 1)]
    came_from = [[-1] * sites for _ in range(full + 1)]
    for j in range(sites):
        best[1 << j][j] = matrix[0][j + 1]

    for mask in range(1, full + 1):  # a subset is always smaller than its supersets
        for j in range(sites):
            if not mask & (1 << j) or mask == 1 << j:
                continue
            previous = mask ^ (1 << j)
            row = best[previous]
            for k in range(sites):
                if row[k] < INF and previous & (1 << k):
                    cost = row[k] + matrix[k + 1][j + 1]
                    if cost < best[mask][j]:
                        best[mask][j] = cost
                        came_from[mask][j] = k

    last = min(range(sites), key=lambda j: best[full][j])
    cost = best[full][last]
    if cost == INF:
        return [], INF

    order, mask = [], full
    while last != -1:
        order.append(last + 1)
        mask, last = mask ^ (1 << last), came_from[mask][last]
    order.reverse()
    return order, cost


ORDERINGS = {
    "Greedy": greedy_order,
    "Held–Karp": held_karp_order,
}


def travel_matrix(network: RoadNetwork, nodes: Sequence[int], ignore_damage: bool = False) -> List[List[float]]:
    """Travel times between every pair of the given (connected) points: one Dijkstra each."""

    rows = []
    for source in nodes:
        times = dijkstra_all(network.graph, source, nodes, ignore_damage)
        rows.append([times[target] for target in nodes])
    return rows


@dataclass(frozen=True)
class Tour:
    method: str
    order: List[int]  # site numbers (1..n) in visiting order
    legs: List[Route]
    duration_s: float  # INF when no order reaches every site
    unreachable: List[int]  # sites that cannot be reached from the base at all


@dataclass(frozen=True)
class TourBenchmark:
    method: str
    duration_s: float  # quality: total travel time of the order found
    time_ms: float
    memory_kb: float


def _with_access(matrix: Matrix, snaps: Sequence[Snap]) -> List[List[float]]:
    """Add the walk from each point to its road, so legs and matrix agree."""

    walk = [travel_time(snap.access_m, on_foot=True) for snap in snaps]
    return [
        [0.0 if i == j else value + walk[i] + walk[j] for j, value in enumerate(row)]
        for i, row in enumerate(matrix)
    ]


def plan_tour(
    network: RoadNetwork,
    base: Snap,
    sites: Sequence[Snap],
    method: str = "Held–Karp",
    algorithm: str = "Dijkstra",
) -> Tour:
    """Visiting order for the sites and the route of every leg."""

    snaps = [base, *sites]
    with network.connected(*snaps) as nodes:
        matrix = _with_access(travel_matrix(network, nodes), snaps)
        unreachable = [site for site in range(1, len(snaps)) if matrix[0][site] == INF]
        keep = [0] + [site for site in range(1, len(snaps)) if site not in unreachable]
        sub = [[matrix[i][j] for j in keep] for i in keep]

        order, cost = ORDERINGS[method](sub)
        order = [keep[index] for index in order]
        stops = [0, *order]
        legs = [
            route_between(network, (nodes[a], nodes[b]), (snaps[a], snaps[b]), algorithm)
            for a, b in zip(stops, stops[1:])
        ]
    complete = len(order) == len(keep) - 1
    return Tour(method, order, legs, float(cost) if complete else INF, unreachable)


def benchmark_tour(
    network: RoadNetwork, base: Snap, sites: Sequence[Snap], repeats: int = 5
) -> Tuple[List[TourBenchmark], Optional[str]]:
    """Compare the ordering methods on the same travel-time matrix."""

    snaps = [base, *sites]
    with network.connected(*snaps) as nodes:
        matrix = _with_access(travel_matrix(network, nodes), snaps)
    keep = [0] + [site for site in range(1, len(snaps)) if matrix[0][site] < INF]
    sub = [[matrix[i][j] for j in keep] for i in keep]

    rows, note = [], None
    for name, solve in ORDERINGS.items():
        if name == "Held–Karp" and len(sub) - 1 > MAX_HELD_KARP_SITES:
            note = f"Held–Karp en çok {MAX_HELD_KARP_SITES} nokta için çalıştırılıyor."
            continue
        (_, cost), time_ms, memory_kb = measure(lambda: solve(sub), repeats)
        rows.append(TourBenchmark(name, float(cost), time_ms, memory_kb))
    return rows, note
