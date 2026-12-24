"""Core tests on a small synthetic street grid; no network access needed.

Run from the project folder:  python -m unittest
"""

import itertools
import random
import unittest

import networkx as nx

from core.algorithms import (
    ANY_DAMAGE,
    HEAVY,
    INF,
    LIGHT,
    NO_DAMAGE,
    WRONG_WAY_SPEED,
    astar_search,
    dijkstra_all,
    dijkstra_modes,
    dijkstra_search,
    travel_time,
)
from core.coordinate_sys import CoordinateTransformer, haversine
from core.data_manager import RoadNetwork
from core.routing import benchmark, plan_route
from core.tour import (
    MODES,
    TravelTimes,
    benchmark_tour,
    greedy_order,
    greedy_tour,
    held_karp_order,
    held_karp_tour,
    plan_tour,
    tour_cost,
    tour_time,
)

LAT0, LON0, STEP = 40.98, 29.02, 0.001  # one step is ~111 m north, ~84 m east


def build_grid(size=6, oneway=()):
    graph = nx.MultiDiGraph(crs="EPSG:4326")
    for row in range(size):
        for col in range(size):
            graph.add_node(row * size + col, y=LAT0 + row * STEP, x=LON0 + col * STEP)

    def connect(a, b):
        p, q = graph.nodes[a], graph.nodes[b]
        length = haversine(p["y"], p["x"], q["y"], q["x"])
        graph.add_edge(a, b, length=length)
        if (a, b) not in oneway:
            graph.add_edge(b, a, length=length)

    for row in range(size):
        for col in range(size):
            node = row * size + col
            if col + 1 < size:
                connect(node, node + 1)
            if row + 1 < size:
                connect(node, node + size)
    return graph


def at(row, col):
    return LAT0 + row * STEP, LON0 + col * STEP


def reference_duration(graph, start, end):
    """Fastest trip found by networkx on an explicit car layer plus foot layer."""

    layers = nx.DiGraph()

    def link(a, b, seconds):
        if not layers.has_edge(a, b) or layers.edges[a, b]["s"] > seconds:
            layers.add_edge(a, b, s=seconds)

    for node in graph:
        layers.add_node((node, False))
    for u, v, data in graph.edges(data=True):
        level, length = data.get("damage", NO_DAMAGE), data["length"]
        if level == NO_DAMAGE:
            link((u, False), (v, False), travel_time(length, False))
            link((v, False), (u, False), length / WRONG_WAY_SPEED)
        if level != HEAVY:
            for a, b in ((u, v), (v, u)):
                for walking in (False, True):  # leave the car here, or walk on
                    link((a, walking), (b, True), travel_time(length, True))
    reachable = nx.single_source_dijkstra_path_length(layers, (start, False), weight="s")
    return min(reachable.get((end, walking), INF) for walking in (False, True))


class SearchTests(unittest.TestCase):
    def test_both_algorithms_match_a_reference_with_random_damage(self):
        rng = random.Random(3)
        walked = unreachable = 0
        for _ in range(60):
            graph = build_grid(7, oneway={(1, 2), (9, 16), (24, 25)})
            for *_, data in graph.edges(data=True):
                data["length"] *= rng.uniform(1.0, 2.0)
                data["damage"] = rng.choices((NO_DAMAGE, LIGHT, HEAVY), (4, 2, 5))[0]
            for _ in range(10):
                a, b = rng.sample(list(graph), 2)
                expected = reference_duration(graph, a, b)
                for search in (dijkstra_search, astar_search):
                    result = search(graph, a, b)
                    self.assertEqual(result.success, expected < INF)
                    if result.success:
                        self.assertAlmostEqual(result.duration, expected, places=6)
                        # The car is never picked up again.
                        self.assertEqual(result.on_foot, sorted(result.on_foot))
                walked += result.success and any(result.on_foot)
                unreachable += not result.success
        self.assertGreater(walked, 20)
        self.assertGreater(unreachable, 10)

    def test_unreachable_target_falls_back_to_the_closest_node(self):
        graph = build_grid(4)
        for u, v, data in graph.edges(data=True):
            if 15 in (u, v):
                data["damage"] = HEAVY
        result = dijkstra_search(graph, 0, 15)
        self.assertFalse(result.success)
        self.assertIn(result.path[-1], (11, 14))


