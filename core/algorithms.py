"""Pure-Python Dijkstra and A* (no networkx helpers).

Rotalar süreye göre seçilir. Yola araçla çıkılır; araç herhangi bir düğümde bırakılabilir
ve kalan yolun tamamı yürünür. Az hasarlı yollar yalnızca yürünerek geçilir. Bu yüzden
arama düğümler üzerinde değil, (düğüm, yaya mı) durumları üzerinde ilerler.

Acil durum aracı tek yönlü yola ters yönden de girebilir, ama yavaş gider.
"""

from __future__ import annotations

import heapq
from typing import Any, Callable, Dict, Iterable, Iterator, List, NamedTuple, Optional, Tuple

from config import CAR_SPEED_KMH, WALK_SPEED_KMH, WRONG_WAY_SPEED_KMH
from core.coordinate_sys import haversine

INF = float("inf")

# Kenarların "damage" değeri; değer yoksa yol sağlamdır.
NO_DAMAGE, LIGHT, HEAVY = 0, 1, 2

DRIVABLE = (NO_DAMAGE,)
WALKABLE = (NO_DAMAGE, LIGHT)
ANY_DAMAGE = (NO_DAMAGE, LIGHT, HEAVY)

CAR_SPEED = CAR_SPEED_KMH / 3.6  # m/s
WALK_SPEED = WALK_SPEED_KMH / 3.6
WRONG_WAY_SPEED = WRONG_WAY_SPEED_KMH / 3.6

State = Tuple[Any, bool]  # (düğüm, yaya mı)


class SearchResult(NamedTuple):
    path: List[Any]
    on_foot: List[bool]  # path içindeki her adım için: yürünerek mi geçiliyor
    visited: int
    distance: float  # metre
    wrong_way: float  # aracın tek yönlü yolda ters gittiği metre
    duration: float  # saniye
    success: bool


class Move(NamedTuple):
    neighbor: Any
    on_foot: bool
    length: float  # metre
    speed: float  # m/s


def travel_time(meters: float, on_foot: bool) -> float:
    return meters / (WALK_SPEED if on_foot else CAR_SPEED)


def edge_length(G: Any, u: Any, v: Any, allowed: Tuple[int, ...]) -> float:
    """u -> v yönünde, hasarı izin verilen düzeyde olan en kısa kenar; yoksa sonsuz."""

    best = INF
    for data in (G.get_edge_data(u, v) or {}).values():
        if data.get("damage", NO_DAMAGE) in allowed and data["length"] < best:
            best = data["length"]
    return best


def _moves(G: Any, node: Any, on_foot: bool, ignore_damage: bool) -> Iterator[Move]:
    """Bir durumdan yapılabilecek hamleler."""

    drivable = ANY_DAMAGE if ignore_damage else DRIVABLE
    walkable = ANY_DAMAGE if ignore_damage else WALKABLE
    for neighbor in {*G.succ[node], *G.pred[node]}:
        if not on_foot:
            length, speed = edge_length(G, node, neighbor, drivable), CAR_SPEED
            if length == INF:
                length, speed = edge_length(G, neighbor, node, drivable), WRONG_WAY_SPEED
            if length < INF:
                yield Move(neighbor, False, length, speed)

        # Araçtaysa yürümek, aracı burada bırakmak demektir. Yaya için yön fark etmez.
        length = min(
            edge_length(G, node, neighbor, walkable), edge_length(G, neighbor, node, walkable)
        )
        if length < INF:
            yield Move(neighbor, True, length, WALK_SPEED)


def _explore(
    G: Any,
    start: Any,
    ignore_damage: bool,
    estimate: Callable[[State], float],
    durations: Dict[State, float],
    parents: Dict[State, Optional[Tuple[State, Move]]],
    on_foot: bool = False,
) -> Iterator[State]:
    """Durumları en kısa süre sırasıyla kesinleştirir ve her birini verir.

    Bir durum kuyruktan çıktığında süresi artık değişmez (Dijkstra'nın açgözlü seçimi).
    A* için kuyruğun sırası, kalan süre tahmini (estimate) eklenerek belirlenir.
    on_foot: yola yaya çıkılır (aracını daha önce bırakmış bir ekip).
    """

    first: State = (start, on_foot)
    durations[first] = 0.0
    parents[first] = None
    queue: List[Tuple[float, State]] = [(estimate(first), first)]
    visited = set()

    while queue:
        _, current = heapq.heappop(queue)
        if current in visited:
            continue  # kuyruktaki eski, daha kötü bir kayıt
        visited.add(current)
        yield current

        for move in _moves(G, *current, ignore_damage):
            state = (move.neighbor, move.on_foot)
            if state in visited:
                continue
            duration = durations[current] + move.length / move.speed
            if duration < durations.get(state, INF):
                durations[state] = duration
                parents[state] = (current, move)
                heapq.heappush(queue, (duration + estimate(state), state))


