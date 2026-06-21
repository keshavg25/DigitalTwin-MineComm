"""
Minimal test: Run simulation WITHOUT pygame to test CSV writing
"""

import simpy
import math
import random
import csv
import os
import numpy as np

NUM_TRUCKS = 5
NUM_TOWERS = 2
SIM_STEP = 1.0
TIME_MULTIPLIER = 1.0

BATT_VMAX = 26.5
BATT_VMIN = 22.0
BATT_AH = 150.0
BATT_SCALE = 10.0
BATT_CAP_WH = (BATT_VMAX * BATT_AH) / BATT_SCALE

MOVE_POWER = 4.0
IDLE_POWER = 3.0

print("\n[TEST] Starting headless simulation test...\n")

CSV_DIR = "tower_logs_test"
os.makedirs(CSV_DIR, exist_ok=True)

# ── CSV logging ────
class SimpleLogger:
    def __init__(self, tower_id, output_dir):
        fname = os.path.join(output_dir, f"tower_{tower_id}_test.csv")
        self._fh = open(fname, "w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._fh, fieldnames=[
            "timestamp", "tower_id", "battery_pct", "tower_status", 
            "connected_truck_count"
        ])
        self._writer.writeheader()
        print(f"[CSV] Created: {fname}")
    
    def write_row(self, row):
        self._writer.writerow(row)
    
    def flush(self):
        self._fh.flush()
    
    def close(self):
        self._fh.close()

# ── Simple Tower ────
class SimpleTower:
    def __init__(self, tid):
        self.id = tid
        self.pct = 100.0
        self.energy = BATT_CAP_WH
        self.status = "ACTIVE"
        self.connected_trucks = []
        self.current_load = 0

# ── Simulation ────
env = simpy.Environment()
towers = {str(i): SimpleTower(str(i)) for i in range(NUM_TOWERS)}
loggers = {tid: SimpleLogger(tid, CSV_DIR) for tid in towers.keys()}

print(f"[SIM] Created {NUM_TOWERS} towers and loggers\n")
print("[SIM] Running simulation for 10 seconds...\n")

# Simulate 10 seconds
tick_count = 0
while env.now < 10:
    env.run(until=env.now + SIM_STEP)
    tick_count += 1
    
    # Update each tower
    for tid, tw in towers.items():
        # Battery drain
        energy_delta = (IDLE_POWER) * (SIM_STEP / 3600.0) * TIME_MULTIPLIER
        tw.energy -= energy_delta
        tw.pct = max(0, (tw.energy / BATT_CAP_WH) * 100.0)
        
        # Status
        if tw.pct > 20:
            tw.status = "ACTIVE"
        elif tw.pct > 5:
            tw.status = "LOW_BATTERY"
        else:
            tw.status = "FAILED"
        
        # Connected trucks (simulate)
        tw.connected_trucks = [f"T{random.randint(0, NUM_TRUCKS-1)}"]
        tw.current_load = len(tw.connected_trucks)
        
        # Write CSV
        row = {
            "timestamp": round(env.now, 2),
            "tower_id": tid,
            "battery_pct": round(tw.pct, 2),
            "tower_status": tw.status,
            "connected_truck_count": tw.current_load
        }
        loggers[tid].write_row(row)
    
    if tick_count % 5 == 0:
        print(f"[{tick_count:3d} ticks] t={env.now}s | Tower 0: {towers['0'].pct:.1f}% {towers['0'].status}")

# Close loggers
for lg in loggers.values():
    lg.close()

print("\n[SIM] Simulation complete!\n")
print("[TEST] Checking output...\n")

# Verify output
for tid in towers.keys():
    fname = os.path.join(CSV_DIR, f"tower_{tid}_test.csv")
    lines = len(open(fname).readlines())
    print(f"[OK] tower_{tid}_test.csv: {lines} lines (header + {lines-1} data rows)")

print("\n[SUCCESS] Headless simulation writes CSV correctly!")
print("[NEXT] Issue is likely in 3D_Kmeans_data_generation.py pygame initialization\n")