class CoordinateTests(unittest.TestCase):
    def test_plane_is_metric_on_both_axes_and_reversible(self):
        transformer = CoordinateTransformer(build_grid())
        x0, y0 = transformer.geo_to_screen(*at(0, 0))
        for target in (at(0, 3), at(3, 0), at(2, 4)):
            x, y = transformer.geo_to_screen(*target)
            plane = ((x - x0) ** 2 + (y - y0) ** 2) ** 0.5
            self.assertAlmostEqual(plane, haversine(*at(0, 0), *target), delta=0.5)
            lat, lon = transformer.screen_to_geo(x, y)
            self.assertAlmostEqual(lat, target[0], places=9)
            self.assertAlmostEqual(lon, target[1], places=9)


class NetworkTests(unittest.TestCase):
    def setUp(self):
        self.network = RoadNetwork(build_grid())

    def test_far_location_is_rejected(self):
        self.assertIsNone(self.network.snap(39.93, 32.85))

    def test_damage_hits_a_long_road_away_from_its_midpoint(self):
        # 15 m circle near the start of segment 0-1; both directions count as one road.
        self.assertEqual(self.network.damage_area(*at(0, 0.3), 15), 1)
        self.assertEqual(self.network.damage_level((0, 1, 0)), HEAVY)
        self.assertEqual(self.network.damage_level((1, 0, 0)), HEAVY)

    def test_heavy_damage_overrides_light_but_not_the_other_way(self):
        spot = at(0, 0.5)
        self.assertEqual(self.network.damage_area(*spot, 10, LIGHT), 1)
        self.assertEqual(self.network.damage_area(*spot, 10, HEAVY), 1)
        self.assertEqual(self.network.damage_area(*spot, 10, LIGHT), 0)
        self.assertEqual(self.network.damage_level((0, 1, 0)), HEAVY)

    def test_start_prefers_an_undamaged_road_and_end_accepts_light_damage(self):
        spot = at(0.05, 0.5)
        self.network.damage_area(*at(0, 0.5), 10, LIGHT)
        start, end = self.network.snap_start(*spot), self.network.snap_end(*spot)
        self.assertNotEqual({start.u, start.v}, {0, 1})
        self.assertEqual({end.u, end.v}, {0, 1})


