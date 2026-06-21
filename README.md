# Coal Mining Simulation & Optimization Platform

A sophisticated 3D/2D discrete event simulation system for coal mining operations, featuring autonomous truck fleet management, wireless mesh networking, battery management, and AI-driven optimization algorithms.

---

## 📋 Project Overview

This project simulates a coal mining operation with the following key components:

- **Fleet Management**: Multiple autonomous trucks navigating a complex mining network
- **Wireless Communication**: Dynamic mesh network between trucks and communication towers
- **Power Management**: Battery voltage/capacity tracking and optimization
- **Optimization**: K-median algorithms for optimal tower placement and resource allocation
- **Real-time Visualization**: Interactive 2D/3D rendering with pygame
- **Data Analysis**: ML models for battery prediction and network performance analysis

**Target Environment**: Underground coal mines with multiple load zones, dump zones, refueling stations, and communication infrastructure.

---

## 🗂️ Project Structure

### Core Simulation Files

| File | Purpose |
|------|---------|
| `main.py` | Primary 2D simulation with trucks and towers, uses `settings.json` configuration |
| `3D_Kmeans.py` | 3D mining simulation with K-median tower placement and A* pathfinding |
| `3D_map.py` | 3D visualization and simulation with numpy arrays for node coordinates |
| `elliptical_simulation.py` | Simulation with auto-generated elliptical tower placement |
| `data_generation.py` | Generates simulation data with visualization and CSV exports |

### Editing & Configuration Tools

| File | Purpose |
|------|---------|
| `Map_Editor.py` | Interactive editor for mine network design - create/edit nodes, edges, and zones |
| `Waypoint_Editor.py` | Create smooth curved paths for truck navigation using Catmull-Rom splines |
| `Coal_Mine_Editor.py` | Alternative map editing interface |
| `map_data.py` | Centralized 3D map data storage with node coordinates and zone definitions |
| `map_viewer.py` | Visualization utility for inspecting map layouts |

### Optimization & Analysis

| File | Purpose |
|------|---------|
| `Algorithm/Algorithm.py` | Graph-based pathfinding using Dijkstra's algorithm for truck routing |
| `GPR.py` | Gaussian Process Regression model for battery state prediction |
| `3D_Kmeans_data_generation.py` | Generates synthetic data for K-means clustering |
| `random_path.py` | Random waypoint/path generation utilities |

### Data & Logging

| File | Purpose |
|------|---------|
| `tower_logs/` | CSV logs for each tower (signal strength, connections, etc.) |
| `tower_*.csv` | Individual tower data files for ML training |
| `simulation_data.csv` | Overall simulation metrics and statistics |
| `Algorithm/nodes.csv` | Node definitions (source node capacities) |
| `Algorithm/edges.csv` | Edge definitions (distances between nodes) |

### Configuration Files

| File | Purpose |
|------|---------|
| `settings.json` | Main simulation parameters (trucks, towers, speeds, power, battery) |
| `mine_config.json` | Mine-specific configuration |
| `config.json` | Legacy configuration format |
| `setting_3d.json` | 3D-specific simulation settings |
| `full_map_3d.json` | Complete 3D map data in JSON format |
| `pyproject.toml` | Python project metadata and dependencies |

---

## 🔧 Installation & Setup

### Prerequisites

- Python 3.10+
- pip or conda package manager

### Dependencies

```bash
pip install numpy pygame simpy
```

Or use the included dependencies from `pyproject.toml`:

```bash
pip install -e .
```

**Optional ML Dependencies** (for GPR analysis):

```bash
pip install pandas scikit-learn matplotlib
```

---

## 🚀 Quick Start

### 1. Run Main Simulation

```bash
python main.py
```

Launches the primary 2D/3D simulation with:
- 6 trucks navigating the mine network
- 3 communication towers
- Real-time visualization and data logging
- Battery and power management

### 2. Run 3D K-median Simulation

```bash
python 3D_Kmeans.py
```

Advanced simulation featuring:
- 20 trucks and 8 towers in 3D space
- Automatic k-median tower repositioning every 30 seconds
- A* pathfinding for optimal routes
- Real-time network visualization

### 3. Edit Mine Map

```bash
python Map_Editor.py
```

Interactive tools to design your mine layout:
- **Click** to create nodes
- **Drag** nodes to move them
- **Right-click** to delete
- Define load zones, dump zones, and fuel stations
- Export to `map_data.py`

### 4. Create Truck Paths

```bash
python Waypoint_Editor.py
```

