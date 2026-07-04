"""
simulation_3d.py  —  3-D Mining Sim with 2-D K-Median Algorithm + CSV Logging
================================================================================
Generates one CSV file per tower:  tower_<id>_log.csv
Each row = one SIM_STEP tick, columns match the training schema exactly.

Phase 7 additions:
  - Per-truck speed variation: SPEED_TRUCK ± TRUCK_SPEED_SIGMA
  - Per-tower battery capacity variation: BATT_AH ± BATT_AH_SIGMA_PCT%
  - TX power jitter: ±TX_POWER_JITTER_PCT% per measurement
  - Staggered truck start: random arrival offset up to TRUCK_ARRIVAL_JITTER_S
  - RANDOMNESS_SEED in config for full reproducibility
"""

import sys, os, json, math, random, heapq, csv
import pygame
import simpy
import numpy as np


# ══════════════════════════════════════════════════════════════════════
#  RESOURCE PATH
# ══════════════════════════════════════════════════════════════════════
def resource_path(f):
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, f)
    return f


# Try config.json first (default for runner), fallback to settings_3d.json or setting_3d.json
_cfg_path = None
for p in ["config.json", "settings_3d.json", "setting_3d.json"]:
    full_p = resource_path(p)
    if os.path.exists(full_p):
        _cfg_path = full_p
        break

if _cfg_path:
    try:
        with open(_cfg_path, "r", encoding="utf-8") as _fh:
            CFG = json.load(_fh)
        print(f"[OK]  Loaded {_cfg_path}")
    except Exception as _e:
        CFG = {}
        print(f"[ERR]  Failed to load {_cfg_path} ({_e}) — using defaults.")
else:
    CFG = {}
    print(f"[WARN] No configuration file found — using built-in defaults.")


def cfg(key, default):
    return CFG.get(key, default)


# ── simulation parameters ─────────────────────────────────────────────
NUM_TRUCKS          = int(cfg("NUM_TRUCKS",           20))
NUM_TOWERS          = int(cfg("NUM_TOWERS",            8))
SPEED_TRUCK         = float(cfg("SPEED_TRUCK",        1.2))
SPEED_TOWER         = float(cfg("SPEED_TOWER",         0.5))
SIM_STEP            = float(cfg("SIM_STEP",            1.0))
TIME_MULTIPLIER     = float(cfg("TIME_MULTIPLIER",     1.0))

MOVE_POWER          = float(cfg("MOVE_POWER",          4.0))
IDLE_POWER          = float(cfg("IDLE_POWER",          3.0))

BATT_VMAX           = float(cfg("BATTERY_VOLTAGE_MAX", 26.5))
BATT_VMIN           = float(cfg("BATTERY_VOLTAGE_MIN", 22.0))
BATT_AH             = float(cfg("BATTERY_AH",         150.0))
BATT_SCALE          = float(cfg("BATTERY_SCALE_FACTOR", 10.0))
BATT_CAP_WH         = (BATT_VMAX * BATT_AH) / BATT_SCALE

P0                  = float(cfg("P0",                  5.0))
PMAX                = float(cfg("PMAX",              250.0))
D0                  = float(cfg("D0",                 80.0))
PATH_LOSS           = float(cfg("PATH_LOSS",           2.5))

_comm_ov            = cfg("COMM_RADIUS_OVERRIDE", None)
COMM_RADIUS         = float(_comm_ov) if _comm_ov is not None \
                      else D0 * (PMAX / P0) ** (1.0 / PATH_LOSS)

REPOSITION_INTERVAL   = float(cfg("REPOSITION_INTERVAL",    60.0))
KMEDIAN_MAX_ITER      = int(cfg("KMEDIAN_MAX_ITER",          30))

# ── Phase 5: Failure event thresholds ─────────────────────────────────
# A tower whose stress_score stays >= this threshold for one tick also
# transitions to FAILED (in addition to the battery < 5% rule).
STRESS_FAIL_THRESHOLD = float(cfg("STRESS_FAIL_THRESHOLD", 0.85))

# ── Phase 7: Randomness parameters ────────────────────────────────────
# Seed — set to any integer for reproducible runs; None = fully random.
_RAND_SEED = cfg("RANDOMNESS_SEED", None)
if _RAND_SEED is not None:
    random.seed(int(_RAND_SEED))
    np.random.seed(int(_RAND_SEED))
    print(f"[SEED]  Randomness seeded with {_RAND_SEED}")
else:
    print("[SEED]  No RANDOMNESS_SEED set — using system entropy.")

# Truck speed variation: each truck speed ~ Normal(SPEED_TRUCK, TRUCK_SPEED_SIGMA)
# Set TRUCK_SPEED_SIGMA = 0 to disable variation.
TRUCK_SPEED_SIGMA     = float(cfg("TRUCK_SPEED_SIGMA",     SPEED_TRUCK * 0.10))  # ±10% 1-sigma
TRUCK_SPEED_MIN       = float(cfg("TRUCK_SPEED_MIN",       SPEED_TRUCK * 0.60))  # floor
TRUCK_SPEED_MAX       = float(cfg("TRUCK_SPEED_MAX",       SPEED_TRUCK * 1.50))  # ceiling

# Battery capacity variation per tower: capacity ~ Normal(BATT_AH, BATT_AH * pct)
BATT_AH_SIGMA_PCT     = float(cfg("BATT_AH_SIGMA_PCT",     0.05))   # 5% 1-sigma

# TX power measurement jitter: multiply raw tx_power() by Uniform(1-j, 1+j)
TX_POWER_JITTER_PCT   = float(cfg("TX_POWER_JITTER_PCT",   0.05))   # ±5%

# Truck staggered arrival: each truck may start up to this many seconds late
TRUCK_ARRIVAL_JITTER_S = float(cfg("TRUCK_ARRIVAL_JITTER_S", 10.0))  # 0 to N seconds

# ── Phase 9: Configurable Heuristic Weights ─────────────────────────────
# Tower Stress weights (35% Batt, 30% Load, 20% Dist, 15% Neighbor Failure Ratio)
STRESS_W_BATT         = float(cfg("STRESS_W_BATT",         0.35))
STRESS_W_LOAD         = float(cfg("STRESS_W_LOAD",         0.30))
STRESS_W_DIST         = float(cfg("STRESS_W_DIST",         0.20))
STRESS_W_NEIGH        = float(cfg("STRESS_W_NEIGH",        0.15))

# Cascade Risk weights (40% Neighbor Failure Ratio, 30% Current Load Ratio, 20% Battery Utilization, 10% Distance Factor)
CASCADE_W_NEIGH       = float(cfg("CASCADE_W_NEIGH",       0.40))
CASCADE_W_LOAD        = float(cfg("CASCADE_W_LOAD",        0.30))
CASCADE_W_BATT        = float(cfg("CASCADE_W_BATT",        0.20))
CASCADE_W_DIST        = float(cfg("CASCADE_W_DIST",        0.10))

# Network Health weights (40% Average Battery Level, 25% Active Tower Ratio, 20% Connectivity Score, 15% Communication Quality)
HEALTH_W_BATT         = float(cfg("HEALTH_W_BATT",         0.40))
HEALTH_W_TOWER_RATIO  = float(cfg("HEALTH_W_TOWER_RATIO",  0.25))
HEALTH_W_CONN         = float(cfg("HEALTH_W_CONN",         0.20))
HEALTH_W_QUALITY      = float(cfg("HEALTH_W_QUALITY",      0.15))

TOWER_HUB_GOALS     = cfg("TOWER_HUB_GOALS",
                           ["main_hub","e_hub","sw_hub","fw_hub","n_hub","s_hub"])

# ── CSV output directory ───────────────────────────────────────────────
CSV_DIR = cfg("CSV_OUTPUT_DIR", "tower_logs")
os.makedirs(CSV_DIR, exist_ok=True)