class RouteTests(unittest.TestCase):
    def route(self, start, end, **grid):
        network = RoadNetwork(build_grid(**grid))
        return plan_route(network, network.snap_start(*start), network.snap_end(*end))

    def plan(self, network, start, end, **options):
        return plan_route(network, network.snap_start(*start), network.snap_end(*end), **options)

    def test_heavy_damage_forces_a_detour_until_it_is_cleared(self):
        network = RoadNetwork(build_grid())
        ends = at(0, 0), at(0, 5)
        original = self.plan(network, *ends)
        network.damage_area(*at(0, 2.5), 20)
        detour = self.plan(network, *ends)
        self.assertGreater(detour.drive_m, original.drive_m + 100)
        # The pre-disaster route must ignore damage.
        ghost = self.plan(network, *ends, ignore_damage=True)
        self.assertAlmostEqual(ghost.duration_s, original.duration_s)
        network.clear_damage()
        self.assertFalse(network.has_damage)
        self.assertAlmostEqual(self.plan(network, *ends).duration_s, original.duration_s)

    def test_short_drive_around_beats_walking_through_light_damage(self):
        network = RoadNetwork(build_grid())
        network.damage_area(*at(0, 2.5), 20, LIGHT)
        route = self.plan(network, at(0, 0), at(0, 5))
        self.assertIsNone(route.parking)
        self.assertEqual(route.walk_m, route.access_m)

    def test_walks_through_light_damage_when_driving_around_is_impossible(self):
        network = RoadNetwork(build_grid())
        for row in range(6):  # cut the whole town between columns 2 and 3
            network.damage_area(*at(row, 2.5), 10, LIGHT if row == 0 else HEAVY)
        route = self.plan(network, at(0, 0), at(0, 5))
        self.assertTrue(route.reached)
        self.assertEqual([leg.on_foot for leg in route.legs], [False, True])
        self.assertAlmostEqual(haversine(*route.parking, *at(0, 2)), 0, delta=0.5)
        # The car stays behind, so everything after it is walked.
        self.assertAlmostEqual(route.drive_m, haversine(*at(0, 0), *at(0, 2)), delta=0.5)
        self.assertAlmostEqual(route.walk_m, haversine(*at(0, 2), *at(0, 5)), delta=0.5)

    def test_target_on_a_lightly_damaged_road_is_reached_on_foot(self):
        network = RoadNetwork(build_grid())
        network.damage_area(*at(0, 3.5), 10, LIGHT)
        route = self.plan(network, at(0, 0), at(0, 3.4))
        self.assertTrue(route.reached)
        self.assertAlmostEqual(route.walk_m, haversine(*at(0, 3), *at(0, 3.4)), delta=0.5)

    def test_trip_is_walked_when_only_light_damage_surrounds_the_start(self):
        network = RoadNetwork(build_grid())
        network.damage_area(*at(0, 0), 150, LIGHT)
        route = self.plan(network, at(0, 0), at(0, 5))
        self.assertTrue(route.reached)
        self.assertEqual(route.drive_m, 0)

    def test_route_does_not_double_back_to_the_nearest_node(self):
        # Start is nearer to column 0 but the target lies to the east.
        route = self.route(at(0, 0.2), at(0, 2.8))
        self.assertAlmostEqual(route.drive_m, haversine(*at(0, 0.2), *at(0, 2.8)), delta=0.5)

    def test_two_points_on_the_same_segment(self):
        route = self.route(at(0, 0.2), at(0, 0.8))
        self.assertEqual(len(route.legs[0].coords), 2)
        self.assertAlmostEqual(route.drive_m, haversine(*at(0, 0.2), *at(0, 0.8)), delta=0.5)

    def test_short_hop_against_a_one_way_is_driven_slowly(self):
        route = self.route(at(0, 0.8), at(0, 0.2), oneway={(0, 1)})
        hop = haversine(*at(0, 0.8), *at(0, 0.2))
        self.assertTrue(route.reached)
        self.assertAlmostEqual(route.wrong_way_m, hop, delta=0.5)
        self.assertAlmostEqual(route.duration_s, hop / WRONG_WAY_SPEED, delta=0.5)

    def test_car_prefers_the_legal_way_when_it_is_not_much_longer(self):
        # 1 -> 0 is wrong-way (84 m at 10 km/h); around the block is 306 m at 30 km/h,
        # so one block loses, but two wrong-way blocks in a row do not pay off.
        route = self.route(at(0, 2), at(0, 0), oneway={(0, 1), (1, 2)})
        self.assertEqual(route.wrong_way_m, 0)
        self.assertEqual(route.walk_m, route.access_m)

    def test_car_escapes_through_a_one_way_instead_of_walking_far(self):
        # The corner's two-way exit is lightly damaged; the other street points inwards.
        graph = build_grid(oneway={(6, 0)})
        graph.remove_edge(0, 6)
        graph.add_edge(6, 0, length=haversine(*at(1, 0), *at(0, 0)))
        network = RoadNetwork(graph)
        network.damage_area(*at(0, 0.5), 10, LIGHT)
        route = self.plan(network, at(0.1, 0), at(5, 5))
        self.assertTrue(route.reached)
        self.assertEqual(route.walk_m, route.access_m)
        self.assertGreater(route.wrong_way_m, 50)

    def test_routes_never_turn_back_on_themselves(self):
        rng = random.Random(11)
        for _ in range(60):
            oneway = {(n, n + 1) for n in rng.sample([n for n in range(36) if n % 6 < 5], 12)}
            network = RoadNetwork(build_grid(oneway=oneway))
            network.scatter_damage(5, HEAVY, rng)
            network.scatter_damage(5, LIGHT, rng)
            ends = [at(rng.uniform(0, 5), rng.randint(0, 5)) for _ in range(2)]
            if network.snap_start(*ends[0]) is None:
                continue
            route = self.plan(network, *ends)
            points = [p for leg in route.legs for p in leg.coords]
            points = [p for i, p in enumerate(points) if i == 0 or p != points[i - 1]]
            for a, b, c in zip(points, points[1:], points[2:]):
                straight = haversine(*a, *c)
                self.assertGreater(straight, abs(haversine(*a, *b) - haversine(*b, *c)) + 0.01)

    def test_isolated_target_reports_the_remaining_gap(self):
        network = RoadNetwork(build_grid())
        network.damage_area(*at(5, 5), 120)
        route = self.plan(network, at(0, 0), at(5, 5))
        self.assertFalse(route.reached)
        self.assertGreater(route.gap_m, 50)

    def test_target_on_a_closed_road_is_not_reported_as_reached(self):
        network = RoadNetwork(build_grid())
        target = at(0, 2.5)
        network.damage_area(*target, 10)  # closes 2-3, both end nodes stay reachable
        end = network.snap(*target, ANY_DAMAGE)
        route = plan_route(network, network.snap_start(*at(0, 0)), end)
        self.assertFalse(route.reached)
        self.assertAlmostEqual(route.gap_m, haversine(*at(0, 2), *target), delta=0.5)

    def test_planning_leaves_the_graph_unchanged(self):
        network = RoadNetwork(build_grid())
        size = len(network.graph), network.graph.number_of_edges()
        self.plan(network, at(0, 0.3), at(0, 0.7))
        self.assertEqual((len(network.graph), network.graph.number_of_edges()), size)

    def test_benchmark_measures_both_algorithms(self):
        network = RoadNetwork(build_grid())
        rows = benchmark(network, network.snap(*at(0, 0)), network.snap(*at(5, 5)), repeats=2)
        self.assertEqual([row.algorithm for row in rows], ["Dijkstra", "A*"])
        self.assertAlmostEqual(rows[0].duration_s, rows[1].duration_s)
        self.assertTrue(all(row.time_ms > 0 and row.memory_kb > 0 for row in rows))


