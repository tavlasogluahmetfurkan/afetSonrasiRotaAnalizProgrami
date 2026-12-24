"""Order in which a rescue team visits several sites.

The team starts at the base (index 0 of the matrix) and visits every site once, without
returning. This is the open, asymmetric travelling salesman problem: one-way roads make
the travel time from i to j differ from j to i.

    greedy_order     Greedy Nearest Neighbor: O(n^2) time, O(n) memory. Fast, approximate.
    held_karp_order  Held-Karp dynamic programming: O(2^n * n^2) time, O(2^n * n) memory.
                     Always optimal; only usable for small n.

These two work on one travel-time matrix and are the textbook algorithms the experiments
measure.

The application adds one fact: the team has one car. While it drives from site to site the
car comes along, but once a leg leaves the car on the road (the only way past a lightly
damaged road) the team has no car any more and walks every later leg. Leaving the car
early can therefore slow down every leg after it, and the order has to weigh that. So the
state is (site, still has the car), with three travel times per pair of points
(TravelTimes):

    greedy_tour      Greedy on these states: always the quickest next site from where the
                     team stands, with or without its car. O(n^2) time, O(n) memory.
    held_karp_tour   Held-Karp on these states: best[mask][j][car]. Twice the states and
                     twice the choices per state, so still O(2^n * n^2) time and
                     O(2^n * n) memory.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from core.algorithms import INF, dijkstra_modes, travel_time
from core.data_manager import RoadNetwork, Snap
from core.routing import Route, measure, route_between

Matrix = Sequence[Sequence[float]]

MAX_HELD_KARP_SITES = 12  # 2^12 * 12 table entries; larger inputs take seconds

CAR, FOOT = 0, 1  # how the team reaches a site: with its car, or on foot without it
MODES = (CAR, FOOT)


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


# --- One car for the whole trip ---------------------------------------------------

@dataclass(frozen=True)
class TravelTimes:
    """Seconds between the base (0) and the sites, for each way of making a leg.

    keep:    by car, arriving with the car, so it is there for the next leg
    fastest: any way; when that means leaving the car on the road, the team walks on
    walk:    on foot only, for a team that has already left its car
    """

    keep: Matrix
    fastest: Matrix
    walk: Matrix

    def leg(self, origin: int, mode: int, site: int, arrival: int) -> float:
        """Time of one leg from origin (reached in mode) to site, arriving in arrival."""

        if mode == FOOT:
            return self.walk[origin][site] if arrival == FOOT else INF
        if arrival == CAR:
            return self.keep[origin][site]
        # The car stays behind on the way: only worth it when it is quicker.
        fastest = self.fastest[origin][site]
        return fastest if fastest < self.keep[origin][site] else INF

    def subset(self, keep: Sequence[int]) -> "TravelTimes":
        def cut(matrix: Matrix) -> List[List[float]]:
            return [[matrix[i][j] for j in keep] for i in keep]

        return TravelTimes(cut(self.keep), cut(self.fastest), cut(self.walk))


def tour_time(times: TravelTimes, order: Sequence[int], modes: Sequence[int]) -> float:
    """Total time of visiting the sites in order, reaching each in the mode given."""

    total, origin, mode = 0.0, 0, CAR
    for site, arrival in zip(order, modes):
        total += times.leg(origin, mode, site, arrival)
        origin, mode = site, arrival
    return total


def greedy_tour(times: TravelTimes) -> Tuple[List[int], List[int], float]:
    """Greedy Nearest Neighbor with one car: always the quickest next site from here.

    With the car, the quickest way may leave it on the road; the greedy step takes it all
    the same, without asking what that costs the later legs.
    """

    unvisited = set(range(1, len(times.keep)))
    order: List[int] = []
    modes: List[int] = []
    origin, mode, cost = 0, CAR, 0.0
    while unvisited:
        seconds, site, arrival = min(
            (times.leg(origin, mode, site, arrival), site, arrival) for site in unvisited for arrival in MODES
        )
        if seconds == INF:
            return order, modes, INF
        cost += seconds
        order.append(site)
        modes.append(arrival)
        unvisited.remove(site)
        origin, mode = site, arrival
    return order, modes, cost


def held_karp_tour(times: TravelTimes) -> Tuple[List[int], List[int], float]:
    """Held-Karp with one car: best[mask][j][m] adds how site j was reached (m).

        best[{j}][j][m]  = leg(base, car, j, m)
        best[mask][j][m] = min over k in mask - {j} and k's mode mk of
                           best[mask - {j}][k][mk] + leg(k, mk, j, m)

    A team on foot stays on foot, so the walking legs never lead back to the car.
    """

    sites = len(times.keep) - 1
    if sites == 0:
        return [], [], 0.0
    # One matrix per pair (mode at k, mode at j), so the inner loop only adds.
    step = [[[[times.leg(k, mode, j, arrival) for j in range(sites + 1)] for k in range(sites + 1)]
             for arrival in MODES] for mode in MODES]
    full = (1 << sites) - 1
    best = [[[INF, INF] for _ in range(sites)] for _ in range(full + 1)]
    came_from: List[List[List[Optional[Tuple[int, int]]]]] = [
        [[None, None] for _ in range(sites)] for _ in range(full + 1)
    ]
    for j in range(sites):
        for arrival in MODES:
            best[1 << j][j][arrival] = step[CAR][arrival][0][j + 1]

    for mask in range(1, full + 1):
        for j in range(sites):
            if not mask & (1 << j) or mask == 1 << j:
                continue
            previous = mask ^ (1 << j)
            for arrival in MODES:
                value, choice = INF, None
                for k in range(sites):
                    if not previous & (1 << k):
                        continue
                    for mode in MODES:
                        before = best[previous][k][mode]
                        if before < INF:
                            cost = before + step[mode][arrival][k + 1][j + 1]
                            if cost < value:
                                value, choice = cost, (k, mode)
                best[mask][j][arrival] = value
                came_from[mask][j][arrival] = choice

    last = min(((j, arrival) for j in range(sites) for arrival in MODES), key=lambda s: best[full][s[0]][s[1]])
    cost = best[full][last[0]][last[1]]
    if cost == INF:
        return [], [], INF

    order: List[int] = []
    modes: List[int] = []
    mask, state = full, last
    while state is not None:
        j, arrival = state
        order.append(j + 1)
        modes.append(arrival)
        mask, state = mask ^ (1 << j), came_from[mask][j][arrival]
    order.reverse()
    modes.reverse()
    return order, modes, cost


ORDERINGS = {
    "Greedy": greedy_tour,
    "Held–Karp": held_karp_tour,
}


def travel_times(network: RoadNetwork, nodes: Sequence[int], ignore_damage: bool = False) -> TravelTimes:
    """The three travel times between every pair of the given (connected) points.

    Two Dijkstra searches per point: one setting out by car, one on foot.
    """

    keep, fastest, walk = [], [], []
    for source in nodes:
        by_car = dijkstra_modes(network.graph, source, nodes, ignore_damage)
        on_foot = dijkstra_modes(network.graph, source, nodes, ignore_damage, on_foot=True)
        keep.append([by_car[target][0] for target in nodes])
        fastest.append([by_car[target][1] for target in nodes])
        walk.append([on_foot[target][1] for target in nodes])
    return TravelTimes(keep, fastest, walk)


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


def _with_access(times: TravelTimes, snaps: Sequence[Snap]) -> TravelTimes:
    """Add the walk from each point to its road, so legs and matrix agree."""

    walk = [travel_time(snap.access_m, on_foot=True) for snap in snaps]

    def add(matrix: Matrix) -> List[List[float]]:
        return [
            [0.0 if i == j else value + walk[i] + walk[j] for j, value in enumerate(row)]
            for i, row in enumerate(matrix)
        ]

    return TravelTimes(add(times.keep), add(times.fastest), add(times.walk))


def _reachable(times: TravelTimes, sites: int) -> List[int]:
    """The base and every site it can reach at all (by car, on foot, or both)."""

    return [0] + [site for site in range(1, sites + 1) if times.fastest[0][site] < INF]


def plan_tour(
    network: RoadNetwork,
    base: Snap,
    sites: Sequence[Snap],
    method: str = "Held–Karp",
    algorithm: str = "Dijkstra",
) -> Tour:
    """Visiting order for the sites and the route of every leg.

    Once a leg leaves the car on the road, every later leg is walked.
    """

    snaps = [base, *sites]
    with network.connected(*snaps) as nodes:
        times = _with_access(travel_times(network, nodes), snaps)
        keep = _reachable(times, len(sites))
        unreachable = [site for site in range(1, len(snaps)) if site not in keep]

        order, modes, cost = ORDERINGS[method](times.subset(keep))
        order = [keep[index] for index in order]
        legs, origin, mode = [], 0, CAR
        for site, arrival in zip(order, modes):
            legs.append(route_between(
                network, (nodes[origin], nodes[site]), (snaps[origin], snaps[site]), algorithm,
                on_foot=mode == FOOT, keep_car=mode == CAR and arrival == CAR,
            ))
            origin, mode = site, arrival
    complete = len(order) == len(keep) - 1
    return Tour(method, order, legs, float(cost) if complete else INF, unreachable)


def benchmark_tour(
    network: RoadNetwork, base: Snap, sites: Sequence[Snap], repeats: int = 5
) -> Tuple[List[TourBenchmark], Optional[str]]:
    """Compare the ordering methods on the same travel times."""

    snaps = [base, *sites]
    with network.connected(*snaps) as nodes:
        times = _with_access(travel_times(network, nodes), snaps)
    sub = times.subset(_reachable(times, len(sites)))

    rows, note = [], None
    for name, solve in ORDERINGS.items():
        if name == "Held–Karp" and len(sub.keep) - 1 > MAX_HELD_KARP_SITES:
            note = f"Held–Karp en çok {MAX_HELD_KARP_SITES} nokta için çalıştırılıyor."
            continue
        (_, _, cost), time_ms, memory_kb = measure(lambda: solve(sub), repeats)
        rows.append(TourBenchmark(name, float(cost), time_ms, memory_kb))
    return rows, note
