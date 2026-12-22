"""Experiments for the report: correctness, run time, memory, solution quality, scale.

Run from the project folder after benchmarks.download_map:

    venv\\Scripts\\python -m benchmarks.scalability

Results go to docs/deney/ as CSV files, a Markdown summary and PNG charts.
"""

from __future__ import annotations

import csv
import math
import platform
import random
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import networkx as nx
import osmnx as ox

from benchmarks.charts import line_chart
from benchmarks.download_map import GRAPH_FILE
from core.algorithms import ALGORITHMS, HEAVY, INF, LIGHT, dijkstra_all
from core.data_manager import load_graph
from core.routing import measure
from core.tour import greedy_order, held_karp_order, tour_cost

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "deney"
SEED = 2026

PATH_SIZES = [100, 1_000, 5_000, 10_000, 50_000]
PATH_PAIRS = 20  # random start/target pairs per size, the same in both scenarios
PATH_REPEATS = 3  # timed runs per pair; the median is kept
SCAN_STARTS = 3  # start nodes for the full Dijkstra scan
DAMAGE_SHARE = 0.05  # share of roads given each damage level in the damaged scenario

TOUR_SIZES = list(range(3, 13))  # sites; Held-Karp is exponential
TOUR_INSTANCES = 15
HELD_KARP_GROWTH = [13, 14, 15]  # single larger runs that show the 2^n growth
GREEDY_SIZES = [100, 500, 1_000, 2_000]  # sites; a 2000 x 2000 matrix of Python floats is ~130 MB


def log(message: str) -> None:
    print(f"{time.strftime('%H:%M:%S')}  {message}", flush=True)


def environment() -> Dict[str, str]:
    def powershell(command: str) -> str:
        try:
            return subprocess.run(
                ["powershell", "-NoProfile", "-Command", command],
                capture_output=True, text=True, timeout=30,
            ).stdout.strip()
        except Exception:
            return "bilinmiyor"

    memory = powershell("(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory")
    return {
        "İşlemci": powershell("(Get-CimInstance Win32_Processor).Name") or platform.processor(),
        "Bellek": f"{int(memory) / 2**30:.0f} GB" if memory.isdigit() else "bilinmiyor",
        "İşletim sistemi": platform.platform(),
        "Python": platform.python_version(),
        "OSMnx": ox.__version__,
        "NetworkX": nx.__version__,
        "Tarih": time.strftime("%Y-%m-%d"),
    }