Design smooth curved truck routes:
- Create waypoints between nodes
- Automatic Catmull-Rom spline interpolation
- Smooth path visualization
- 3D coordinate support

### 5. View Map Layout

```bash
python map_viewer.py
```

Inspect and visualize your configured mine map.

---

## ⚙️ Configuration

### Main Settings (`settings.json`)

```json
{
  "NUM_TRUCKS": 6,           // Number of autonomous trucks
  "NUM_TOWERS": 3,           // Number of communication towers
  "SPEED_TRUCK": 12.0,       // Truck velocity (m/s)
  "SPEED_TOWER": 5.0,        // Tower movement speed (m/s)
  "SIM_STEP": 1,             // Simulation timestep (seconds)
  "MOVE_POWER": 4,           // Power consumed when moving (units)
  "IDLE_POWER": 3,           // Power consumed when idle (units)
  "BATTERY_VOLTAGE_MAX": 26.5, // Max battery voltage
  "BATTERY_AH": 150,         // Battery ampere-hours
  "P0": 5,                   // Reference transmission power
  "PMAX": 250,               // Max transmission power
  "D0": 80,                  // Reference communication distance
  "PATH_LOSS": 2.5,          // Path loss exponent
  "WINDOW_WIDTH": 1200,      // Display width in pixels
  "GRAPH_HISTORY": 300       // Data points for live graphs
}
```

### 3D Settings (`setting_3d.json`)

Similar structure for 3D simulations with additional depth parameters for mining operations.

---

## 🎮 Controls

### Simulation View
- **SPACE** — Pause/Resume simulation
- **ESC** — Quit application
- **SCROLL** — Zoom in/out
- **MIDDLE-DRAG** — Pan the view
- **R** — Reset view (auto-fit)

### Map/Waypoint Editors
- **LEFT-CLICK** — Create/select elements
- **DRAG** — Move nodes or waypoints
- **RIGHT-CLICK** — Delete elements
- **SCROLL** — Zoom
- **MIDDLE-DRAG** — Pan
- **S** — Save changes
- **L** — Load data

---

## 📊 Data Output & Analysis

### CSV Outputs

The simulation generates detailed logs:

- **tower_*.csv**: Signal strength and connectivity data for each tower
- **simulation_data.csv**: Aggregate metrics (time, truck count, power usage, battery levels)
- **waypoints.pkl**: Cached waypoint data for quick loading

### Running Analysis

```bash
python GPR.py
```

Trains a Gaussian Process Regression model on historical data to predict:
- Battery state of charge
- Power consumption patterns
- Network performance
- Optimal tower placement

---

## 🧮 Core Algorithms

### K-Median Tower Placement

Implemented in `3D_Kmeans.py`, this algorithm:

1. **Initialization**: Random selection of k tower nodes
2. **Local Search**: Iteratively swap towers to minimize truck-to-tower distance
3. **Convergence**: Stops when no swap improves total cost
4. **Real-time**: Tower coordinator (Tower 0) recalculates every 30 seconds

**Time Complexity**: O(iterations × k × n) where n = number of nodes

### A* Pathfinding

Used for truck and tower navigation:
- Heuristic-based shortest path finding
- Handles 3D coordinates (XY for pathfinding, Z for rendering)
- Weights paths by distance and estimated time-to-goal

### Graph Routing (Dijkstra)

In `Algorithm/Algorithm.py`:
- Shortest path between load/dump zones
- Truck assignment to destinations
- Load/unload time optimization

---

## 📈 Monitoring & Logging

### Real-Time Metrics

During simulation, you can observe:

- **Truck Status**: Position, battery %, load capacity
- **Tower Status**: Position, connected trucks, signal coverage
- **Network Metrics**: Mesh connectivity, packet loss, latency
- **Power Status**: Total power consumption, battery state

### Data Export

All metrics are automatically logged to CSV files for post-simulation analysis:

```python
# Example: Reading simulation data
import pandas as pd
df = pd.read_csv('simulation_data.csv')
print(df[['time', 'num_trucks', 'total_power', 'battery_pct']])
```

---

## 🔌 Network Simulation Model

### Wireless Communication

Path loss model used:

$$P_r = P_0 - 10 \times \alpha \times \log_{10}(d/d_0)$$

Where:
- $P_r$ = Received power
- $P_0$ = Reference power (P0 parameter)
- $\alpha$ = Path loss exponent (PATH_LOSS)
- $d$ = Distance
- $d_0$ = Reference distance (D0)

Communication range computed as:

$$R = d_0 \times (P_{max}/P_0)^{1/\alpha}$$

---

## 🔋 Battery Model

### Voltage-Based Capacity