def random_matrix(rng, size, unreachable=0.0):
    return [
        [0.0 if i == j else (INF if rng.random() < unreachable else rng.uniform(10, 500))
         for j in range(size)]
        for i in range(size)
    ]


class OrderingTests(unittest.TestCase):
    def brute_force(self, matrix):
        orders = itertools.permutations(range(1, len(matrix)))
        return min(tour_cost(matrix, order) for order in orders)

    def test_held_karp_matches_trying_every_order(self):
        rng = random.Random(8)
        for size in range(1, 8):
            for _ in range(25):
                matrix = random_matrix(rng, size, unreachable=0.15)
                order, cost = held_karp_order(matrix)
                expected = self.brute_force(matrix)
                self.assertEqual(cost, expected) if expected == INF else self.assertAlmostEqual(cost, expected)
                if cost < INF:
                    self.assertEqual(sorted(order), list(range(1, size)))
                    self.assertAlmostEqual(tour_cost(matrix, order), cost)

    def test_greedy_is_never_better_than_optimal_and_sometimes_worse(self):
        rng = random.Random(9)
        worse = 0
        for _ in range(200):
            matrix = random_matrix(rng, 7)
            greedy, greedy_cost = greedy_order(matrix)
            _, best = held_karp_order(matrix)
            self.assertAlmostEqual(tour_cost(matrix, greedy), greedy_cost)
            self.assertGreaterEqual(greedy_cost, best - 1e-9)
            worse += greedy_cost > best + 1e-9
        self.assertGreater(worse, 50)

    def test_greedy_falls_into_the_classic_trap(self):
        # Base at 0 on a straight road, sites at 1, -2 and 4. Greedy takes the nearest
        # site (1) first and has to cross the base twice: 1 + 3 + 6 = 10. Going to -2
        # first costs 2 + 3 + 3 = 8.
        positions = [0, 1, -2, 4]
        matrix = [[abs(a - b) for b in positions] for a in positions]
        self.assertEqual(greedy_order(matrix), ([1, 2, 3], 10))
        self.assertEqual(held_karp_order(matrix), ([2, 1, 3], 8))


class TourTests(unittest.TestCase):
    def setUp(self):
        self.network = RoadNetwork(build_grid())
        self.base = self.network.snap_start(*at(0, 0))

    def sites(self, *points):
        return [self.network.snap_end(*point) for point in points]

    def test_dijkstra_all_agrees_with_single_searches(self):
        graph = self.network.graph
        targets = [5, 17, 30, 35]
        times = dijkstra_all(graph, 0, targets)
        for target in targets:
            self.assertAlmostEqual(times[target], dijkstra_search(graph, 0, target).duration)

    def test_tour_legs_add_up_to_the_planned_time(self):
        sites = self.sites(at(5, 0.5), at(0, 4.5), at(3, 3.3), at(0, 4.2))  # two on one road
        for method in ("Greedy", "Held–Karp"):
            tour = plan_tour(self.network, self.base, sites, method)
            self.assertEqual(sorted(tour.order), [1, 2, 3, 4])
            self.assertAlmostEqual(sum(leg.duration_s for leg in tour.legs), tour.duration_s, delta=0.01)
            self.assertTrue(all(leg.reached for leg in tour.legs))
        self.assertEqual(len(self.network.graph), 36)  # temporary points removed

    def test_unreachable_site_is_left_out(self):
        self.network.damage_area(*at(5, 5), 120)
        tour = plan_tour(self.network, self.base, self.sites(at(1, 1.5), at(5, 5)))
        self.assertEqual(tour.unreachable, [2])
        self.assertEqual(tour.order, [1])
        self.assertLess(tour.duration_s, INF)

    def test_benchmark_reports_both_methods(self):
        rows, note = benchmark_tour(self.network, self.base, self.sites(at(5, 0), at(0, 5), at(5, 5)), repeats=1)
        self.assertIsNone(note)
        self.assertEqual([row.method for row in rows], ["Greedy", "Held–Karp"])
        self.assertGreaterEqual(rows[0].duration_s, rows[1].duration_s - 1e-9)


