# Coal Mining Simulation & Optimization Platform: Project Context

This document provides a comprehensive overview of the architecture, completed features, pending work, and next steps for the Coal Mining Simulation & Optimization Platform (Digital Twin). It serves as a guide for understanding how the core systems interact, how files are structured, and what remains to be done.

---

## 🏗️ System Architecture

The platform is designed to simulate, visualize, and optimize underground and open-cast coal mining operations. It integrates discrete event simulation, mesh networking, battery power dynamics, graph-based routing, spatial optimization, and machine learning.

```mermaid
graph TD
    subgraph Simulation Core [SimPy Discrete Event Engine]
        A[Truck Fleet Simulation] <--> B[Tower Mesh Network]
        B --> C[Power & Battery Model]
    end
    
    subgraph Spatial Optimization
        D[Catmull-Rom Path Smoothing]
        E[A* / Dijkstra Graph Routing]
        F[K-Median Facility Location]
    end

    subgraph Analytics & Predictive ML
        G[CSV Logging Engine] --> H[Gaussian Process Regression]
    end

    A <--> E
    B <--> F
    C --> G
```

### 1. Discrete Event Simulation Core
The simulation is driven by [SimPy](https://simpy.readthedocs.io/), which runs the clock in discrete ticks (defined by `SIM_STEP`). 
- **Truck Fleet**: Trucks operate autonomously, moving between load zones and dump zones.
- **Towers**: Communication towers navigate the mine hubs. In optimized runs, a coordinator tower runs spatial search algorithms to reposition all towers.

### 2. Network Mesh Topology & Communication Model
The platform models a dynamic wireless mesh network between trucks and towers.
- **Path Loss Model**: The signal strength and communication range are based on the standard wireless path loss formula:
  $$P_r = P_0 - 10 \times \alpha \times \log_{10}(d/d_0)$$
  *Where $P_r$ is received power, $P_0$ is reference power, $\alpha$ is the path-loss exponent, $d$ is distance, and $d_0$ is reference distance.*
- **Dynamic Topology**: Trucks connect to the nearest ACTIVE tower within range. Towers peer mesh-to-mesh with other towers in their proximity.

### 3. Battery & Power Dynamics
Towers run on virtual battery packs with a nominal voltage curve:
- **Voltage Interpolation**: Battery voltage scales dynamically based on state of charge (SoC %):
  $$V_{curr} = V_{min} + \frac{SoC}{100} \times (V_{max} - V_{min})$$
- **Variable Power Draw**: Power consumption is load-dependent:
  $$\text{Total Power} = \text{Idle Power} + \text{Motion Power} + \sum \text{Mesh Link Power} + \sum \text{Truck Link Power}$$
  Higher network density (more connected trucks/towers) and physical movement accelerate battery depletion.

### 4. Graph Pathfinding & Path Smoothing
Autonomous entities navigate the mine network via a topological node-edge graph:
- **Pathfinding**: Entities use A* or Dijkstra's algorithm to compute the shortest road-node sequence.
- **Catmull-Rom Splines**: Visual path rendering and truck coordinates are smoothed using spline interpolation to prevent abrupt, non-physical turns at intersections.

### 5. Optimization Layer
- **Local-Search K-Median**: Every repositioning interval, the coordinator tower evaluates all demand nodes (nearest road-nodes to active trucks) and uses a local-search swaps heuristic to reposition $K$ towers to minimize total communication distance.
- **Makespan Scheduling**: A dynamic programming (DP) scheduler maps out optimal parallel truck schedules to deplete mine coal zones in minimum makespan.

### 6. Predictive Machine Learning
- **Gaussian Process Regression (GPR)**: Uses historical tower log CSV files to model battery state-of-charge predictions, leveraging time, network loads, mesh links, total power, and multiple battery percentage lags ($t-1, t-2, t-3$) under a Matérn kernel.

---

## 🗂️ Project Directory Layout

The workspace is organized into simulation scripts, map datasets, editor tools, verification utilities, and logging directories:

| Component | File / Directory | Description |
|:---|:---|:---|
| **Core Simulation** | [3D_Kmeans_data_generation.py](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/3D_Kmeans_data_generation.py) | Main active 3D simulator including k-median repositioning, resilience tracking, and detailed CSV logging per tower. |
| | [3D_Kmeans.py](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/3D_Kmeans.py) | 3D isometric visualizer and simulator focusing on the k-median positioning without generating CSV files. |
| | [main.py](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/main.py) | Original 2D pygame simulation script running a smaller fleet layout. |
| | [3D_simulation_c.py](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/3D_simulation_c.py) | 3D simulation script generating tower logs using standard navigation instead of optimized k-median repositioning. |
| | [3D_map.py](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/3D_map.py) | Visual 3D map renderer using matplotlib representing height profiles. |
| **Editors & Configs** | [Map_Editor.py](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/Map_Editor.py) | Interactive GUI editor to design nodes, edges, loading, dumping, and refueling zones. |
| | [Waypoint_Editor.py](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/Waypoint_Editor.py) | Tool to draw, edit, and interpolate smooth splines between topological map nodes. |
| | [Coal_Mine_Editor.py](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/Coal_Mine_Editor.py) | Alternative graphical mapping configuration editor. |
| | [map_data.py](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/map_data.py) | Topological database of the 3D map nodes, edges, zones, and visuals. |
| | [MAP_3d_data.py](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/MAP_3d_data.py) | Companion 3D map data loader for A* pathfinding and visualization. |
| | [settings_3d.json](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/settings_3d.json) | Configuration specifications for 3D simulator properties (trucks, towers, speed, battery). |
| | [settings.json](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/settings.json) | Parameters for 2D simulator runs. |
| **Optimization & ML** | [Algorithm/Algorithm.py](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/Algorithm/Algorithm.py) | DP-based multi-truck scheduling optimizer to minimize coal transport time. |
| | [GPR.py](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/GPR.py) | Gaussian Process Regressor script for forecasting remaining battery percentage. |
| **Testing & Verification** | [verify_phase4.py](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/verify_phase4.py) | Automated test verifying tower stress score calculations and logging columns. |
| | [verify_phase3.py](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/verify_phase3.py) | Test for validating truck load redistribution on tower failures. |
| | [verify_phase2.py](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/verify_phase2.py) | Basic validation checks for tower state properties. |
| **Outputs & Logs** | [tower_logs/](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/tower_logs/) | Directory storing the generated per-tower log files (`tower_<id>_log.csv`). |

---

## 📈 Phased Resilience Roadmap Status

The project is undergoing a multi-phase implementation roadmap to study cascading network failures and resilience in extreme operational conditions.

```mermaid
gantt
    title Resilience Implementation Progress
    dateFormat  YYYY-MM-DD
    section Completed Phases
    Phase 1: Baseline Preservation       :done, 2026-06-17, 2026-06-18
    Phase 2: Tower State Tracking        :done, 2026-06-18, 2026-06-18
    Phase 3: Load Redistribution         :done, 2026-06-18, 2026-06-18
    Phase 4: Composite Stress Score      :done, 2026-06-18, 2026-06-19
    section Pending Work
    Phase 5: Stress-Based Failures      :active, 2026-06-21, 2026-06-23
    Phase 6: Multi-Scenario Generator    :2026-06-23, 2026-06-25
    Phase 7: System Noise & Randomness   :2026-06-25, 2026-06-26
    Phase 8: Enhanced Logging & RUL Info :2026-06-26, 2026-06-28
    Phase 9: ML Label Engineering        :2026-06-28, 2026-07-01
```

### ✅ Completed Features

#### Phase 1: Keep Baseline
- Preserved baseline simulation code as [3D_Kmeans_data_generation_BASELINE.py](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/3D_Kmeans_data_generation_BASELINE.py) to guarantee regression prevention.

#### Phase 2: Tower State Tracking
- Extended [Tower](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/3D_Kmeans_data_generation.py#L523) class with state tracking variables: `voltage`, `status` (`"ACTIVE"`, `"LOW_BATTERY"`, `"FAILED"`), `connected_trucks`, `current_load`, and `failure_time`.
- Integrated battery capacity threshold calculations.
- Appended `tower_status` and `connected_truck_count` tracking columns directly into tower CSV log outputs.

#### Phase 3: Load Redistribution
- Implemented [find_nearest_active_tower](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/3D_Kmeans_data_generation.py#L277) to dynamically reroute disconnected trucks to the nearest operating tower upon a local tower failure.
- This creates the potential for **cascading failures**: as trucks relocate, the target tower's power consumption surges, accelerating its battery drain and increasing its own failure risk.
- Appended `reconnection_event` flag to the CSV schema.

#### Phase 4: Stress Score Calculation
- Implemented [calculate_tower_stress](file:///c:/Users/Keshav/Desktop/minor%20project/MAP/3D_Kmeans_data_generation.py#L300), computing a composite health score $[0.0, 1.0]$ based on four weighted parameters:
  $$\text{Stress Score} = 0.35 \times \text{Battery Usage Rate} + 0.35 \times \text{Network Load} + 0.20 \times \text{Mesh Distance} + 0.10 \times \text{Failed Neighbors}$$
  - **Battery Usage Rate**: Normalized battery percentage drop per minute (maxed at $0.25\%$ SoC drop/min).
  - **Network Load**: Ratio of connected trucks relative to total trucks.
  - **Mesh Distance**: Average 2D distance to nearest neighboring towers (normalized to 1000m).
  - **Failed Neighbors**: Number of inoperative towers within a 500m radius (normalized to half the tower fleet).
- Added `tower_stress_score` tracking column to the CSV logging files.

---

## 🔮 Pending Work & Next Steps

The next stages of project development focus on completing the remaining implementation phases:

### 1. Phase 5: Add Failure Events
- **Objective**: Move beyond simple battery depletion (battery $< 5\%$) to trigger failures based on stress and operating conditions.
- **Triggers**: Tower status becomes `"FAILED"` if `stress_score > 0.85` (overload failures), or if average mesh distance exceeds safe margins.
- **Cascading Test**: Validate cascading failures where one tower failing pushes surrounding nodes over the stress threshold, triggering sequential failures.

### 2. Phase 6: Multi-Scenario Generator
- **Objective**: Auto-configure variable runs to generate diverse training datasets for ML.
- **Scenarios**:
  - *Light Traffic*: 10 trucks, 8 towers.
  - *Heavy Traffic Saturated*: 35 trucks, 8 towers.
  - *Sudden Outage*: Artificially disable a coordinator tower.
  - *Degradation Run*: Reduce starting capacity of selected towers.

### 3. Phase 7: Add Noise & System Randomness
- **Objective**: Break deterministic patterns so models learn robustness.
- **Parameters**: 
  - Truck travel speeds: Speed $\pm$ random jitter.
  - Battery starting capacities: $150\text{Ah} \pm 5\%$ normal noise.
  - Signal noise: Fluctuating transmission paths.

### 4. Phase 8: Enhanced Logging
- **Objective**: Track event timelines directly in the CSV outputs.
- **Columns to Add**:
  - `scenario_id`: Hash of the currently running traffic scenario.
  - `event_type`: State flags (`"NORMAL"`, `"OVERLOAD"`, `"CASCADE_FAILURE"`, `"RECOVERING"`).
  - `failure_imminent`: Binary warning flag ($1$ if stress exceeds critical threshold, $0$ otherwise).

### 5. Phase 9: ML Label Engineering
- **Objective**: Generate target labels for predictive training.
- **Targets**:
  - `will_fail_next_10min`: Binary label for classification models.
  - `remaining_useful_life_min` (RUL): Number of minutes until the tower's SoC falls below FAILED status.