- **Nominal Voltage**: 26.5V (lithium battery pack)
- **Min Safe Voltage**: 22.0V
- **Capacity**: 150 Ah
- **Energy Storage**: $E = V \times C = 26.5V \times 150Ah \approx 3975 Wh$

### Power Management

```
Total Power = (NUM_TRUCKS × MOVE_POWER) + (NUM_TRUCKS × IDLE_POWER)
Drain Rate = Total Power / BATTERY_CAPACITY
State of Charge = Current Voltage / MAX_VOLTAGE × 100%
```

---

## 🛠️ Development & Customization

### Adding New Mines

1. Use `Map_Editor.py` to design your mine layout
2. Export to `map_data.py`
3. Update `NODES`, `EDGES`, and zone definitions
4. Configure `settings.json` for your fleet size

### Adding Custom Towers

Edit `map_data.py` and add tower positions:

```python
NODES = {
    "tower_new": np.array([x_coord, y_coord, z_coord]),
    # ... other nodes
}
```

### Implementing Custom Algorithms

- **Pathfinding**: Extend or modify `Algorithm/Algorithm.py`
- **Optimization**: Add new files in the project root (following naming convention)
- **ML Models**: Use `GPR.py` as a template for sklearn integration

---

## 📝 Common Workflows

### Scenario 1: Optimize Tower Placement

1. Run `3D_Kmeans.py` with your current mine layout
2. Monitor tower repositioning every 30 seconds
3. Export final tower positions from logs
4. Update `map_data.py` with optimal positions

### Scenario 2: Analyze Battery Performance

1. Run `main.py` to generate `simulation_data.csv`
2. Run `GPR.py` to train predictive model
3. Analyze residuals and prediction accuracy
4. Adjust battery parameters in `settings.json`

### Scenario 3: Design New Mine Network

1. Launch `Map_Editor.py`
2. Create nodes for key locations
3. Connect with edges (roads)
4. Define zones (load, dump, fuel)
5. Use `Waypoint_Editor.py` for truck paths
6. Save and run simulation with `main.py`

---

## 🐛 Troubleshooting

| Issue | Solution |
|-------|----------|
| Pygame window won't open | Install pygame: `pip install pygame==2.6.1` |
| "settings.json not found" | Place `settings.json` in project root directory |
| Trucks not moving | Check `map_data.py` has valid NODES and EDGES |
| Simulation runs too fast/slow | Adjust `TIME_MULTIPLIER` in settings |
| Memory errors with large mines | Reduce `NUM_TRUCKS`, `NUM_TOWERS`, or `GRAPH_HISTORY` |
| Missing tower logs | Ensure `tower_logs/` directory exists |

---

## 📚 File Reference

### Key Data Structures

**Node Representation** (3D):
```python
NODES = {
    "node_name": np.array([x_meters, y_meters, z_meters]),
}
```

**Edge Representation**:
```python
EDGES = [
    ("node_1", "node_2", distance_meters),
]
```

**Zones** (Load, Dump, Fuel):
```python
LOAD_ZONES = [center_coords, center_coords, ...]
DUMP_ZONES = [center_coords, center_coords, ...]
FUEL_ZONES = [center_coords, center_coords, ...]
```

---

## 📄 License & Attribution

This project is designed for coal mining simulation and optimization research. Uses:
- **pygame**: For rendering and visualization
- **SimPy**: For discrete event simulation
- **NumPy**: For numerical computing
- **scikit-learn**: For ML models (optional)

---

## 👥 Contributing

To enhance this project:

1. Test new algorithms in isolation files (e.g., `test_*.py`)
2. Update `settings.json` schema documentation
3. Add new visualization modes to simulation files
4. Improve ML model accuracy in `GPR.py`
5. Document any new zone types or special handling

---

## 📞 Support

For issues or questions:

1. Check simulation logs in `tower_logs/` directory
2. Review configuration in `settings.json` and `mine_config.json`
3. Run `map_viewer.py` to verify map layout
4. Test with smaller fleets (`NUM_TRUCKS=2, NUM_TOWERS=1`)

---

## 🎯 Future Enhancements

- [ ] Real-time 3D rendering with webGL
- [ ] Multi-mine federation support
- [ ] Advanced ML for predictive maintenance
- [ ] Reinforcement learning for autonomous decision-making
- [ ] Integration with real mining hardware sensors
- [ ] Cloud-based simulation scaling
- [ ] GUI dashboard for configuration

---

**Last Updated**: June 2026  
**Project Type**: Academic/Research Coal Mining Simulation  
**Python Version**: 3.10+