def write_csv(name: str, rows: List[Dict[str, Any]]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / name, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


# --- 1. Path search on growing road networks -----------------------------------

def ball(graph: Any, center: Any, size: int) -> Any:
    """The `size` nodes closest to center by hops (breadth-first), as a road network."""

    seen, frontier = {center}, [center]
    while frontier and len(seen) < size:
        next_frontier = []
        for node in frontier:
            for neighbor in (*graph.succ[node], *graph.pred[node]):
                if neighbor not in seen and len(seen) < size:
                    seen.add(neighbor)
                    next_frontier.append(neighbor)
        frontier = next_frontier
    return graph.subgraph(seen).copy()


def damage_randomly(graph: Any, rng: random.Random) -> None:
    roads = sorted({tuple(sorted((u, v))) for u, v in graph.edges()})
    chosen = rng.sample(roads, int(len(roads) * DAMAGE_SHARE * 2))
    half = len(chosen) // 2
    for index, (u, v) in enumerate(chosen):
        level = HEAVY if index < half else LIGHT
        for a, b in ((u, v), (v, u)):
            for data in (graph.get_edge_data(a, b) or {}).values():
                data["damage"] = level


def middle(big: Any) -> Any:
    xs = sorted(data["x"] for _, data in big.nodes(data=True))
    ys = sorted(data["y"] for _, data in big.nodes(data=True))
    mid_x, mid_y = xs[len(xs) // 2], ys[len(ys) // 2]
    return min(big, key=lambda n: (big.nodes[n]["x"] - mid_x) ** 2 + (big.nodes[n]["y"] - mid_y) ** 2)


def scan_experiment(big: Any, rng: random.Random) -> List[Dict[str, Any]]:
    """Dijkstra's worst case: no target, every reachable node is settled.

    A query to one target stops early, so its cost depends on how far apart the pair
    is. The full scan depends only on the network, which shows the O((V+E) log V)
    growth cleanly.
    """

    center, rows = middle(big), []
    for size in PATH_SIZES:
        graph = ball(big, center, size)
        nodes = list(graph)
        dijkstra_all(graph, nodes[0], nodes)  # warm-up
        samples = []
        for start in rng.sample(nodes, SCAN_STARTS):
            _, time_ms, memory_kb = measure(lambda: dijkstra_all(graph, start, nodes), PATH_REPEATS)
            samples.append((time_ms, memory_kb))
        time_ms = statistics.median(v[0] for v in samples)
        rows.append({
            "dugum": len(graph),
            "kenar": graph.number_of_edges(),
            "sure_ms_ortanca": round(time_ms, 2),
            "bellek_kb_ortanca": round(statistics.median(v[1] for v in samples), 1),
            "dugum_basina_us": round(1000 * time_ms / len(graph), 2),
        })
        log(f"tam tarama: {len(graph)} düğüm, {time_ms:.1f} ms, düğüm başına {rows[-1]['dugum_basina_us']} µs")
    return rows


def path_experiment(big: Any, rng: random.Random) -> List[Dict[str, Any]]:
    center = middle(big)
    rows = []
    for size in PATH_SIZES:
        pairs = None
        for scenario in ("hasarsız", "hasarlı"):
            graph = ball(big, center, size)
            if scenario == "hasarlı":
                damage_randomly(graph, rng)
            if pairs is None:
                pairs = [tuple(rng.sample(list(graph), 2)) for _ in range(PATH_PAIRS)]
            for search in ALGORITHMS.values():
                search(graph, *pairs[0])  # warm-up, not measured
            samples = {name: [] for name in ALGORITHMS}
            mismatches = reached = 0
            for start, end in pairs:
                found = {}
                for name, search in ALGORITHMS.items():
                    result, time_ms, memory_kb = measure(lambda: search(graph, start, end), PATH_REPEATS)
                    samples[name].append((time_ms, memory_kb, result.visited))
                    found[name] = result
                dijkstra, astar = found["Dijkstra"], found["A*"]
                reached += dijkstra.success
                if dijkstra.success != astar.success or (
                    dijkstra.success and abs(dijkstra.duration - astar.duration) > 1e-6
                ):
                    mismatches += 1
            for name, values in samples.items():
                rows.append({
                    "dugum": len(graph),
                    "kenar": graph.number_of_edges(),
                    "senaryo": scenario,
                    "algoritma": name,
                    "sure_ms_ortanca": round(statistics.median(v[0] for v in values), 3),
                    "bellek_kb_ortanca": round(statistics.median(v[1] for v in values), 1),
                    "ziyaret_ortanca": statistics.median(v[2] for v in values),
                    "cift": PATH_PAIRS,
                    "ulasilan": reached,
                    "uyusmazlik": mismatches,
                })
            log(f"yol arama: {len(graph)} düğüm, {scenario}: "
                + ", ".join(f"{r['algoritma']} {r['sure_ms_ortanca']} ms" for r in rows[-2:])
                + f", uyuşmazlık {mismatches}")
    return rows


# --- 2. Visiting order: Greedy vs Held-Karp --------------------------------------

def real_matrix(graph: Any, nodes: List[Any]) -> List[List[float]]:
    rows = []
    for source in nodes:
        times = dijkstra_all(graph, source, nodes)
        rows.append([float(times[target]) for target in nodes])
    return rows


def tour_experiment(moda: Any, rng: random.Random) -> List[Dict[str, Any]]:
    rows = []
    nodes = list(moda)
    for sites in TOUR_SIZES:
        gaps, results = [], {"Greedy": [], "Held–Karp": []}
        made = 0
        while made < TOUR_INSTANCES:
            matrix = real_matrix(moda, rng.sample(nodes, sites + 1))
            if any(value == INF for row in matrix for value in row):
                continue  # keep only instances where every site is reachable
            made += 1
            for name, solve in (("Greedy", greedy_order), ("Held–Karp", held_karp_order)):
                (order, cost), time_ms, memory_kb = measure(lambda: solve(matrix), repeats=3)
                assert math.isclose(tour_cost(matrix, order), cost)
                results[name].append((cost, time_ms, memory_kb))
            gaps.append(results["Greedy"][-1][0] / results["Held–Karp"][-1][0] - 1)
        for name, values in results.items():
            rows.append({
                "nokta": sites,
                "yontem": name,
                "sure_ms_ortanca": round(statistics.median(v[1] for v in values), 4),
                "bellek_kb_ortanca": round(statistics.median(v[2] for v in values), 2),
                "ortalama_sapma_yuzde": round(100 * statistics.mean(gaps), 2) if name == "Greedy" else 0.0,
                "en_kotu_sapma_yuzde": round(100 * max(gaps), 2) if name == "Greedy" else 0.0,
                "optimal_bulunan": sum(g < 1e-9 for g in gaps) if name == "Greedy" else len(gaps),
                "ornek": TOUR_INSTANCES,
            })
        log(f"sıralama: {sites} nokta, Greedy ortalama sapma %{100 * statistics.mean(gaps):.1f}, "
            f"Held–Karp {rows[-1]['sure_ms_ortanca']} ms")
    return rows


def random_matrix(rng: random.Random, sites: int) -> List[List[float]]:
    points = [(rng.uniform(0, 5000), rng.uniform(0, 5000)) for _ in range(sites + 1)]
    return [[math.dist(a, b) / 8.33 for b in points] for a in points]  # seconds at 30 km/h


def growth_experiment(rng: random.Random) -> List[Dict[str, Any]]:
    rows = []
    for sites in HELD_KARP_GROWTH:
        matrix = random_matrix(rng, sites)
        (_, cost), time_ms, memory_kb = measure(lambda: held_karp_order(matrix), repeats=1)
        rows.append({"yontem": "Held–Karp", "nokta": sites, "sure_ms": round(time_ms, 1),
                     "bellek_kb": round(memory_kb, 1)})
        log(f"Held–Karp büyüme: {sites} nokta, {time_ms / 1000:.1f} s, {memory_kb / 1024:.1f} MB")
    for sites in GREEDY_SIZES:
        matrix = random_matrix(rng, sites)
        (_, cost), time_ms, memory_kb = measure(lambda: greedy_order(matrix), repeats=1)
        rows.append({"yontem": "Greedy", "nokta": sites, "sure_ms": round(time_ms, 1),
                     "bellek_kb": round(memory_kb, 1)})
        log(f"Greedy büyüme: {sites} nokta, {time_ms:.0f} ms")
        del matrix
    return rows


# --- Report ---------------------------------------------------------------------

def number(value: float, decimals: int = 0) -> str:
    return f"{value:,.{decimals}f}".translate(str.maketrans(",.", ".,"))


def tick(value: float) -> str:
    """Axis label with only the decimals a power of ten needs: 0,001 / 0,1 / 10."""
    return number(value, max(0, -math.floor(math.log10(value) + 1e-9)))


def charts(scan_rows, path_rows, tour_rows) -> None:
    clean = [r for r in path_rows if r["senaryo"] == "hasarsız"]
    sizes = sorted({r["dugum"] for r in clean})
    labels = [number(s) for s in sizes]

    def series(rows, key, by="algoritma", x="dugum", xs=sizes):
        names = list(dict.fromkeys(r[by] for r in rows))
        return {n: [next((r[key] for r in rows if r[by] == n and r[x] == v), None) for v in xs] for n in names}

    line_chart(OUT / "tam_tarama.png", "Dijkstra'nın bütün ağı taraması",
               f"Hedefsiz arama, {SCAN_STARTS} başlangıcın ortancası (iki eksen de logaritmik)",
               [number(r["dugum"]) for r in scan_rows], {"Dijkstra": [r["sure_ms_ortanca"] for r in scan_rows]},
               "Süre (ms)", log=True, x_values=[r["dugum"] for r in scan_rows],
               y_format=tick)

    line_chart(OUT / "yol_sure.png", "Yol arama süresi ağ büyüdükçe",
               f"Hasarsız ağ, {PATH_PAIRS} rastgele başlangıç–hedef çiftinin ortancası (iki eksen de logaritmik)",
               labels, series(clean, "sure_ms_ortanca"), "Süre (ms)", log=True, x_values=sizes,
               y_format=tick)
    line_chart(OUT / "yol_ziyaret.png", "Ziyaret edilen düğüm sayısı",
               f"Hasarsız ağ, {PATH_PAIRS} çiftin ortancası (iki eksen de logaritmik)",
               labels, series(clean, "ziyaret_ortanca"), "Düğüm", log=True, x_values=sizes,
               y_format=number)
    line_chart(OUT / "yol_bellek.png", "Arama sırasındaki en yüksek bellek",
               f"Hasarsız ağ, {PATH_PAIRS} çiftin ortancası (iki eksen de logaritmik)",
               labels, series(clean, "bellek_kb_ortanca"), "Bellek (KB)", log=True, x_values=sizes,
               y_format=number)

    sites = sorted({r["nokta"] for r in tour_rows})
    line_chart(OUT / "sira_sure.png", "Ziyaret sırası hesaplama süresi",
               f"Moda yol ağından gerçek süre tabloları, {TOUR_INSTANCES} örneğin ortancası (logaritmik ölçek)",
               [str(s) for s in sites], series(tour_rows, "sure_ms_ortanca", by="yontem", x="nokta", xs=sites),
               "Süre (ms)", log=True, y_format=tick)
    greedy = [r for r in tour_rows if r["yontem"] == "Greedy"]
    line_chart(OUT / "sira_kalite.png", "Greedy sırasının en iyi sıradan sapması",
               f"Held–Karp'ın bulduğu en iyi sıraya göre ortalama fazla süre, {TOUR_INSTANCES} örnek",
               [str(s) for s in sites], {"Greedy": [r["ortalama_sapma_yuzde"] for r in greedy]},
               "Sapma (%)", y_format=lambda v: f"%{number(v)}")


def summary(env, scan_rows, path_rows, tour_rows, growth_rows, seconds, big_size) -> None:
    lines = ["# Deney sonuçları", "",
             f"`python -m benchmarks.scalability` ile üretildi; tohum (seed) {SEED}, toplam {seconds / 60:.0f} dakika.", "",
             "## Deney ortamı", "", "| | |", "|---|---|"]
    lines += [f"| {key} | {value} |" for key, value in env.items()]

    lines += ["", "## 1. Dijkstra'nın en kötü durumu: bütün ağı tarama", "",
              f"Kadıköy ve Üsküdar'ın birleşik yol ağından ({number(big_size)} düğüm) merkeze en yakın N düğüm "
              f"genişlik öncelikli aramayla alındı. Dijkstra hedefsiz çalıştırıldı, yani ulaşılabilen her düğümü kesinleştirdi. "
              f"{SCAN_STARTS} farklı başlangıç × {PATH_REPEATS} tekrar; süre ortancadır. Ölçümden önce bir ısınma çalıştırması yapıldı.", "",
              "| Düğüm (V) | Kenar (E) | Süre (ms) | Düğüm başına (µs) | Bellek (KB) |", "|---:|---:|---:|---:|---:|"]
    for r in scan_rows:
        lines.append(f"| {number(r['dugum'])} | {number(r['kenar'])} | {number(r['sure_ms_ortanca'], 1)} | "
                     f"{number(r['dugum_basina_us'], 1)} | {number(r['bellek_kb_ortanca'])} |")

    lines += ["", "## 2. Yol arama: Dijkstra ve A* (tek hedef)", "",
              f"Aynı alt ağlarda her boyut için {PATH_PAIRS} rastgele başlangıç–hedef çifti seçildi; "
              f"iki senaryoda da aynı çiftler çözüldü. Hasarlı senaryoda yolların %{DAMAGE_SHARE * 100:.0f}'i ağır, "
              f"%{DAMAGE_SHARE * 100:.0f}'i az hasarlı yapıldı. Her çift {PATH_REPEATS} kez çözüldü; süre önce çift içinde, "
              f"sonra çiftler arasında ortancadır. Bellek `tracemalloc` ile ölçülen en yüksek ayrılmadır (çiftlerin ortancası). "
              f"Ölçümden önce bir ısınma çalıştırması yapıldı.", "",
              "| Düğüm | Kenar | Senaryo | Algoritma | Süre (ms) | Bellek (KB) | Ziyaret edilen düğüm | Ulaşılan çift | Dijkstra–A* uyuşmazlığı |",
              "|---:|---:|---|---|---:|---:|---:|---:|---:|"]
    for r in path_rows:
        lines.append(f"| {number(r['dugum'])} | {number(r['kenar'])} | {r['senaryo']} | {r['algoritma']} | "
                     f"{number(r['sure_ms_ortanca'], 2)} | {number(r['bellek_kb_ortanca'])} | {number(r['ziyaret_ortanca'])} | "
                     f"{r['ulasilan']}/{r['cift']} | {r['uyusmazlik']} |")

    lines += ["", "## 3. Ziyaret sırası: Greedy Nearest Neighbor ve Held–Karp", "",
              f"Moda yol ağında rastgele seçilen noktalar arasındaki gerçek yol süreleri Dijkstra ile hesaplandı. "
              f"Her nokta sayısı için {TOUR_INSTANCES} örnek çözüldü (her noktaya ulaşılabilen örnekler).", "",
              "| Nokta | Yöntem | Süre (ms) | Bellek (KB) | Ortalama sapma | En kötü sapma | En iyi sırayı bulduğu örnek |",
              "|---:|---|---:|---:|---:|---:|---:|"]
    for r in tour_rows:
        lines.append(f"| {r['nokta']} | {r['yontem']} | {number(r['sure_ms_ortanca'], 3)} | {number(r['bellek_kb_ortanca'], 1)} | "
                     f"%{number(r['ortalama_sapma_yuzde'], 1)} | %{number(r['en_kotu_sapma_yuzde'], 1)} | {r['optimal_bulunan']}/{r['ornek']} |")

    lines += ["", "## 4. Büyük girdilerde büyüme", "",
              "Rastgele noktalar (5 km × 5 km), tek çalıştırma.", "",
              "| Yöntem | Nokta | Süre (ms) | Bellek (KB) |", "|---|---:|---:|---:|"]
    for r in growth_rows:
        lines.append(f"| {r['yontem']} | {number(r['nokta'])} | {number(r['sure_ms'], 1)} | {number(r['bellek_kb'], 1)} |")

    lines += ["", "## Grafikler", ""]
    for name, caption in (("tam_tarama", "Dijkstra tam tarama"), ("yol_sure", "Yol arama süresi"), ("yol_ziyaret", "Ziyaret edilen düğüm"),
                          ("yol_bellek", "Yol arama belleği"), ("sira_sure", "Sıralama süresi"),
                          ("sira_kalite", "Greedy sapması")):
        lines.append(f"![{caption}]({name}.png)")
    (OUT / "sonuclar.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    sys.setrecursionlimit(10_000)
    began = time.time()
    rng = random.Random(SEED)
    env = environment()
    log("ortam: " + ", ".join(f"{k}={v}" for k, v in env.items()))

    big = ox.load_graphml(GRAPH_FILE)
    log(f"Kadıköy + Üsküdar ağı: {len(big)} düğüm, {big.number_of_edges()} kenar")
    big_size = len(big)
    scan_rows = scan_experiment(big, rng)
    write_csv("tam_tarama.csv", scan_rows)
    path_rows = path_experiment(big, rng)
    write_csv("yol_arama.csv", path_rows)
    del big

    moda = load_graph("Moda, Kadikoy")
    tour_rows = tour_experiment(moda, rng)
    write_csv("ziyaret_sirasi.csv", tour_rows)

    growth_rows = growth_experiment(rng)
    write_csv("buyume.csv", growth_rows)

    charts(scan_rows, path_rows, tour_rows)
    summary(env, scan_rows, path_rows, tour_rows, growth_rows, time.time() - began, big_size)
    log(f"bitti: {OUT}")


if __name__ == "__main__":
    main()