# ── Phase 6: Scenario ID ──────────────────────────────────────────────────
# Set by scenario_runner.py via config before launching the simulator.
# 0 = "interactive / manual" run (default).
SCENARIO_ID   = int(cfg("SCENARIO_ID",   0))
SCENARIO_NAME = str(cfg("SCENARIO_NAME", "manual"))

# ── display parameters ────────────────────────────────────────────────
WIDTH        = int(cfg("WINDOW_WIDTH",   1400))
HEIGHT       = int(cfg("WINDOW_HEIGHT",   900))
GRAPH_HEIGHT = int(cfg("GRAPH_HEIGHT",    200))
MAP_H        = HEIGHT - GRAPH_HEIGHT

ISO_ANG = math.radians(float(cfg("ISO_ANGLE_DEG", 30)))
ISO_SX  = float(cfg("ISO_SCALE_X", 1.00))
ISO_SY  = float(cfg("ISO_SCALE_Y", 0.55))
Z_SCALE = float(cfg("Z_SCALE",     0.18))

SHOW_LINKS = bool(cfg("SHOW_COMM_LINKS",    True))
SHOW_GRAPH = bool(cfg("SHOW_BATTERY_GRAPH", True))
SHOW_HUD   = bool(cfg("SHOW_HUD",           True))

_tc  = cfg("TOWER_COLOR",      [220, 30,  30])
_tkc = cfg("TRUCK_COLOR",      [  0, 60, 180])
_bg  = cfg("BACKGROUND_COLOR", [ 15, 18,  25])
TOWER_BASE_COLOR = tuple(int(v) for v in _tc)
TRUCK_COLOR      = tuple(int(v) for v in _tkc)
BG_COLOR         = tuple(int(v) for v in _bg)
WHITE = (255, 255, 255)

print(f"\n[SIM]  Towers={NUM_TOWERS}  Trucks={NUM_TRUCKS}  "
      f"CommR={COMM_RADIUS:.1f}m  BattCap={BATT_CAP_WH:.1f}Wh  "
      f"Reposition every {REPOSITION_INTERVAL}s\n")


# ══════════════════════════════════════════════════════════════════════
#  MAP DATA
# ══════════════════════════════════════════════════════════════════════
import MAP_3d_data as MD

NODES      = MD.NODES
ROAD_GRAPH = MD.ROAD_GRAPH
LOAD_ZONES = MD.LOAD_ZONES
DUMP_ZONES = MD.DUMP_ZONES
VIS_CHAINS = MD.VISUAL_CHAINS

_NODE_KEYS = list(NODES.keys())
_NODE_XY   = np.array([[float(NODES[k][0]), float(NODES[k][1])]
                        for k in _NODE_KEYS])


# ══════════════════════════════════════════════════════════════════════
#  AUTO-FIT ISOMETRIC VIEW
# ══════════════════════════════════════════════════════════════════════
def _compute_autofit():
    pad = 60
    pts = []
    for n in NODES.values():
        x, y, z = float(n[0]), float(n[1]), float(n[2])
        sx = (x - y) * math.cos(ISO_ANG) * ISO_SX
        sy = (x + y) * math.sin(ISO_ANG) * ISO_SY - z * Z_SCALE
        pts.append((sx, sy))
    xs = [p[0] for p in pts];  ys = [p[1] for p in pts]
    rw = max(xs) - min(xs);    rh = max(ys) - min(ys)
    if rw == 0 or rh == 0:
        return 1.0, WIDTH // 2, MAP_H // 2
    scale = min((WIDTH - 2*pad) / rw, (MAP_H - 2*pad) / rh)
    ox = WIDTH  // 2 - ((min(xs)+max(xs))/2) * scale
    oy = MAP_H  // 2 - ((min(ys)+max(ys))/2) * scale
    return scale, ox, oy

_AUTO_SCALE, _AUTO_OX, _AUTO_OY = _compute_autofit()
print(f"[VIEW] auto-fit  scale={_AUTO_SCALE:.4f}  "
      f"ox={_AUTO_OX:.1f}  oy={_AUTO_OY:.1f}")

view = {"scale": _AUTO_SCALE, "ox": _AUTO_OX, "oy": _AUTO_OY}

def world_to_screen(pos3, vs=None):
    if vs is None:
        vs = view
    x, y, z = float(pos3[0]), float(pos3[1]), float(pos3[2])
    s  = vs["scale"]
    sx = (x - y) * math.cos(ISO_ANG) * ISO_SX * s
    sy = (x + y) * math.sin(ISO_ANG) * ISO_SY * s - z * Z_SCALE * s
    return int(sx + vs["ox"]), int(sy + vs["oy"])


# ══════════════════════════════════════════════════════════════════════
#  A*
# ══════════════════════════════════════════════════════════════════════
def a_star(graph, start, goal):
    if start == goal:
        return [start]
    open_set  = [(0, start)]
    came_from = {}
    g_cost    = {start: 0.0}
    while open_set:
        _, cur = heapq.heappop(open_set)
        if cur == goal:
            path = []
            while cur in came_from:
                path.append(cur); cur = came_from[cur]
            path.append(start)
            return list(reversed(path))
        for nb, w in graph.get(cur, []):
            tg = g_cost.get(cur, 1e18) + w
            if tg < g_cost.get(nb, 1e18):
                came_from[nb] = cur
                g_cost[nb]    = tg
                heapq.heappush(open_set, (tg, nb))
    return []


# ══════════════════════════════════════════════════════════════════════
#  HELPERS
# ══════════════════════════════════════════════════════════════════════
def dist_xy(a, b):
    return math.hypot(float(a[0]) - float(b[0]), float(a[1]) - float(b[1]))

def dist_3d(a, b):
    return math.sqrt(
        (float(a[0])-float(b[0]))**2 +
        (float(a[1])-float(b[1]))**2 +
        (float(a[2])-float(b[2]))**2
    )

def tx_power(d):
    """Baseline TX power — no jitter.  Use tx_power_jittered() in the main loop."""
    return 0.0 if d == 0 else P0 * (d / D0) ** PATH_LOSS


def tx_power_jittered(d):
    """Phase 7: TX power with ±TX_POWER_JITTER_PCT random measurement noise."""
    base = tx_power(d)
    if base == 0.0 or TX_POWER_JITTER_PCT <= 0:
        return base
    jitter = random.uniform(1.0 - TX_POWER_JITTER_PCT, 1.0 + TX_POWER_JITTER_PCT)
    return base * jitter


def nearest_node_to(pos):
    diffs = _NODE_XY - np.array([float(pos[0]), float(pos[1])])
    return _NODE_KEYS[int(np.argmin((diffs**2).sum(axis=1)))]


def battery_voltage(pct):
    """Interpolate voltage from battery percentage."""
    return BATT_VMIN + (BATT_VMAX - BATT_VMIN) * (pct / 100.0)


def sample_truck_speed():
    """Phase 7: Sample a truck speed from Normal distribution, clamped."""
    speed = random.gauss(SPEED_TRUCK, TRUCK_SPEED_SIGMA)
    return max(TRUCK_SPEED_MIN, min(TRUCK_SPEED_MAX, speed))


def sample_tower_batt_ah():
    """Phase 7: Sample per-tower battery Ah capacity with ±BATT_AH_SIGMA_PCT variation."""
    sigma = BATT_AH * BATT_AH_SIGMA_PCT
    ah    = random.gauss(BATT_AH, sigma)
    return max(BATT_AH * 0.85, min(BATT_AH * 1.15, ah))  # clamp ±15%


