# DisasterNav-V2

**Next-Generation Disaster Response Navigation System**

A high-performance desktop application that simulates earthquake damage based on real historical data and calculates optimal evacuation routes using advanced graph algorithms.

---

## 🎯 Project Overview

DisasterNav-V2 is designed to:
- **Simulate earthquake damage** using real OpenStreetMap data and historical earthquake records
- **Calculate optimal evacuation routes** using multiple high-performance algorithms
- **Visualize impact zones** on building footprints and street networks
- **Support disaster response planning** with an intuitive, modern interface

---

## 🛠️ Tech Stack

| Component | Technology | Purpose |
|-----------|-----------|---------|
| **GUI** | PyQt6 | Modern dark-themed desktop interface |
| **Map Engine** | OSMnx | Download street networks & building footprints |
| **Graph Processing** | Rustworkx | High-performance pathfinding algorithms |
| **Geospatial** | GeoPandas | Handle spatial data and geometries |
| **Data** | Pandas | Process earthquake CSV data |
| **Optimization** | Numba | JIT compilation for math-heavy heuristics |
| **Visualization** | PyQtGraph | Fast rendering for large datasets |

---

## 📁 Project Structure (MVC Pattern)

```
DisasterNav-V2/
├── app/
│   ├── core/          # Mathematical logic, graph algorithms
│   ├── data/          # OSM & CSV loaders, cache management
│   └── ui/            # PyQt6 widgets, main window, map canvas
├── assets/
│   ├── icons/         # UI icons
│   └── styles/        # Additional stylesheets
├── data/              # Data files (cache, downloads)
├── config.py          # Global configuration settings
├── main.py            # Application entry point
└── requirements.txt   # Python dependencies
```

---

## 🚀 Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Run the Application

```bash
python main.py
```

---

## ⚙️ Configuration

The `config.py` file contains all global settings:

- **Default Location**: Kadıköy, Istanbul (coordinates: 40.9917, 29.0250)
- **OSM Settings**: Network type, simplification options
- **Algorithm Settings**: Default algorithm (Dijkstra), A* heuristic weight
- **Damage Simulation**: Epicenter radius, damage zones, building vulnerability
- **UI Theme**: Dark theme with customizable colors
- **Performance**: Max nodes/edges, multiprocessing options

---

## 🧩 Core Features (Planned)

### 1. Map Data Loading
- Download street networks using OSMnx for any location
- Fetch building footprints from OpenStreetMap
- Cache downloaded data for offline usage

### 2. Damage Simulation
- Load historical earthquake data from CSV
- Calculate damage zones based on epicenter location
- Apply building vulnerability factors
- Mark damaged roads and blocked routes

### 3. Pathfinding Algorithms
- **Dijkstra's Algorithm**: Guaranteed shortest path
- **A\* Algorithm**: Heuristic-optimized pathfinding
- **Bellman-Ford**: Handle negative weights (e.g., one-way streets)
- Numba-optimized distance calculations

### 4. Visualization
- Interactive map canvas with zoom/pan
- Color-coded damage zones (critical/severe/moderate)
- Highlighted evacuation routes
- Building damage overlays

---

## 📊 Default Location: Kadıköy, Istanbul

- **Latitude**: 40.9917
- **Longitude**: 29.0250
- **Bounds**: 
  - North: 41.0500
  - South: 40.9500
  - East: 29.1000
  - West: 28.9500

To change the default location, edit `DEFAULT_LOCATION` in `config.py`.

---

## 🔧 Development Roadmap

- [x] Project foundation and directory structure
- [x] Configuration management
- [x] Dark-themed UI stylesheet
- [ ] OSMnx data loader implementation
- [ ] Rustworkx graph conversion
- [ ] Pathfinding algorithms (Dijkstra, A*, Bellman-Ford)
- [ ] Damage simulation engine
- [ ] PyQt6 main window and UI components
- [ ] Map visualization with PyQtGraph
- [ ] CSV earthquake data parser
- [ ] Cache management system
- [ ] Performance optimization with Numba

---

## 📦 Python Requirements

- Python 3.12+
- See `requirements.txt` for all dependencies

---

## 📝 License

This project is developed for disaster response research and planning purposes.

---

## 🆘 Support

For questions or issues, please refer to the documentation or contact the development team.

---

**Built with ❤️ for Disaster Response**