# Afet Sonrası Rota Optimizasyon Sistemi

**Disaster Response Route Optimization System**

A desktop application that simulates earthquake damage on the real street network of Moda, Kadıköy (Istanbul) and plans the fastest routes for rescue teams: to one target, or through several rubble sites in the best order.

## Project Overview

### What This Project Is
A term project for the **BMT317 Algorithms** course. It implements and compares:
- **Shortest path:** Dijkstra's algorithm (greedy) and A* search (informed, heuristic)
- **Visiting order of several sites:** Greedy Nearest Neighbor and Held–Karp (dynamic programming)

Every algorithm is written by hand; library routing functions are not used. Run time and peak memory are measured in the application, and a separate experiment measures how they grow from 100 to 50 000 road nodes.

### The Bigger Vision
While this project serves as an educational demo, the **original concept** is far more ambitious:

> **The goal is to create a real-time disaster response system that would:**
> - **Receive live data from drones** surveying damaged areas
> - **Detect and mark damaged buildings** automatically
> - **Identify blocked or damaged roads/lanes** in real-time
> - **Display damage information on an interactive map**
> - **Dynamically update and recalculate optimal routes** for emergency response teams
> - **Guide first responders** through the safest and fastest paths to victims

This demo represents the **algorithmic foundation** that such a system would require, with damage placed by hand or at random.

---

## Tech Stack

| Component | Technology | Purpose |
|-----------|------------|---------|
| **GUI** | PyQt6 | Dark-themed desktop interface |
| **Map Engine** | OSMnx + Qt Graphics View | Real street network and buildings from OpenStreetMap |
| **Graph** | NetworkX (via OSMnx) | Road network as a directed multigraph; reference solver in tests |
| **Geospatial** | Shapely, GeoPandas | Snapping clicks to roads, damage areas (STRtree spatial index), buildings |
| **Visualization** | Qt (QPainter) | Comparison charts, works offline |
| **Measurement** | `time.perf_counter`, `tracemalloc` | Run time and peak memory |

## Running

Requires Python 3.12. On Windows:

```
py -3.12 -m venv venv
venv\Scripts\python -m pip install -r requirements.txt
venv\Scripts\python main.py
```

Run the tests with `venv\Scripts\python -m unittest`, and check the installed packages with `venv\Scripts\python venv_control.py`.

The scalability experiment downloads a larger network once, then writes tables and charts to `docs/deney/`:

```
venv\Scripts\python -m benchmarks.download_map
venv\Scripts\python -m benchmarks.scalability
```

## Damage Levels

| Level | Map colour | Cars | Pedestrians |
|-------|------------|------|-------------|
| **Heavy** | Red | Closed | Closed |
| **Light** | Yellow | Closed | Open |

Routes are chosen by travel time (car 30 km/h, walking 5 km/h, set in `config.py`). Emergency vehicles may enter a one-way road from the wrong end at 10 km/h, so they do it only when it saves time. The car can be left anywhere, and the rest of the trip is then walked; crossing a lightly damaged road requires it. The search compares this with driving around the damage and picks the faster option.

## Algorithms Implemented

### Shortest path (`core/algorithms.py`)
| Algorithm | Paradigm | Time | Memory | Description |
|-----------|----------|------|--------|-------------|
| **Dijkstra** | Greedy | O((V+E) log V) | O(V) | Settles places in order of travel time with a binary heap; always finds the fastest route |
| **A*** | Informed search | O((V+E) log V) worst case | O(V) | Adds an estimate of the remaining time (straight-line distance at the current speed). The estimate never overshoots, so the route is as fast as Dijkstra's while fewer nodes are opened |

### Visiting order of rubble sites (`core/tour.py`)
Travel times between the base and the sites come from two Dijkstra searches per site, one setting out by car and one on foot. The order is then an open, asymmetric travelling-salesman problem on n sites. The team has one car: once a leg leaves it on the road, every later leg is walked, so both methods track whether the team still has its car.

| Algorithm | Paradigm | Time | Memory | Description |
|-----------|----------|------|--------|-------------|
| **Greedy Nearest Neighbor** | Greedy | O(n²) | O(n) | Always goes to the closest unvisited site; fast, not always optimal |
| **Held–Karp** | Dynamic programming | O(2ⁿ·n²) | O(2ⁿ·n) | Best time for every subset of sites and last site; always optimal, limited to 10 sites in the app |

## Author

| Name | Student ID |
|------|------------|
| **Ahmet Furkan Tavlaşoğlu** | 23181616019 |

Gazi University, Faculty of Technology, Department of Computer Engineering

**Course**: BMT317 - Algorithms  
**Project Type**: End of Term Project (Dönem Sonu Projesi)

## References

- [OpenStreetMap](https://www.openstreetmap.org/)
- [OSMnx Documentation](https://osmnx.readthedocs.io/)
- Held, M., Karp, R. M. (1962). A dynamic programming approach to sequencing problems. *Journal of the SIAM*, 10(1), 196–210.
- Hart, P. E., Nilsson, N. J., Raphael, B. (1968). A formal basis for the heuristic determination of minimum cost paths. *IEEE Transactions on Systems Science and Cybernetics*, 4(2), 100–107.
- Dijkstra, E. W. (1959). A note on two problems in connexion with graphs. *Numerische Mathematik*, 1, 269–271.