# ══════════════════════════════════════════════════════════════════════
#  CSV COLUMN HEADER BUILDER
# ══════════════════════════════════════════════════════════════════════
def build_csv_header(num_trucks):
    """Build exact column list matching the training schema."""
    base = [
        # Phase 6: Scenario metadata (first two columns for easy filtering)
        "scenario_id", "scenario_name",
        "timestamp_s", "timestamp_min",
        "tower_id",
        "tower_x_m", "tower_y_m", "tower_z_m",
        "battery_pct", "battery_voltage_V", "tower_status",
        "battery_energy_remaining_Wh", "battery_capacity_Wh",
        # Phase 7: per-tower actual battery capacity (may differ from BATT_CAP_WH)
        "tower_batt_capacity_Wh",
        "current_draw_A", "ah_consumed_this_step", "ah_consumed_cumulative",
        "power_move_W", "power_idle_W", "power_mesh_comm_W", "power_truck_comm_W",
        "power_total_W",        "connected_truck_count",        "num_connected_towers", "connected_tower_ids",
        "connected_tower_x_coords_m", "connected_tower_y_coords_m",
        "connected_tower_z_coords_m",
        "connected_tower_distances_2d_m", "connected_tower_distances_3d_m",
        "mesh_tx_power_per_tower_W",
        "num_connected_trucks", "connected_truck_ids",
        "connected_truck_x_coords_m", "connected_truck_y_coords_m",
        "connected_truck_z_coords_m",
        "connected_truck_distances_2d_m", "connected_truck_distances_3d_m",
        "truck_tx_power_per_truck_W",
        "reconnection_event",
        "tower_stress_score",
        "failure_reason",          # Phase 5: "BATTERY" | "STRESS_OVERLOAD" | ""
        # Phase 8: Enhanced Logging
        "event_type",
        "rul_minutes",
        "failure_imminent_flag",
        # Phase 9: ML Label Engineering
        "will_fail_next_10min",
        "remaining_useful_life_min",
        "cascade_risk_score",
        "network_health_pct",
    ]
    for i in range(num_trucks):
        pfx = f"truck{i}"
        base += [
            f"{pfx}_id",
            f"{pfx}_x_m", f"{pfx}_y_m", f"{pfx}_z_m",
            f"{pfx}_dist2d_to_tower_m", f"{pfx}_dist3d_to_tower_m",
            f"{pfx}_connected_tower",
            f"{pfx}_speed_m_s",           # Phase 7: per-truck individual speed
        ]
    return base


