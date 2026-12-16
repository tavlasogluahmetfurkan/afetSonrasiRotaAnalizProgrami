"""Pure-Python Dijkstra and A* (no networkx helpers)."""

from __future__ import annotations

import heapq
from typing import Any, Callable, Dict, List, NamedTuple, Tuple

from core.coordinate_sys import haversine

INF = float("inf")


class SearchResult(NamedTuple):
    path: List[Any]
    visited: int
    distance: float
    success: bool


def get_best_edge_weight(G: Any, u: Any, v: Any, ignore_damage: bool = False) -> float:
    """İki düğüm arasındaki en kısa açık kenarın uzunluğu (metre); yoksa sonsuz."""

    best = INF
    for data in (G.get_edge_data(u, v) or {}).values():
        if data.get("blocked", False) and not ignore_damage:
            continue
        best = min(best, float(data.get("length", 1.0)))
    return best


def heuristic(G: Any, u: Any, v: Any) -> float:
    """Kuş uçuşu mesafe (metre).

    Gerçek yol mesafesini asla aşmaz; A*'ın en kısa yolu garanti etmesi buna bağlıdır.
    """

    a, b = G.nodes[u], G.nodes[v]
    return haversine(a["y"], a["x"], b["y"], b["x"])


def _reconstruct_path(parents: Dict[Any, Any], end: Any) -> List[Any]:
    path: List[Any] = []
    cur = end
    while cur is not None:
        path.append(cur)
        cur = parents[cur]
    path.reverse()
    return path


def _best_first_search(
    G: Any, start: Any, end: Any, ignore_damage: bool, estimate: Callable[[Any], float]
) -> SearchResult:
    """Dijkstra ve A*'ın ortak gövdesi; tek fark kuyruğun öncelik tahminidir."""

    queue: List[Tuple[float, Any]] = [(estimate(start), start)]
    distances: Dict[Any, float] = {start: 0.0}
    parents: Dict[Any, Any] = {start: None}
    visited = set()

    while queue:
        _, current = heapq.heappop(queue)
        if current in visited:
            continue
        visited.add(current)

        if current == end:
            return SearchResult(
                _reconstruct_path(parents, end), len(visited), distances[end], True
            )

        for neighbor in G.neighbors(current):
            if neighbor in visited:
                continue
            weight = get_best_edge_weight(G, current, neighbor, ignore_damage)
            if weight == INF:
                continue
            new_dist = distances[current] + weight
            if new_dist < distances.get(neighbor, INF):
                distances[neighbor] = new_dist
                parents[neighbor] = current
                heapq.heappush(queue, (new_dist + estimate(neighbor), neighbor))

    # Hedefe ulaşılamadı: ulaşılabilen düğümler içinde hedefe en yakın olana git.
    nearest = min(visited, key=lambda n: heuristic(G, n, end))
    return SearchResult(
        _reconstruct_path(parents, nearest), len(visited), distances[nearest], False
    )


def dijkstra_search(G: Any, start: Any, end: Any, ignore_damage: bool = False) -> SearchResult:
    return _best_first_search(G, start, end, ignore_damage, lambda _node: 0.0)


def astar_search(G: Any, start: Any, end: Any, ignore_damage: bool = False) -> SearchResult:
    return _best_first_search(G, start, end, ignore_damage, lambda node: heuristic(G, node, end))


ALGORITHMS: Dict[str, Callable[..., SearchResult]] = {
    "Dijkstra": dijkstra_search,
    "A*": astar_search,
}
