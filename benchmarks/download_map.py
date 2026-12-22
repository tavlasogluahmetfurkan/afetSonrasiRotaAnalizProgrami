"""Download the large road network used by the scalability experiment (run once).

    venv\\Scripts\\python -m benchmarks.download_map

Kadıköy alone has about 42 000 nodes; Üsküdar is joined to it so the experiment can
reach 50 000. Shared border nodes carry the same OpenStreetMap ids, so the two join.
"""

import time
from pathlib import Path

import networkx as nx
import osmnx as ox

PLACES = ["Kadıköy, İstanbul, Türkiye", "Üsküdar, İstanbul, Türkiye"]
FOLDER = Path(__file__).resolve().parent / "cache"
GRAPH_FILE = FOLDER / "kadikoy_uskudar.graphml"


def main() -> None:
    FOLDER.mkdir(exist_ok=True)
    ox.settings.cache_folder = str(FOLDER / "http")
    began = time.time()
    graphs = []
    for place in PLACES:
        graph = ox.graph_from_place(place, network_type="all", simplify=False)
        print(f"{place}: {len(graph)} nodes, {graph.number_of_edges()} edges")
        graphs.append(graph)
    joined = nx.compose_all(graphs)
    ox.save_graphml(joined, GRAPH_FILE)
    print(f"joined: {len(joined)} nodes, {joined.number_of_edges()} edges, {time.time() - began:.0f} s")


if __name__ == "__main__":
    main()
