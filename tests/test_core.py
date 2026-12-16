"""Core tests on a small synthetic street grid; no network access needed.

Run from the project folder:  python -m unittest
"""

import random
import unittest

import networkx as nx

from core.algorithms import astar_search, dijkstra_search
from core.coordinate_sys import CoordinateTransformer, haversine
from core.data_manager import RoadNetwork
from core.routing import benchmark, plan_route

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


class SearchTests(unittest.TestCase):
    def test_both_algorithms_match_the_reference_shortest_path(self):
        graph = build_grid(8)
        rng = random.Random(3)
        for data in (d for *_, d in graph.edges(data=True)):
            data["length"] *= rng.uniform(1.0, 2.0)
        for _ in range(100):
            a, b = rng.sample(list(graph), 2)
            expected = nx.shortest_path_length(graph, a, b, weight="length")
            for search in (dijkstra_search, astar_search):
                result = search(graph, a, b)
                self.assertTrue(result.success)
                self.assertAlmostEqual(result.distance, expected, places=6)

    def test_unreachable_target_falls_back_to_the_closest_node(self):
        graph = build_grid(4)
        for u, v, data in graph.edges(data=True):
            if 15 in (u, v):
                data["blocked"] = True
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

    def test_damage_blocks_a_long_road_away_from_its_midpoint(self):
        # 15 m circle near the start of segment 0-1; both directions count as one road.
        self.assertEqual(self.network.damage_area(*at(0, 0.3), 15), 1)
        self.assertTrue(self.network.is_blocked((0, 1, 0)))
        self.assertTrue(self.network.is_blocked((1, 0, 0)))

    def test_snap_skips_blocked_roads(self):
        before = self.network.snap(*at(0.05, 0.5))
        self.assertEqual({before.node, before.other}, {0, 1})
        self.network.damage_area(*at(0, 0.5), 10)
        after = self.network.snap(*at(0.05, 0.5))
        self.assertNotEqual({after.node, after.other}, {0, 1})

    def test_clear_damage_restores_the_original_route(self):
        start, end = self.network.snap(*at(0, 0)), self.network.snap(*at(0, 5))
        original = plan_route(self.network, start, end)
        self.network.damage_area(*at(0, 2.5), 20)
        detour = plan_route(self.network, start, end)
        self.assertGreater(detour.road_m, original.road_m + 100)
        # The pre-disaster route must ignore damage.
        ghost = plan_route(self.network, start, end, ignore_damage=True)
        self.assertAlmostEqual(ghost.road_m, original.road_m)
        self.network.clear_damage()
        self.assertFalse(self.network.has_damage)
        self.assertAlmostEqual(plan_route(self.network, start, end).road_m, original.road_m)


class RouteTests(unittest.TestCase):
    def route(self, start, end, **grid):
        network = RoadNetwork(build_grid(**grid))
        return plan_route(network, network.snap(*start), network.snap(*end))

    def test_route_does_not_double_back_to_the_nearest_node(self):
        # Start is nearer to column 0 but the target lies to the east.
        route = self.route(at(0, 0.2), at(0, 2.8))
        self.assertAlmostEqual(route.road_m, haversine(*at(0, 0.2), *at(0, 2.8)), delta=0.5)

    def test_two_points_on_the_same_segment(self):
        route = self.route(at(0, 0.2), at(0, 0.8))
        self.assertEqual(len(route.coords), 2)
        self.assertAlmostEqual(route.road_m, haversine(*at(0, 0.2), *at(0, 0.8)), delta=0.5)

    def test_same_segment_against_a_one_way_goes_around(self):
        route = self.route(at(0, 0.8), at(0, 0.2), oneway={(0, 1)})
        self.assertTrue(route.reached)
        self.assertGreater(route.road_m, 200)

    def test_isolated_target_reports_the_remaining_gap(self):
        network = RoadNetwork(build_grid())
        start, end = network.snap(*at(0, 0)), network.snap(*at(5, 5))
        for lat, lon in (at(4.5, 5), at(5, 4.5)):
            network.damage_area(lat, lon, 10)
        route = plan_route(network, start, end)
        self.assertFalse(route.reached)
        self.assertGreater(route.gap_m, 50)
        self.assertEqual(route.walk_m, start.walk_m)

    def test_target_on_a_closed_road_is_not_reported_as_reached(self):
        network = RoadNetwork(build_grid())
        target = at(0, 2.5)
        network.damage_area(*target, 10)  # closes 2-3, both end nodes stay reachable
        end = network.snap(*target, ignore_damage=True)
        route = plan_route(network, network.snap(*at(0, 0)), end)
        self.assertFalse(route.reached)
        self.assertAlmostEqual(route.gap_m, haversine(*at(0, 2), *target), delta=0.5)

    def test_benchmark_measures_both_algorithms(self):
        rows = benchmark(RoadNetwork(build_grid()), 0, 35, repeats=2)
        self.assertEqual([row.algorithm for row in rows], ["Dijkstra", "A*"])
        self.assertAlmostEqual(rows[0].road_m, rows[1].road_m)
        self.assertTrue(all(row.time_ms > 0 and row.memory_kb > 0 for row in rows))


if __name__ == "__main__":
    unittest.main()