def _search(
    G: Any,
    start: Any,
    end: Any,
    ignore_damage: bool,
    informed: bool,
    on_foot: bool = False,
    keep_car: bool = False,
) -> SearchResult:
    """Dijkstra ve A*'ın ortak gövdesi; A* (informed) kuyruğa kalan süre tahminini ekler.

    on_foot: yola yaya çıkılır. keep_car: hedefe araçla varılmalı, araç yolda bırakılmaz.
    """

    target = G.nodes[end]

    def air_distance(node: Any) -> float:
        data = G.nodes[node]
        return haversine(data["y"], data["x"], target["y"], target["x"])

    def estimate(state: State) -> float:
        # Kuş uçuşu mesafe gerçek yolu aşmaz, yaya da bir daha araca binmez. Tahmin bu
        # yüzden hep gerçek sürenin altında kalır ve A* en hızlı rotayı garanti eder.
        return travel_time(air_distance(state[0]), state[1]) if informed else 0.0

    durations: Dict[State, float] = {}
    parents: Dict[State, Optional[Tuple[State, Move]]] = {}
    visited: List[State] = []
    final: Optional[State] = None
    for state in _explore(G, start, ignore_damage, estimate, durations, parents, on_foot):
        visited.append(state)
        if state[0] == end and not (keep_car and state[1]):
            final = state
            break

    success = final is not None
    if final is None:
        # Hedefe ulaşılamadı: ulaşılabilen yerler içinde hedefe en yakın olana git.
        final = min(visited, key=lambda state: (air_distance(state[0]), durations[state]))

    moves: List[Move] = []
    state = final
    while (step := parents[state]) is not None:
        state, move = step
        moves.append(move)
    moves.reverse()

    return SearchResult(
        path=[start] + [move.neighbor for move in moves],
        on_foot=[move.on_foot for move in moves],
        visited=len({node for node, _ in visited}),
        distance=sum(move.length for move in moves),
        wrong_way=sum(move.length for move in moves if move.speed == WRONG_WAY_SPEED),
        duration=durations[final],
        success=success,
    )


def dijkstra_all(
    G: Any, start: Any, targets: Iterable[Any], ignore_damage: bool = False
) -> Dict[Any, float]:
    """Tek kaynaktan birden çok hedefe en kısa süreler (saniye); ulaşılamayan hedef sonsuz.

    Dijkstra durumları süre sırasıyla kesinleştirdiği için bir hedefe ilk varış en hızlı
    varıştır. Bütün hedefler bulununca arama durur.
    """

    remaining = set(targets) - {start}
    times = {target: INF for target in remaining}
    times[start] = 0.0
    durations: Dict[State, float] = {}
    parents: Dict[State, Optional[Tuple[State, Move]]] = {}
    for node, on_foot in _explore(G, start, ignore_damage, lambda _: 0.0, durations, parents):
        if node in remaining:
            times[node] = durations[(node, on_foot)]
            remaining.discard(node)
            if not remaining:
                break
    return times


def dijkstra_modes(
    G: Any, start: Any, targets: Iterable[Any], ignore_damage: bool = False, on_foot: bool = False
) -> Dict[Any, Tuple[float, float]]:
    """Tek kaynaktan birden çok hedefe iki süre: (araçla varış, en hızlı varış).

    Araçla varış, aracın hedefte ekiple birlikte olduğu en kısa süredir; en hızlı varış
    aracın yolda bırakılmasına da izin verir. Yaya çıkan ekibin (on_foot) aracı yoktur.
    Hedefin araç durumu kesinleşene kadar arama sürer: o durum hiç gelmezse süre sonsuz.
    """

    targets = list(targets)
    keep = {target: INF for target in targets}
    fastest = {target: INF for target in targets}
    keep_left = set() if on_foot else set(targets)
    fastest_left = set(targets)
    durations: Dict[State, float] = {}
    parents: Dict[State, Optional[Tuple[State, Move]]] = {}
    for node, walking in _explore(G, start, ignore_damage, lambda _: 0.0, durations, parents, on_foot):
        if node in fastest_left:
            fastest[node] = durations[(node, walking)]
            fastest_left.discard(node)
        if not walking and node in keep_left:
            keep[node] = durations[(node, walking)]
            keep_left.discard(node)
        if not fastest_left and not keep_left:
            break
    return {target: (keep[target], fastest[target]) for target in targets}


def dijkstra_search(
    G: Any, start: Any, end: Any, ignore_damage: bool = False, on_foot: bool = False, keep_car: bool = False
) -> SearchResult:
    return _search(G, start, end, ignore_damage, False, on_foot, keep_car)


def astar_search(
    G: Any, start: Any, end: Any, ignore_damage: bool = False, on_foot: bool = False, keep_car: bool = False
) -> SearchResult:
    return _search(G, start, end, ignore_damage, True, on_foot, keep_car)


ALGORITHMS: Dict[str, Callable[..., SearchResult]] = {
    "Dijkstra": dijkstra_search,
    "A*": astar_search,
}