def random_times(rng, size):
    """Travel times where keeping the car is sometimes slower or impossible."""

    fastest = [[0.0 if i == j else rng.uniform(10, 500) for j in range(size)] for i in range(size)]
    keep, walk = [], []
    for i in range(size):
        keep.append([])
        walk.append([])
        for j in range(size):
            roll, value = rng.random(), fastest[i][j]
            keep[i].append(value if i == j or roll < 0.5 else (value + rng.uniform(1, 300) if roll < 0.85 else INF))
            walk[i].append(value * rng.uniform(2, 6))
    return TravelTimes(keep, fastest, walk)


class CarTourTests(unittest.TestCase):
    """One car for the whole trip: once it is left on the road, the rest is walked."""

    def brute_force(self, times):
        sites = len(times.keep) - 1
        return min(
            (tour_time(times, order, modes)
             for order in itertools.permutations(range(1, sites + 1))
             for modes in itertools.product(MODES, repeat=sites)),
            default=0.0,
        )

    def test_held_karp_matches_trying_every_order_and_mode(self):
        rng = random.Random(11)
        for size in range(1, 6):
            for _ in range(25):
                times = random_times(rng, size)
                order, modes, cost = held_karp_tour(times)
                self.assertAlmostEqual(cost, self.brute_force(times))
                self.assertEqual(sorted(order), list(range(1, size)))
                self.assertAlmostEqual(tour_time(times, order, modes), cost)

    def test_with_the_car_always_kept_it_is_the_classic_algorithm(self):
        rng = random.Random(12)
        for _ in range(30):
            matrix = random_matrix(rng, 6)
            never = [[INF] * 6 for _ in range(6)]
            _, _, cost = held_karp_tour(TravelTimes(matrix, matrix, never))
            self.assertAlmostEqual(cost, held_karp_order(matrix)[1])

    def test_greedy_is_never_better_than_optimal(self):
        rng = random.Random(13)
        for _ in range(100):
            times = random_times(rng, 6)
            order, modes, cost = greedy_tour(times)
            self.assertAlmostEqual(tour_time(times, order, modes), cost)
            self.assertGreaterEqual(cost, held_karp_tour(times)[2] - 1e-9)

    def test_modes_agree_with_single_searches(self):
        network = RoadNetwork(build_grid())
        network.damage_area(*at(3, 3.5), 10, LIGHT)  # the car cannot use road 21-22
        graph, targets = network.graph, [5, 21, 22, 35]
        by_car = dijkstra_modes(graph, 0, targets)
        on_foot = dijkstra_modes(graph, 0, targets, on_foot=True)
        for target in targets:
            keep, fastest = by_car[target]
            self.assertAlmostEqual(keep, dijkstra_search(graph, 0, target, keep_car=True).duration)
            self.assertAlmostEqual(fastest, dijkstra_search(graph, 0, target).duration)
            self.assertEqual(on_foot[target][0], INF)
            self.assertAlmostEqual(on_foot[target][1], dijkstra_search(graph, 0, target, on_foot=True).duration)

    def test_after_the_car_is_left_every_leg_is_walked(self):
        # Site 1 lies on a lightly damaged road near the base: the car must stay behind
        # to reach it. Site 2 is far away. Going to site 1 first (Greedy) means walking all
        # the way to site 2; Held–Karp drives to site 2 first and leaves the car last.
        network = RoadNetwork(build_grid())
        network.damage_area(*at(0, 1.5), 10, LIGHT)
        base = network.snap_start(*at(0, 0))
        sites = [network.snap_end(*at(0, 1.5)), network.snap_end(*at(5, 5))]

        best = plan_tour(network, base, sites, "Held–Karp")
        self.assertEqual(best.order, [2, 1])
        self.assertTrue(all(not leg.on_foot for leg in best.legs[0].legs))
        self.assertIsNotNone(best.legs[1].parking)

        greedy = plan_tour(network, base, sites, "Greedy")
        self.assertEqual(greedy.order, [1, 2])
        self.assertEqual(greedy.legs[1].drive_m, 0)
        self.assertGreater(greedy.duration_s, best.duration_s)

        for tour in (best, greedy):
            self.assertAlmostEqual(sum(leg.duration_s for leg in tour.legs), tour.duration_s, delta=0.01)
            car_left = False
            for leg in tour.legs:
                if car_left:
                    self.assertEqual(leg.drive_m, 0)
                car_left = car_left or leg.legs[-1].on_foot
        self.assertEqual(len(network.graph), 36)


if __name__ == "__main__":
    unittest.main()