# ══════════════════════════════════════════════════════════════════════
#  CSV LOGGER  — one per tower
# ══════════════════════════════════════════════════════════════════════
class TowerCSVLogger:
    def __init__(self, tower_id, num_trucks, output_dir):
        self.tower_id = tower_id
        self.num_trucks = num_trucks
        self.fname = os.path.join(output_dir, f"tower_{tower_id}_log.csv")
        self._fh     = open(self.fname, "w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._fh,
                                      fieldnames=build_csv_header(num_trucks))
        self._writer.writeheader()
        self._ah_cumulative = 0.0
        print(f"[CSV]  Logging tower {tower_id} -> {self.fname}")

    def write_row(self, row: dict):
        if "will_fail_next_10min" not in row:
            row["will_fail_next_10min"] = 0
        if "remaining_useful_life_min" not in row:
            row["remaining_useful_life_min"] = 9999.0
        self._writer.writerow(row)

    def flush(self):
        self._fh.flush()

    def close(self):
        self._fh.close()
        self.post_process_labels()

    def add_ah(self, delta_ah):
        self._ah_cumulative += delta_ah
        return self._ah_cumulative

    def post_process_labels(self):
        if not os.path.exists(self.fname):
            return
        try:
            with open(self.fname, "r", newline="", encoding="utf-8") as fh:
                reader = csv.DictReader(fh)
                rows = list(reader)
                fieldnames = reader.fieldnames
            if not rows:
                return

            failure_time = None
            for r in rows:
                if r.get("tower_status") == "FAILED":
                    try:
                        failure_time = float(r["timestamp_s"])
                        break
                    except ValueError:
                        pass

            for r in rows:
                try:
                    t = float(r["timestamp_s"])
                except ValueError:
                    continue

                if r.get("tower_status") == "FAILED":
                    will_fail = 0
                elif failure_time is not None and failure_time <= t + 600.0:
                    will_fail = 1
                else:
                    will_fail = 0

                if r.get("tower_status") == "FAILED":
                    rul_actual = 0.0
                elif failure_time is not None:
                    rul_actual = (failure_time - t) / 60.0
                else:
                    rul_actual = 9999.0

                r["will_fail_next_10min"] = will_fail
                r["remaining_useful_life_min"] = round(rul_actual, 4)

            with open(self.fname, "w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(rows)
        except Exception as e:
            print(f"[WARN] Post-processing labels failed for {self.fname}: {e}")


# ══════════════════════════════════════════════════════════════════════
#  HELPERS - PHASE 3
# ══════════════════════════════════════════════════════════════════════
def find_nearest_active_tower(truck_pos, towers):
    """
    Find the nearest tower with status=ACTIVE to reconnect a truck.
    Returns tower ID, or None if no ACTIVE towers exist.
    """
    active_towers = [(tid, tw) for tid, tw in towers.items() 
                     if tw.status == "ACTIVE"]
    
    if not active_towers:
        return None
    
    nearest_tid = None
    nearest_dist = float('inf')
    
    for tid, tw in active_towers:
        d = dist_xy(truck_pos, tw.pos)
        if d < nearest_dist:
            nearest_dist = d
            nearest_tid = tid
    
    return nearest_tid

# ── Phase 4: Stress Score Calculation ───────────────────────────────
def calculate_tower_stress(tower, towers, connected_trucks):
    """
    Calculate composite stress score for tower (0.0-1.0).
    
    Formula:
      stress = 0.35*battery_usage_rate + 0.35*network_load + 
               0.20*comm_distance + 0.10*failed_neighbor_count
    
    Args:
        tower: Tower object
        towers: Dict of all towers
        connected_trucks: List of trucks connected to this tower
    
    Returns:
        stress_score (0.0-1.0), higher = more stressed
    """
    # Component 1: Battery usage rate (how fast battery is draining)
    # Range: 0% to 100% per minute, normalized to [0.0, 1.0]
    # Assumes battery depletes from 100% to 0% in ~8 hours (480 min) of operation
    battery_usage_rate = (tower.battery_pct_prev - tower.pct) / 100.0  # per tick
    battery_usage_per_min = battery_usage_rate * 60.0  # per minute (SIM_STEP=1s)
    norm_battery_usage = min(1.0, battery_usage_per_min / 0.25)  # normalized (0.25% per min = max)
    
    # Component 2: Network load (number of connected trucks)
    # Normalized by expected max trucks (NUM_TRUCKS)
    norm_network_load = min(1.0, len(connected_trucks) / max(NUM_TRUCKS, 1))
    
    # Component 3: Average communication distance to connected towers
    # Measure: average 2D distance to mesh-connected towers
    # Normalized: longer distances = more power consumption = more stressed
    mesh_towers = [tw for tid, tw in towers.items() 
                   if tw.id != tower.id and tw.status != "FAILED"]
    if mesh_towers:
        avg_mesh_dist = sum(dist_xy(tower.pos, tw.pos) for tw in mesh_towers) / len(mesh_towers)
        norm_comm_distance = min(1.0, avg_mesh_dist / 1000.0)  # 1000m = max
    else:
        norm_comm_distance = 0.5  # moderate stress if isolated
    
    # Component 4: Neighbor Failure Ratio (failed neighbors / total neighbors in range)
    # Count towers within 500m (excluding self)
    total_neighbors = sum(1 for tw in towers.values() 
                           if tw.id != tower.id and 
                           dist_xy(tower.pos, tw.pos) < 500.0)
    failed_neighbors = sum(1 for tw in towers.values() 
                          if tw.status == "FAILED" and 
                          tw.id != tower.id and
                          dist_xy(tower.pos, tw.pos) < 500.0)
    norm_failed_neighbors = failed_neighbors / max(total_neighbors, 1) if total_neighbors > 0 else 0.0
    
    # Combine weighted components
    stress = (
        STRESS_W_BATT  * norm_battery_usage +
        STRESS_W_LOAD  * norm_network_load +
        STRESS_W_DIST  * norm_comm_distance +
        STRESS_W_NEIGH * norm_failed_neighbors
    )
    
    return min(1.0, max(0.0, stress))  # Clamp to [0.0, 1.0]

# ──────────────────────────────────────────────────────────────────────

# ══════════════════════════════════════════════════════════════════════
#  K-MEDIAN ALGORITHM
# ══════════════════════════════════════════════════════════════════════
def truck_to_nearest_nodes(trucks):
    nearest = []
    for truck in trucks:
        px, py = float(truck.pos[0]), float(truck.pos[1])
        diffs   = _NODE_XY - np.array([px, py])
        idx     = int(np.argmin((diffs**2).sum(axis=1)))
        nearest.append(_NODE_KEYS[idx])
    return nearest


def compute_kmedian_cost(facility_nodes, demand_nodes):
    total = 0.0
    for dnode in demand_nodes:
        dcoord = NODES[dnode]
        min_d  = min(dist_xy(dcoord, NODES[fn]) for fn in facility_nodes)
        total += min_d
    return total


def local_search_k_median(truck_nodes, k, max_iterations=None):
    if max_iterations is None:
        max_iterations = KMEDIAN_MAX_ITER
    all_nodes = _NODE_KEYS
    if k >= len(all_nodes):
        return list(all_nodes[:k])
    facilities   = random.sample(all_nodes, k)
    current_cost = compute_kmedian_cost(facilities, truck_nodes)
    for _iteration in range(max_iterations):
        improved = False
        for i in range(k):
            for candidate in all_nodes:
                if candidate in facilities:
                    continue
                new_fac  = facilities.copy()
                new_fac[i] = candidate
                new_cost = compute_kmedian_cost(new_fac, truck_nodes)
                if new_cost < current_cost:
                    facilities   = new_fac
                    current_cost = new_cost
                    improved     = True
                    break
            if improved:
                break
        if not improved:
            break
    return facilities


# ══════════════════════════════════════════════════════════════════════
#  TOWER NAVIGATION  (SimPy coroutine)
# ══════════════════════════════════════════════════════════════════════
def kmedian_navigation(env, tower, towers_dict, trucks):
    tower_index = int(tower.id)
    valid_hubs  = [g for g in TOWER_HUB_GOALS if g in NODES]
    if not valid_hubs:
        valid_hubs = [_NODE_KEYS[0]]
    start_node  = valid_hubs[tower_index % len(valid_hubs)]

    p = NODES[start_node].astype(float)
    tower.pos[:] = [p[0], p[1], p[2]]
    tower.current_node = start_node
    tower.target_node  = start_node

    yield env.timeout(tower_index * SIM_STEP)

    while True:
        if tower.id == "0":
            truck_nodes = truck_to_nearest_nodes(trucks)
            while len(truck_nodes) < NUM_TOWERS:
                truck_nodes.append(random.choice(_NODE_KEYS))
            print(f"[K-MEDIAN] t={env.now:.0f}s  running local-search "
                  f"(k={NUM_TOWERS}, demand={len(truck_nodes)}) …")
            medians = local_search_k_median(truck_nodes, NUM_TOWERS)
            print(f"[K-MEDIAN] done -> {medians}")
            for i, tid in enumerate(sorted(towers_dict.keys(),
                                            key=lambda x: int(x))):
                towers_dict[tid].target_node = (medians[i]
                                                if i < len(medians)
                                                else tower.current_node)

        yield env.timeout(SIM_STEP)

        target = tower.target_node
        if target != tower.current_node and target in NODES:
            route = a_star(ROAD_GRAPH, tower.current_node, target)
            if route and len(route) >= 2:
                for seg_i in range(len(route) - 1):
                    if tower.target_node != target:
                        break
                    p_from  = NODES[route[seg_i]].astype(float)
                    p_to    = NODES[route[seg_i + 1]].astype(float)
                    seg_len = float(np.linalg.norm(p_to - p_from))
                    if seg_len == 0:
                        continue
                    t_dist = 0.0
                    while t_dist < seg_len:
                        if tower.target_node != target:
                            break
                        t_dist = min(t_dist + tower.speed * SIM_STEP, seg_len)
                        alpha  = t_dist / seg_len
                        ip     = p_from + alpha * (p_to - p_from)
                        tower.pos[:] = [float(ip[0]), float(ip[1]),
                                        float(ip[2])]
                        tower.is_moving = True
                        yield env.timeout(SIM_STEP)
                    tower.current_node = route[seg_i + 1]
                if tower.target_node == target:
                    p = NODES[target].astype(float)
                    tower.pos[:] = [p[0], p[1], p[2]]
                    tower.current_node = target
                    tower.is_moving    = False

        sleep_time = max(SIM_STEP, REPOSITION_INTERVAL - SIM_STEP)
        tower.is_moving = False
        yield env.timeout(sleep_time)


# ══════════════════════════════════════════════════════════════════════
#  TRUCK NAVIGATION
# ══════════════════════════════════════════════════════════════════════
def navigate_truck(env, truck):
    goals = [g for g in (LOAD_ZONES + DUMP_ZONES) if g in NODES]
    cur   = random.choice(goals)
    p     = NODES[cur].astype(float)
    truck.pos[:] = [p[0], p[1], p[2]]

    while True:
        tgt = random.choice(goals)
        while tgt == cur:
            tgt = random.choice(goals)
        route = a_star(ROAD_GRAPH, cur, tgt)
        if not route or len(route) < 2:
            cur = tgt
            continue
        for i in range(len(route) - 1):
            p_from  = NODES[route[i]].astype(float)
            p_to    = NODES[route[i+1]].astype(float)
            seg_len = float(np.linalg.norm(p_to - p_from))
            if seg_len == 0:
                continue
            t_dist = 0.0
            while t_dist < seg_len:
                t_dist = min(t_dist + truck.speed * SIM_STEP, seg_len)
                alpha  = t_dist / seg_len
                ip     = p_from + alpha * (p_to - p_from)
                truck.pos[:] = [float(ip[0]), float(ip[1]), float(ip[2])]
                yield env.timeout(SIM_STEP)
        cur = tgt


# ══════════════════════════════════════════════════════════════════════
#  ENTITIES
# ══════════════════════════════════════════════════════════════════════
class Truck:
    def __init__(self, env, idx):
        self.id              = f"T{idx}"
        self.pos             = [0.0, 0.0, 0.0]
        # Phase 7: each truck gets its own speed drawn from a normal distribution
        self.speed           = sample_truck_speed()
        self.connected_tower = None
        # Phase 7: staggered start — trucks begin navigating at slightly different times
        _arrival_offset = random.uniform(0, TRUCK_ARRIVAL_JITTER_S)
        env.process(self._delayed_start(env, idx, _arrival_offset))

    def _delayed_start(self, env, idx, delay_s):
        """Phase 7: wait a random offset before beginning navigation."""
        if delay_s > 0:
            yield env.timeout(delay_s)
        yield from navigate_truck(env, self)


class Tower:
    def __init__(self, env, tid, graph_color, towers_dict, trucks):
        self.id           = tid
        self.pos          = [0.0, 0.0, 0.0]
        self.speed        = SPEED_TOWER
        # Phase 7: per-tower battery capacity variation
        _ah               = sample_tower_batt_ah()
        self.batt_cap_wh  = (BATT_VMAX * _ah) / BATT_SCALE  # actual Wh capacity (Phase 7: varies per tower)
        self.energy       = self.batt_cap_wh
        self.pct          = 100.0
        self.history      = []
        self.graph_color  = graph_color
        self.current_node = None
        self.target_node  = None
        self.is_moving    = False
        # ── Phase 2: Tower State ────────────────────────────
        self.voltage           = BATT_VMAX  # Battery voltage (computed from pct)
        self.status            = "ACTIVE"    # ACTIVE | LOW_BATTERY | FAILED
        self.connected_trucks  = []          # List of truck IDs connected to this tower
        self.current_load      = 0           # Count of connected trucks
        self.failure_time      = None        # Timestamp when failed (if applicable)
        # ─────────────────────────────────────────────────────
        # ── Phase 4: Stress Score ───────────────────────────
        self.stress_score      = 0.0         # Composite health metric (0.0-1.0)
        self.battery_pct_prev  = 100.0       # Previous battery % for rate calculation
        # ─────────────────────────────────────────────────────
        # ── Phase 5: Failure Reason ─────────────────────────
        self.failure_reason    = ""          # "BATTERY" | "STRESS_OVERLOAD" | ""
        # ─────────────────────────────────────────────────────
        # ── Phase 8: Enhanced Logging ───────────────────────
        self.prev_event_type   = "NORMAL"    # tracks previous step's event type
        # ─────────────────────────────────────────────────────
        env.process(kmedian_navigation(env, self, towers_dict, trucks))


def tower_graph_colors(n):
    return [(230, int(40 + (i/max(n-1,1))*200), int(40 + (i/max(n-1,1))*100))
            for i in range(n)]


# ══════════════════════════════════════════════════════════════════════
#  ELEVATION + ROAD RENDERING
# ══════════════════════════════════════════════════════════════════════
_zvals = [float(n[2]) for n in NODES.values()]
_z_min, _z_max = min(_zvals), max(_zvals)
_z_rng = max(_z_max - _z_min, 1.0)

def elevation_color(z):
    t = (float(z) - _z_min) / _z_rng
    return (int(60+t*80), int(100+t*130), int(60+t*50))

def build_road_segments(vs):
    segs = []
    for chain in VIS_CHAINS:
        valid = [n for n in chain if n in NODES]
        if len(valid) < 2:
            continue
        pts = [world_to_screen(NODES[n], vs) for n in valid]
        zs  = [float(NODES[n][2]) for n in valid]
        segs.append((pts, elevation_color(sum(zs)/len(zs))))
    return segs


# ══════════════════════════════════════════════════════════════════════
#  BATTERY COLOUR
# ══════════════════════════════════════════════════════════════════════
def battery_color(pct):
    if pct > 60:
        return (int(255*(1-(pct-60)/40)), 220, 40)
    elif pct > 20:
        return (255, int(70 + 150*(pct-20)/40), 20)
    return (255, 40, 40)


# ══════════════════════════════════════════════════════════════════════
#  CSV ROW BUILDER
# ══════════════════════════════════════════════════════════════════════
def build_csv_row(now, tw, towers, trucks, power_move, power_idle,
                  power_mesh, power_truck, power_total,
                  ah_this_step, ah_cumulative,
                  connected_mesh_towers, connected_trucks_list):
    """
    Build a complete row dict for tower tw at simulation time `now`.
    connected_mesh_towers : list of Tower objects within comm radius (excl. self)
    connected_trucks_list : list of Truck objects whose connected_tower == tw.id
    """
    voltage = battery_voltage(tw.pct)
    current_draw = power_total / max(voltage, 0.001)          # I = P / V

    # ── mesh tower details ────────────────────────────────────────────
    mesh_ids    = [t.id for t in connected_mesh_towers]
    mesh_x      = [round(t.pos[0], 3) for t in connected_mesh_towers]
    mesh_y      = [round(t.pos[1], 3) for t in connected_mesh_towers]
    mesh_z      = [round(t.pos[2], 3) for t in connected_mesh_towers]
    mesh_d2     = [round(dist_xy(tw.pos, t.pos), 3) for t in connected_mesh_towers]
    mesh_d3     = [round(dist_3d(tw.pos, t.pos), 3) for t in connected_mesh_towers]
    # Phase 7: use jittered TX power for mesh links
    mesh_txpow  = [round(tx_power_jittered(dist_xy(tw.pos, t.pos)), 4)
                   for t in connected_mesh_towers]

    # ── connected truck details ───────────────────────────────────────
    ctruck_ids  = [t.id for t in connected_trucks_list]
    ctruck_x    = [round(t.pos[0], 3) for t in connected_trucks_list]
    ctruck_y    = [round(t.pos[1], 3) for t in connected_trucks_list]
    ctruck_z    = [round(t.pos[2], 3) for t in connected_trucks_list]
    ctruck_d2   = [round(dist_xy(tw.pos, t.pos), 3) for t in connected_trucks_list]
    ctruck_d3   = [round(dist_3d(tw.pos, t.pos), 3) for t in connected_trucks_list]
    # Phase 7: use jittered TX power for truck links
    ctruck_txpow= [round(tx_power_jittered(dist_xy(tw.pos, t.pos)), 4)
                   for t in connected_trucks_list]

    row = {
        "timestamp_s":                    round(now, 2),
        "timestamp_min":                  round(now / 60.0, 4),
        "tower_id":                       tw.id,
        "tower_x_m":                      round(tw.pos[0], 3),
        "tower_y_m":                      round(tw.pos[1], 3),
        "tower_z_m":                      round(tw.pos[2], 3),
        "battery_pct":                    round(tw.pct, 4),
        "battery_voltage_V":              round(voltage, 4),
        "tower_status":                   tw.status,
        "battery_energy_remaining_Wh":    round(tw.energy, 4),
        "battery_capacity_Wh":            round(BATT_CAP_WH, 4),
        # Phase 7: this tower's actual (varied) capacity
        "tower_batt_capacity_Wh":         round(tw.batt_cap_wh, 4),
        "current_draw_A":                 round(current_draw, 4),
        "ah_consumed_this_step":          round(ah_this_step, 6),
        "ah_consumed_cumulative":         round(ah_cumulative, 4),
        "power_move_W":                   round(power_move, 4),
        "power_idle_W":                   round(power_idle, 4),
        "power_mesh_comm_W":              round(power_mesh, 4),
        "power_truck_comm_W":             round(power_truck, 4),
        "power_total_W":                  round(power_total, 4),        "connected_truck_count":          len(connected_trucks_list),        # ── mesh towers ──────────────────────────────────────────────
        "num_connected_towers":           len(connected_mesh_towers),
        "connected_tower_ids":            ";".join(str(x) for x in mesh_ids),
        "connected_tower_x_coords_m":     ";".join(str(x) for x in mesh_x),
        "connected_tower_y_coords_m":     ";".join(str(x) for x in mesh_y),
        "connected_tower_z_coords_m":     ";".join(str(x) for x in mesh_z),
        "connected_tower_distances_2d_m": ";".join(str(x) for x in mesh_d2),
        "connected_tower_distances_3d_m": ";".join(str(x) for x in mesh_d3),
        "mesh_tx_power_per_tower_W":      ";".join(str(x) for x in mesh_txpow),
        # ── connected trucks ─────────────────────────────────────────
        "num_connected_trucks":           len(connected_trucks_list),
        "connected_truck_ids":            ";".join(str(x) for x in ctruck_ids),
        "connected_truck_x_coords_m":     ";".join(str(x) for x in ctruck_x),
        "connected_truck_y_coords_m":     ";".join(str(x) for x in ctruck_y),
        "connected_truck_z_coords_m":     ";".join(str(x) for x in ctruck_z),
        "connected_truck_distances_2d_m": ";".join(str(x) for x in ctruck_d2),
        "connected_truck_distances_3d_m": ";".join(str(x) for x in ctruck_d3),
        "truck_tx_power_per_truck_W":     ";".join(str(x) for x in ctruck_txpow),
    }

    # ── per-truck global snapshot (all trucks, not just connected) ────
    for i, t in enumerate(trucks):
        d2 = round(dist_xy(tw.pos, t.pos), 3)
        d3 = round(dist_3d(tw.pos, t.pos), 3)
        pfx = f"truck{i}"
        row[f"{pfx}_id"]                  = t.id
        row[f"{pfx}_x_m"]                 = round(t.pos[0], 3)
        row[f"{pfx}_y_m"]                 = round(t.pos[1], 3)
        row[f"{pfx}_z_m"]                 = round(t.pos[2], 3)
        row[f"{pfx}_dist2d_to_tower_m"]   = d2
        row[f"{pfx}_dist3d_to_tower_m"]   = d3
        row[f"{pfx}_connected_tower"]      = t.connected_tower if t.connected_tower is not None else ""
        # Phase 7: log per-truck actual speed so ML can use it as a feature
        row[f"{pfx}_speed_m_s"]           = round(t.speed, 4)

    # Phase 3: Reconnection event — populated by the caller (main loop)
    # Default 0; the main loop overwrites this to 1 when a reconnection occurs.
    row["reconnection_event"]            = 0

    # Phase 4: Tower stress score (composite health metric)
    row["tower_stress_score"]            = round(tw.stress_score, 4)

    # Phase 5: Failure reason
    row["failure_reason"]                = tw.failure_reason

    # Phase 6: Scenario identity (stamped on every row)
    row["scenario_id"]                   = SCENARIO_ID
    row["scenario_name"]                 = SCENARIO_NAME

    # Phase 8: Enhanced Logging & RUL Info
    # 1. RUL calculation
    if tw.status == "FAILED":
        rul_min = 0.0
    else:
        rem_e = max(0.0, tw.energy - 0.05 * tw.batt_cap_wh)
        rul_min = (rem_e / max(power_total, 0.001)) * 60.0
        rul_min = round(min(rul_min, 9999.0), 4)

    # 2. Failure Imminent Flag (1 if stress >= 0.70 or battery <= 10%, and not failed)
    if tw.status != "FAILED" and (tw.stress_score >= 0.70 or tw.pct <= 10.0):
        fail_imminent = 1
    else:
        fail_imminent = 0

    # 3. Event Type Transitions
    if tw.status == "FAILED":
        other_failed = any(otw.status == "FAILED" and oid != tw.id for oid, otw in towers.items())
        current_event = "CASCADE_FAILURE" if other_failed else "FAILURE"
    elif tw.stress_score >= 0.70:
        current_event = "OVERLOAD"
    elif tw.prev_event_type in ("OVERLOAD", "FAILURE", "CASCADE_FAILURE") and tw.stress_score < 0.70:
        current_event = "RECOVERY"
    else:
        current_event = "NORMAL"

    tw.prev_event_type = current_event

    row["rul_minutes"]                   = rul_min
    row["failure_imminent_flag"]         = fail_imminent
    row["event_type"]                    = current_event

    # Phase 9: ML Label Engineering
    # 1. Cascade Risk calculation
    neigh_total = sum(1 for otw in towers.values() if otw.id != tw.id and dist_xy(tw.pos, otw.pos) < 500.0)
    neigh_failed = sum(1 for otw in towers.values() if otw.status == "FAILED" and otw.id != tw.id and dist_xy(tw.pos, otw.pos) < 500.0)
    neighbor_failure_ratio = neigh_failed / max(neigh_total, 1) if neigh_total > 0 else 0.0
    
    current_load_ratio = len(connected_trucks_list) / max(len(trucks), 1)
    battery_utilization = 1.0 - (tw.pct / 100.0)
    
    active_neighbors = [otw for otw in towers.values() if otw.id != tw.id and otw.status != "FAILED" and dist_xy(tw.pos, otw.pos) <= COMM_RADIUS]
    avg_dist = sum(dist_xy(tw.pos, otw.pos) for otw in active_neighbors) / len(active_neighbors) if active_neighbors else 0.0
    distance_factor = min(1.0, avg_dist / COMM_RADIUS) if active_neighbors else 0.0

    if tw.status == "FAILED":
        cascade_risk = 0.0
    else:
        cascade_risk = (
            CASCADE_W_NEIGH * neighbor_failure_ratio +
            CASCADE_W_LOAD  * current_load_ratio +
            CASCADE_W_BATT  * battery_utilization +
            CASCADE_W_DIST  * distance_factor
        )
        cascade_risk = round(min(1.0, max(0.0, cascade_risk)), 4)

    # 2. Network Health calculation
    avg_battery = sum(otw.pct for otw in towers.values()) / len(towers)
    active_ratio = sum(1 for otw in towers.values() if otw.status != "FAILED") / len(towers)
    active_ratio_pct = active_ratio * 100.0
    
    connected_trucks_count = sum(1 for t in trucks if t.connected_tower is not None)
    connectivity_score = (connected_trucks_count / len(trucks)) * 100.0
    
    connected_trucks_list_all = [t for t in trucks if t.connected_tower is not None]
    if connected_trucks_list_all:
        total_quality = 0.0
        for t in connected_trucks_list_all:
            tw_of_truck = towers.get(t.connected_tower)
            if tw_of_truck:
                d = dist_xy(t.pos, tw_of_truck.pos)
                d = min(d, COMM_RADIUS)
                total_quality += (1.0 - (d / COMM_RADIUS))
        comm_quality = (total_quality / len(connected_trucks_list_all)) * 100.0
    else:
        comm_quality = 0.0

    network_health = (
        HEALTH_W_BATT        * avg_battery +
        HEALTH_W_TOWER_RATIO * active_ratio_pct +
        HEALTH_W_CONN        * connectivity_score +
        HEALTH_W_QUALITY     * comm_quality
    )
    network_health = round(min(100.0, max(0.0, network_health)), 2)

    row["cascade_risk_score"]            = cascade_risk
    row["network_health_pct"]            = network_health
    row["will_fail_next_10min"]          = 0
    row["remaining_useful_life_min"]     = 9999.0

    return row


# ══════════════════════════════════════════════════════════════════════
#  DRAW HELPERS
# ══════════════════════════════════════════════════════════════════════
def draw_battery_graph(screen, towers, font, graph_rect):
    pygame.draw.rect(screen, (25, 25, 35), graph_rect)
    pygame.draw.rect(screen, (80, 80, 80), graph_rect, 1)
    for pct in (0, 25, 50, 75, 100):
        gy = graph_rect.bottom - (pct/100)*graph_rect.height
        pygame.draw.line(screen, (50,50,65),
                         (graph_rect.left, int(gy)),
                         (graph_rect.right, int(gy)), 1)
        screen.blit(font.render(f"{pct}%", True, (110,110,130)),
                    (graph_rect.left-34, int(gy)-7))
    for tw in towers.values():
        if len(tw.history) < 2:
            continue
        n   = len(tw.history)
        pts = [(int(graph_rect.x + (i/n)*graph_rect.width),
                int(graph_rect.bottom - (p/100)*graph_rect.height))
               for i, p in enumerate(tw.history)]
        pygame.draw.lines(screen, tw.graph_color, False, pts, 2)
        lx, ly = pts[-1]
        screen.blit(font.render(f"{tw.id}:{tw.pct:.0f}%", True, tw.graph_color),
                    (min(lx+4, graph_rect.right-70),
                     max(ly-10, graph_rect.top+2)))


def draw_hud(screen, font, towers, trucks, now):
    pcts       = [tw.pct for tw in towers.values()]
    avg_pct    = sum(pcts)/max(len(pcts), 1)
    std_pct    = float(np.std(pcts)) if len(pcts) > 1 else 0.0
    total_conn = sum(1 for t in trucks if t.connected_tower is not None)
    moving     = sum(1 for tw in towers.values() if tw.is_moving)

    lines = [
        f"Sim: {now:.0f}s ({now/60:.1f} min)  |  "
        f"Towers: {NUM_TOWERS}   Trucks: {NUM_TRUCKS}   CommR: {COMM_RADIUS:.0f}m",
        f"Connected trucks: {total_conn}/{NUM_TRUCKS}  |  "
        f"Avg battery: {avg_pct:.1f}%   Std-dev: {std_pct:.2f}%  |  "
        f"Reposition every {REPOSITION_INTERVAL:.0f}s",
        f"Moving towers: {moving}/{NUM_TOWERS}   |   "
        f"Algorithm: Local-Search K-Median (max {KMEDIAN_MAX_ITER} iter)",
        f"CSV logging -> {CSV_DIR}/tower_<id>_log.csv",
        "SPACE=pause   ESC=quit   R=reset view   SCROLL=zoom   MMB-drag=pan",
    ]
    for tw in towers.values():
        conn = sum(1 for t in trucks if t.connected_tower == tw.id)
        mv   = "-> moving" if tw.is_moving else "· idle  "
        tgt  = tw.target_node if tw.target_node else "—"
        lines.append(
            f"  [{mv}] Tower {tw.id}  "
            f"cur:{tw.current_node} -> tgt:{tgt}  |  "
            f"{tw.pct:.1f}%  {tw.energy:.0f}Wh  trucks:{conn}")

    for i, line in enumerate(lines):
        surf = font.render(line, True, WHITE)
        bg   = pygame.Surface((surf.get_width()+6, surf.get_height()+2),
                               pygame.SRCALPHA)
        bg.fill((0, 0, 0, 155))
        screen.blit(bg,   (8, 8+i*18-1))
        screen.blit(surf, (11, 8+i*18))


def draw_elevation_bar(screen, font):
    bx, by, bw, bh = WIDTH-40, 40, 12, 120
    for i in range(bh):
        t = 1 - i/bh
        pygame.draw.line(screen,
                         (int(20+t*80), int(60+t*120), int(20+t*40)),
                         (bx, by+i), (bx+bw, by+i))
    pygame.draw.rect(screen, (120,120,120), (bx,by,bw,bh), 1)
    hi = font.render(f"{_z_max:.0f}m", True, (200,230,180))
    lo = font.render(f"{_z_min:.0f}m", True, (140,180,120))
    screen.blit(hi, (bx-hi.get_width()-2, by-2))
    screen.blit(lo, (bx-lo.get_width()-2, by+bh-8))


# ══════════════════════════════════════════════════════════════════════
#  MAIN
# ══════════════════════════════════════════════════════════════════════
def run_simulation():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption(
        f"3D Mining — {NUM_TOWERS} Towers (Local-Search K-Median) | {NUM_TRUCKS} Trucks")
    clock = pygame.time.Clock()
    font  = pygame.font.SysFont("Consolas", 13)
    fontB = pygame.font.SysFont("Consolas", 15, bold=True)

    # ── build entities ────────────────────────────────────────────────
    env        = simpy.Environment()
    tcolors    = tower_graph_colors(NUM_TOWERS)
    tower_ids  = [str(i) for i in range(NUM_TOWERS)]

    trucks = [Truck(env, i) for i in range(NUM_TRUCKS)]

    towers = {}
    for i, tid in enumerate(tower_ids):
        towers[tid] = Tower(env, tid, tcolors[i], towers, trucks)

    # ── open CSV loggers ──────────────────────────────────────────────
    loggers = {}
    for tid in tower_ids:
        loggers[tid] = TowerCSVLogger(tid, NUM_TRUCKS, CSV_DIR)

    print(f"[SIM] {NUM_TOWERS} towers + {NUM_TRUCKS} trucks ready.\n")
    print(f"[CSV] Writing to: {os.path.abspath(CSV_DIR)}/\n")

    # ── layout ────────────────────────────────────────────────────────
    graph_rect = pygame.Rect(46, HEIGHT-GRAPH_HEIGHT+18,
                             WIDTH-92, GRAPH_HEIGHT-36)
    road_segs  = build_road_segments(view)

    running     = True
    sim_running = True
    dragging    = False
    drag_start  = (0, 0)
    view_start  = (_AUTO_OX, _AUTO_OY)

    def _comm_px():
        a = world_to_screen([0, 0, 0])
        b = world_to_screen([COMM_RADIUS, 0, 0])
        return max(4, abs(b[0]-a[0]))
    comm_px = _comm_px()

    flush_counter = 0   # flush CSV every 100 ticks

    # ── main loop ─────────────────────────────────────────────────────
    while running:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    running = False
                elif ev.key == pygame.K_SPACE:
                    sim_running = not sim_running
                elif ev.key == pygame.K_r:
                    view["scale"] = _AUTO_SCALE
                    view["ox"]    = _AUTO_OX
                    view["oy"]    = _AUTO_OY
                    road_segs = build_road_segments(view)
                    comm_px   = _comm_px()
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 2:
                dragging   = True
                drag_start = ev.pos
                view_start = (view["ox"], view["oy"])
            elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 2:
                dragging = False
            elif ev.type == pygame.MOUSEMOTION and dragging:
                view["ox"] = view_start[0] + ev.pos[0] - drag_start[0]
                view["oy"] = view_start[1] + ev.pos[1] - drag_start[1]
                road_segs  = build_road_segments(view)
            elif ev.type == pygame.MOUSEWHEEL:
                f = 1.1 if ev.y > 0 else 0.9
                view["scale"] = max(0.05, min(8.0, view["scale"]*f))
                road_segs = build_road_segments(view)
                comm_px   = _comm_px()

        # ── simulation tick ───────────────────────────────────────────
        if sim_running:
            env.run(until=env.now + SIM_STEP)
            now = env.now

            # ── connectivity ─────────────────────────────────────────
            for t in trucks:
                best_tid, best_d = None, float('inf')
                for tid, tw in towers.items():
                    d = dist_xy(t.pos, tw.pos)
                    if d < best_d:
                        best_d, best_tid = d, tid
                t.connected_tower = best_tid if best_d <= COMM_RADIUS else None

            # ── Phase 3: Load Redistribution ──────────────────────────
            # If a tower failed, its trucks reconnect to nearest ACTIVE tower.
            # Track which trucks actually switched so reconnection_event = 1.
            reconnected_trucks = set()   # truck IDs that switched this tick
            for truck in trucks:
                if truck.connected_tower is not None:
                    current_tower = towers.get(truck.connected_tower)
                    # If connected tower is FAILED, find new tower
                    if current_tower and current_tower.status == "FAILED":
                        new_tower_id = find_nearest_active_tower(truck.pos, towers)
                        if new_tower_id is not None:
                            truck.connected_tower = new_tower_id
                            reconnected_trucks.add(truck.id)  # flag for CSV
            # ──────────────────────────────────────────────────────────

            # ── battery & power + CSV logging ─────────────────────────
            for tid, tw in towers.items():
                if tw.pct <= 0:
                    continue

                # ── Phase 2+5: Update tower status ──────────────────
                # Phase 2 rules: battery thresholds
                # Phase 5 rule:  stress_score >= STRESS_FAIL_THRESHOLD
                #                also triggers FAILED (stress overload)
                if tw.status != "FAILED":   # only change non-failed towers
                    if tw.pct > 20 and tw.stress_score < STRESS_FAIL_THRESHOLD:
                        tw.status = "ACTIVE"
                    elif tw.pct > 5 and tw.stress_score < STRESS_FAIL_THRESHOLD:
                        tw.status = "LOW_BATTERY"
                    elif tw.pct <= 5:
                        # Battery depletion failure
                        tw.status = "FAILED"
                        if tw.failure_time is None:
                            tw.failure_time = now
                            tw.failure_reason = "BATTERY"
                            print(f"[FAIL] t={now:.0f}s  Tower {tid}  -> BATTERY depletion")
                    else:
                        # stress_score >= STRESS_FAIL_THRESHOLD
                        tw.status = "FAILED"
                        if tw.failure_time is None:
                            tw.failure_time = now
                            tw.failure_reason = "STRESS_OVERLOAD"
                            print(f"[FAIL] t={now:.0f}s  Tower {tid}  -> STRESS_OVERLOAD "
                                  f"(stress={tw.stress_score:.3f})")
                # ────────────────────────────────────────────────────

                # ── Phase 4: Calculate stress score ─────────────────
                # Get connected trucks early for stress calculation
                conn_trucks_temp = [t for t in trucks if t.connected_tower == tid]
                tw.stress_score = calculate_tower_stress(tw, towers, conn_trucks_temp)
                # ────────────────────────────────────────────────────

                # Mesh: other towers within comm radius
                mesh_towers = [
                    otw for oid, otw in towers.items()
                    if oid != tid and dist_xy(tw.pos, otw.pos) <= COMM_RADIUS
                ]
                # Trucks connected to this tower
                conn_trucks = [t for t in trucks if t.connected_tower == tid]
                
                # ── Phase 2: Track connected trucks ─────────────────
                tw.connected_trucks = [t.id for t in conn_trucks]
                tw.current_load = len(conn_trucks)
                # ────────────────────────────────────────────────────

                # Phase 7: use jittered TX power for energy accounting
                mesh_p   = sum(tx_power_jittered(dist_xy(tw.pos, otw.pos))
                               for otw in mesh_towers)
                truck_p  = sum(tx_power_jittered(dist_xy(tw.pos, t.pos))
                               for t in conn_trucks)
                motion_p = MOVE_POWER if tw.is_moving else 0.0
                total_p  = IDLE_POWER + motion_p + mesh_p + truck_p

                # Energy delta — Phase 7: normalised against this tower's own capacity
                energy_delta_wh = total_p * (SIM_STEP / 3600.0) * TIME_MULTIPLIER
                tw.energy -= energy_delta_wh
                tw.pct     = max(0.0, (tw.energy / tw.batt_cap_wh) * 100.0)
                tw.history.append(tw.pct)

                # Update battery_pct_prev for next stress score calculation
                tw.battery_pct_prev = tw.pct

                # Ah consumed this step  (Wh / V_nominal)
                voltage      = battery_voltage(tw.pct)
                ah_this_step = energy_delta_wh / max(voltage, 0.001)
                ah_cumul     = loggers[tid].add_ah(ah_this_step)

                # Build and write CSV row
                row = build_csv_row(
                    now, tw, towers, trucks,
                    power_move  = motion_p,
                    power_idle  = IDLE_POWER,
                    power_mesh  = mesh_p,
                    power_truck = truck_p,
                    power_total = total_p,
                    ah_this_step = ah_this_step,
                    ah_cumulative = ah_cumul,
                    connected_mesh_towers = mesh_towers,
                    connected_trucks_list = conn_trucks,
                )
                # ── Phase 3 fix: flag reconnection_event = 1 if any
                #    truck connected to THIS tower reconnected this tick
                if any(t.connected_tower == tid and t.id in reconnected_trucks
                       for t in trucks):
                    row["reconnection_event"] = 1
                loggers[tid].write_row(row)

            # Periodic flush so data isn't lost if window is closed
            flush_counter += 1
            if flush_counter >= 100:
                for lg in loggers.values():
                    lg.flush()
                flush_counter = 0

            if all(tw.pct <= 0 for tw in towers.values()):
                sim_running = False
                print("[SIM] All towers depleted.")

        # ── render ────────────────────────────────────────────────────
        screen.fill(BG_COLOR)

        for pts, col in road_segs:
            if len(pts) >= 2:
                dc = tuple(max(0, c-30) for c in col)
                pygame.draw.lines(screen, dc, False, pts, 1)

        w2s = world_to_screen

        if SHOW_LINKS:
            for tid, tw in towers.items():
                if tw.pct <= 0:
                    continue
                tp = w2s(tw.pos)
                for t in trucks:
                    if t.connected_tower == tid:
                        pygame.draw.line(screen, (50,50,90), tp, w2s(t.pos), 1)

        for tw in towers.values():
            if tw.target_node and tw.target_node in NODES and tw.is_moving:
                pygame.draw.line(screen, (100, 100, 30),
                                 w2s(tw.pos), w2s(NODES[tw.target_node]), 1)

        for tid, tw in towers.items():
            if tw.pct <= 0:
                continue
            sp   = w2s(tw.pos)
            bcol = battery_color(tw.pct)

            if tw.target_node and tw.target_node in NODES:
                tgt_sp = w2s(NODES[tw.target_node])
                pygame.draw.circle(screen, tw.graph_color, tgt_sp, 5, 2)

            ex = int(comm_px * math.cos(ISO_ANG) * ISO_SX)
            ey = int(comm_px * math.sin(ISO_ANG) * ISO_SY)
            if ex > 3 and ey > 3:
                pygame.draw.ellipse(screen, bcol,
                    pygame.Rect(sp[0]-ex, sp[1]-ey, 2*ex, 2*ey), 1)

            pygame.draw.circle(screen, (60,0,0),   (sp[0]+2, sp[1]+2), 9)
            pygame.draw.circle(screen, bcol,         sp, 9)
            pygame.draw.circle(screen, WHITE,         sp, 9, 1)
            if tw.is_moving:
                pygame.draw.circle(screen, WHITE, sp, 3)

            screen.blit(font.render(tw.id, True, WHITE), (sp[0]+12, sp[1]-8))
            screen.blit(font.render(f"{tw.pct:.0f}%", True, bcol),
                        (sp[0]+12, sp[1]+4))

        for t in trucks:
            sp = w2s(t.pos)
            pygame.draw.circle(screen, (0,20,60),    (sp[0]+1, sp[1]+1), 5)
            pygame.draw.circle(screen, TRUCK_COLOR,   sp, 5)
            pygame.draw.circle(screen, (120,160,255), sp, 5, 1)

        for zn in LOAD_ZONES:
            if zn in NODES:
                sp = w2s(NODES[zn])
                if 0 <= sp[0] < WIDTH and 0 <= sp[1] < MAP_H:
                    pygame.draw.circle(screen, (0,200,80), sp, 4)
        for zn in DUMP_ZONES:
            if zn in NODES:
                sp = w2s(NODES[zn])
                if 0 <= sp[0] < WIDTH and 0 <= sp[1] < MAP_H:
                    pygame.draw.circle(screen, (255,180,0), sp, 4)

        draw_elevation_bar(screen, font)

        if SHOW_GRAPH:
            pygame.draw.rect(screen, (8,8,14),
                             (0, HEIGHT-GRAPH_HEIGHT, WIDTH, GRAPH_HEIGHT))
            draw_battery_graph(screen, towers, font, graph_rect)
            pcts    = [tw.pct for tw in towers.values()]
            std_now = float(np.std(pcts)) if pcts else 0.0
            ts = fontB.render(
                f"Tower Battery (%)  —  K-Median (local search)  "
                f"|  Std-dev: {std_now:.2f}%",
                True, (180,180,200))
            screen.blit(ts, (graph_rect.centerx - ts.get_width()//2,
                             HEIGHT-GRAPH_HEIGHT+2))

        if SHOW_HUD:
            draw_hud(screen, font, towers, trucks, env.now)

        pygame.draw.circle(screen, (0,200,80),
                           (WIDTH-120, HEIGHT-GRAPH_HEIGHT-22), 5)
        screen.blit(font.render("Load zone", True, (180,230,180)),
                    (WIDTH-110, HEIGHT-GRAPH_HEIGHT-28))
        pygame.draw.circle(screen, (255,180,0),
                           (WIDTH-120, HEIGHT-GRAPH_HEIGHT-8), 5)
        screen.blit(font.render("Dump zone", True, (255,210,130)),
                    (WIDTH-110, HEIGHT-GRAPH_HEIGHT-14))

        pygame.draw.line(screen, (60,60,70),
                         (0, HEIGHT-GRAPH_HEIGHT),
                         (WIDTH, HEIGHT-GRAPH_HEIGHT), 1)

        if not sim_running:
            ps = fontB.render(
                "⏸  PAUSED — SPACE to resume | R = reset view | ESC = quit",
                True, (255,230,60))
            screen.blit(ps, (WIDTH//2 - ps.get_width()//2, MAP_H//2-14))

        pygame.display.flip()
        clock.tick(60)

    # ── close all CSV files ───────────────────────────────────────────
    for lg in loggers.values():
        lg.flush()
        lg.close()
    print(f"\n[CSV] All tower logs saved to: {os.path.abspath(CSV_DIR)}/")

    pygame.quit()
    print("[DONE] Simulation ended.")


if __name__ == "__main__":
    run_simulation()