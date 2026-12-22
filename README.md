# Afet Sonrası Rota Optimizasyon Sistemi

**Disaster Response Route Optimization System**

A desktop application demo that simulates earthquake damage using real historical earthquake data from Kaggle and calculates optimal evacuation routes using classic algorithms.

## Project Overview

### What This Project Is
This is a **basic demonstration project** created for the **BMT317 Algorithms** course to showcase the implementation and comparison of fundamental algorithms including:
- **Sorting Algorithms**: Bubble Sort, Merge Sort, Quick Sort
- **Search Algorithms**: Linear Search, Binary Search  
- **Pathfinding Algorithms**: Dijkstra's Algorithm, A* Search

### The Bigger Vision
While this project serves as an educational demo, the **original concept** is far more ambitious:

> **The goal is to create a real-time disaster response system that would:**
> - **Receive live data from drones** surveying damaged areas
> - **Detect and mark damaged buildings** automatically
> - **Identify blocked or damaged roads/lanes** in real-time
> - **Display damage information on an interactive map**
> - **Dynamically update and recalculate optimal routes** for emergency response teams
> - **Guide first responders** through the safest and fastest paths to victims

This demo represents the **algorithmic foundation** that such a system would require, proving the concept with historical earthquake data and static simulations.

---

## Real Earthquake Data from Kaggle

This project uses **actual earthquake data** sourced from Kaggle:

| Dataset Info | Details |
|--------------|---------|
| **Source** | [USGS Earthquake Database on Kaggle](https://www.kaggle.com/datasets/usgs/earthquake-database) |
| **File** | `data/earthquakes.csv` (~500MB) |
| **Records** | Historical global earthquake events |
| **Key Fields** | Time, Location, Latitude, Longitude, Magnitude, Depth |

### Data Usage in the Application
- **Earthquake Simulation**: Real epicenter coordinates and magnitudes are used to simulate damage zones
- **Algorithm Benchmarking**: Large dataset enables meaningful performance comparisons between sorting algorithms
- **Location and Magnitude Filtering**: Filter earthquakes by country and magnitude for focused analysis

---

## Tech Stack

| Component | Technology | Purpose |
|-----------|------------|---------|
| **GUI** | PyQt6 | Modern dark-themed desktop interface |
| **Map Engine** | OSMnx + Qt Graphics View | Real street network data from OpenStreetMap |
| **Graph Processing** | NetworkX | Graph representation and pathfinding |
| **Geospatial** | GeoPandas | Spatial data handling |
| **Data Processing** | Pandas | Earthquake CSV data processing |
| **Visualization** | Qt (QPainter) | Charts and performance analysis, works offline |

## Running

Requires Python 3.12. On Windows:

```
py -3.12 -m venv venv
venv\Scripts\python -m pip install -r requirements.txt
venv\Scripts\python main.py
```

Run the tests with `venv\Scripts\python -m unittest`, and check the installed packages with `venv\Scripts\python venv_control.py`.

## Damage Levels

| Level | Map colour | Cars | Pedestrians |
|-------|------------|------|-------------|
| **Heavy** | Red | Closed | Closed |
| **Light** | Yellow | Closed | Open |

Routes are chosen by travel time (car 30 km/h, walking 5 km/h, set in `config.py`). Emergency vehicles may enter a one-way road from the wrong end at 10 km/h, so they do it only when it saves time. The car can be left anywhere, and the rest of the trip is then walked; crossing a lightly damaged road requires it. The search compares this with driving around the damage and picks the faster option.

## Algorithms Implemented

### Sorting Algorithms
| Algorithm | Time Complexity | Description |
|-----------|-----------------|-------------|
| **Bubble Sort** | O(n²) | Simple comparison-based sort for educational purposes |
| **Merge Sort** | O(n log n) | Stable divide-and-conquer algorithm |
| **Quick Sort** | O(n log n) avg | Fast in-place sorting with pivot partitioning |

### Search Algorithms
| Algorithm | Time Complexity | Description |
|-----------|-----------------|-------------|
| **Linear Search** | O(n) | Sequential search through unsorted data |
| **Binary Search** | O(log n) | Efficient search on sorted data |

### Pathfinding Algorithms
| Algorithm | Time Complexity | Description |
|-----------|-----------------|-------------|
| **Dijkstra** | O((V+E) log V) | Guaranteed shortest path using priority queue |
| **A*** | O((V+E) log V) | Heuristic-guided search, faster for spatial graphs |

## Project Team

| Name | Student ID | Role |
|------|------------|------|
| **Zeren Kavaz** | 23181616065 | Developer |
| **Furkan Tavlaşoğlu** | 23181616019 | Developer |

**Course**: BMT317 - Algorithms  
**Project Type**: End of Term Project (Dönem Sonu Projesi)

## References

- [Kaggle - USGS Earthquake Database](https://www.kaggle.com/datasets/usgs/earthquake-database)
- [OpenStreetMap](https://www.openstreetmap.org/)
- [OSMnx Documentation](https://osmnx.readthedocs.io/)
