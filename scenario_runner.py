#!/usr/bin/env python
"""
Phase 6: Scenario Generator  |  Phase 7: Randomness
=====================================================
Runs the simulator once per scenario with a different config.
Each scenario writes its CSVs into its own sub-folder:
    tower_logs/scenario_1_light_traffic/
    tower_logs/scenario_2_heavy_traffic/
    ...

Phase 7 randomness knobs (added to every scenario):
    RANDOMNESS_SEED       — int for full reproducibility, or null for entropy
    TRUCK_SPEED_SIGMA     — std-dev of per-truck speed (m/s); 0 = no variation
    BATT_AH_SIGMA_PCT     — fractional std-dev of per-tower battery capacity
    TX_POWER_JITTER_PCT   — uniform ± jitter on every TX power measurement
    TRUCK_ARRIVAL_JITTER_S— max random delay before a truck starts moving

Usage:
    python scenario_runner.py                   # run all 5 scenarios
    python scenario_runner.py --scenario 2      # run only scenario 2
    python scenario_runner.py --duration 120    # 120 s per scenario (default 60)
    python scenario_runner.py --list            # list scenarios and exit

Each scenario injects its own config.json, then launches the simulator as a
subprocess for --duration seconds.  The base config.json is restored afterwards.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import csv

# ── paths ─────────────────────────────────────────────────────────────────────
BASE_DIR     = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE  = os.path.join(BASE_DIR, "config.json")
CONFIG_BACKUP = os.path.join(BASE_DIR, "config_backup.json")
SIM_SCRIPT   = os.path.join(BASE_DIR, "3D_Kmeans_data_generation.py")
LOG_ROOT     = os.path.join(BASE_DIR, "tower_logs")

# ── scenario definitions ───────────────────────────────────────────────────────
# Each entry is a dict that will be MERGED into config.json before the run.
# Only the keys listed here are changed; everything else stays from base config.
SCENARIOS = [
    {
        # ── Scenario 1: Light Traffic ─────────────────────────────────────────
        # Few trucks → low load, low stress, towers last a long time.
        # Good for "normal operation" baseline in the training dataset.
        "SCENARIO_ID":   1,
        "SCENARIO_NAME": "light_traffic",
        "NUM_TRUCKS":    4,
        "NUM_TOWERS":    3,
        "SPEED_TRUCK":   8.0,
        "TIME_MULTIPLIER": 1.0,
        "STRESS_FAIL_THRESHOLD": 0.85,
        "CSV_OUTPUT_DIR": "tower_logs/scenario_1_light_traffic",
        # ── Phase 7: mild randomness (representative of normal ops) ──────────
        "RANDOMNESS_SEED":        101,
        "TRUCK_SPEED_SIGMA":      0.6,     # ±7.5% of 8.0
        "BATT_AH_SIGMA_PCT":      0.03,    # ±3% battery capacity
        "TX_POWER_JITTER_PCT":    0.03,    # ±3% TX noise
        "TRUCK_ARRIVAL_JITTER_S": 5.0,
    },
    {
        # ── Scenario 2: Heavy Traffic ─────────────────────────────────────────
        # Many trucks → high load, higher stress, faster battery drain.
        # Good for stress / cascading-failure examples.
        "SCENARIO_ID":   2,
        "SCENARIO_NAME": "heavy_traffic",
        "NUM_TRUCKS":    14,
        "NUM_TOWERS":    3,
        "SPEED_TRUCK":   12.0,
        "TIME_MULTIPLIER": 1.5,
        "STRESS_FAIL_THRESHOLD": 0.85,
        "CSV_OUTPUT_DIR": "tower_logs/scenario_2_heavy_traffic",
        # ── Phase 7: medium randomness (busy, varied fleet) ──────────────────
        "RANDOMNESS_SEED":        202,
        "TRUCK_SPEED_SIGMA":      1.5,     # ±12.5% of 12.0
        "BATT_AH_SIGMA_PCT":      0.05,    # ±5% battery capacity
        "TX_POWER_JITTER_PCT":    0.05,    # ±5% TX noise
        "TRUCK_ARRIVAL_JITTER_S": 15.0,
    },
    {
        # ── Scenario 3: Tower Failure Event ──────────────────────────────────
        # Low stress threshold so towers fail faster — generates lots of
        # FAILED rows, reconnection events, and cascading patterns.
        "SCENARIO_ID":   3,
        "SCENARIO_NAME": "tower_failure",
        "NUM_TRUCKS":    8,
        "NUM_TOWERS":    3,
        "SPEED_TRUCK":   10.0,
        "TIME_MULTIPLIER": 2.0,
        "STRESS_FAIL_THRESHOLD": 0.10,   # very aggressive — triggers fast
        "CSV_OUTPUT_DIR": "tower_logs/scenario_3_tower_failure",
        # ── Phase 7: higher jitter to reflect degraded hardware ───────────────
        "RANDOMNESS_SEED":        303,
        "TRUCK_SPEED_SIGMA":      1.2,
        "BATT_AH_SIGMA_PCT":      0.08,    # ±8% — some batteries already aged
        "TX_POWER_JITTER_PCT":    0.10,    # ±10% TX noise (degraded antennas)
        "TRUCK_ARRIVAL_JITTER_S": 10.0,
    },
    {
        # ── Scenario 4: Battery Degradation ──────────────────────────────────
        # Reduced battery capacity (BATTERY_SCALE_FACTOR increases effective
        # drain so towers deplete much faster), medium traffic.
        "SCENARIO_ID":   4,
        "SCENARIO_NAME": "battery_degradation",
        "NUM_TRUCKS":    6,
        "NUM_TOWERS":    3,
        "SPEED_TRUCK":   10.0,
        "TIME_MULTIPLIER": 1.0,
        "BATTERY_SCALE_FACTOR": 50.0,    # 5× faster drain than default (10)
        "STRESS_FAIL_THRESHOLD": 0.85,
        "CSV_OUTPUT_DIR": "tower_logs/scenario_4_battery_degradation",
        # ── Phase 7: high battery variance (aged / mismatched cells) ─────────
        "RANDOMNESS_SEED":        404,
        "TRUCK_SPEED_SIGMA":      0.8,
        "BATT_AH_SIGMA_PCT":      0.12,    # ±12% — widely varying battery health
        "TX_POWER_JITTER_PCT":    0.04,
        "TRUCK_ARRIVAL_JITTER_S": 8.0,
    },
    {
        # ── Scenario 5: Progressive Network Load ─────────────────────────────
        # Normal battery, very high truck count, higher speed → network
        # becomes progressively more loaded as time passes (trucks spread out).
        "SCENARIO_ID":   5,
        "SCENARIO_NAME": "progressive_load",
        "NUM_TRUCKS":    20,
        "NUM_TOWERS":    3,
        "SPEED_TRUCK":   15.0,
        "TIME_MULTIPLIER": 1.2,
        "STRESS_FAIL_THRESHOLD": 0.75,   # slightly lower to catch overload
        "CSV_OUTPUT_DIR": "tower_logs/scenario_5_progressive_load",
        # ── Phase 7: wide speed distribution (mixed truck types) ──────────────
        "RANDOMNESS_SEED":        505,
        "TRUCK_SPEED_SIGMA":      3.0,     # large spread — slow loaders + fast haulers
        "BATT_AH_SIGMA_PCT":      0.05,
        "TX_POWER_JITTER_PCT":    0.06,
        "TRUCK_ARRIVAL_JITTER_S": 20.0,   # trucks stagger more at shift start
    },
]


# ── helpers ────────────────────────────────────────────────────────────────────

def load_json(path):
    with open(path, "r") as f:
        return json.load(f)


def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def build_scenario_config(base_cfg, scenario_overrides):
    """Merge scenario overrides into a copy of base_cfg."""
    merged = dict(base_cfg)
    merged.update(scenario_overrides)
    return merged
def post_process_scenario_csv(csv_path):
    if not os.path.exists(csv_path):
        return
    try:
        with open(csv_path, "r", newline="", encoding="utf-8") as fh:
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

        with open(csv_path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
    except Exception as e:
        print(f"  [runner] [WARN] Post-processing labels failed for {csv_path}: {e}")


STARTUP_GRACE_S = 120   # max seconds to wait for pygame to open & start writing

def run_scenario(scenario, duration_s, python_exe):
    sid  = scenario["SCENARIO_ID"]
    name = scenario["SCENARIO_NAME"]
    out_dir = os.path.join(BASE_DIR, scenario["CSV_OUTPUT_DIR"])
    os.makedirs(out_dir, exist_ok=True)

    print(f"\n{'='*68}")
    print(f"  SCENARIO {sid}: {name.upper()}")
    print(f"  Duration : {duration_s}s of data  |  Output : {scenario['CSV_OUTPUT_DIR']}")
    print(f"{'='*68}")

    # Load base config and build scenario config
    base_cfg = load_json(CONFIG_BACKUP)
    sc_cfg   = build_scenario_config(base_cfg, scenario)
    save_json(CONFIG_FILE, sc_cfg)

    # Launch simulator
    proc = subprocess.Popen(
        [python_exe, SIM_SCRIPT],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        cwd=BASE_DIR,
    )

    wall_start = time.time()

    def csv_ready():
        """Return True once at least one CSV file exists in out_dir."""
        return any(f.endswith(".csv") for f in os.listdir(out_dir))

    # ── Phase A: wait for pygame startup (until first CSV appears) ────────
    print(f"  [runner] Waiting for simulator to start writing CSVs "
          f"(up to {STARTUP_GRACE_S}s) ...")
    while not csv_ready():
        # drain stdout so the subprocess doesn't block
        try:
            line = proc.stdout.readline()
            if line:
                print("  [sim]", line.decode(errors="replace").rstrip())
        except Exception:
            pass
        if proc.poll() is not None:
            print(f"  [runner] Simulator exited during startup (code={proc.returncode})")
            return False
        if time.time() - wall_start > STARTUP_GRACE_S:
            print(f"  [runner] Startup grace period exceeded — killing.")
            proc.terminate()
            proc.wait(timeout=5)
            return False
        time.sleep(0.1)

    print(f"  [runner] First CSV appeared after "
          f"{time.time()-wall_start:.1f}s — collecting data for {duration_s}s ...")

    # ── Phase B: collect data for exactly duration_s seconds ──────────────
    data_start = time.time()
    try:
        while time.time() - data_start < duration_s:
            line = proc.stdout.readline()
            if line:
                print("  [sim]", line.decode(errors="replace").rstrip())
            if proc.poll() is not None:
                print(f"  [runner] Simulator exited early (code={proc.returncode})")
                break
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

    # --- Phase 9: Post-process ML labels ---
    print(f"  [runner] Post-processing ML labels for CSV files in {out_dir} ...")
    for cf in os.listdir(out_dir):
        if cf.endswith(".csv"):
            post_process_scenario_csv(os.path.join(out_dir, cf))

    elapsed = time.time() - wall_start
    print(f"\n  [runner] Scenario {sid} finished  (wall={elapsed:.1f}s)")

    # Count CSVs generated
    csv_files = [f for f in os.listdir(out_dir) if f.endswith(".csv")]
    print(f"  [runner] CSV files in {out_dir}: {len(csv_files)}")
    for cf in sorted(csv_files):
        fpath = os.path.join(out_dir, cf)
        with open(fpath, "r") as fh:
            rows = sum(1 for _ in fh) - 1   # exclude header
        print(f"           {cf}  ({rows} data rows)")

    return len(csv_files) > 0


# ── main ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Phase 6 Scenario Runner")
    parser.add_argument("--scenario", type=int, default=0,
                        help="Run only this scenario (1-5). Default: run all.")
    parser.add_argument("--duration", type=int, default=60,
                        help="Simulation seconds per scenario. Default: 60.")
    parser.add_argument("--list", action="store_true",
                        help="List scenarios and exit.")
    args = parser.parse_args()

    if args.list:
        print("\nAvailable Scenarios:")
        for s in SCENARIOS:
            print(f"  {s['SCENARIO_ID']}. {s['SCENARIO_NAME']}")
            for k, v in s.items():
                if k not in ("SCENARIO_ID", "SCENARIO_NAME", "CSV_OUTPUT_DIR"):
                    print(f"       {k} = {v}")
        return

    # Backup original config ONCE
    if not os.path.exists(CONFIG_BACKUP):
        shutil.copy2(CONFIG_FILE, CONFIG_BACKUP)
        print(f"[runner] Backed up config -> {CONFIG_BACKUP}")
    else:
        print(f"[runner] Using existing backup: {CONFIG_BACKUP}")

    python_exe = sys.executable

    to_run = SCENARIOS if args.scenario == 0 \
             else [s for s in SCENARIOS if s["SCENARIO_ID"] == args.scenario]

    if not to_run:
        print(f"[runner] ERROR: scenario {args.scenario} not found (valid: 1-5)")
        sys.exit(1)

    results = {}
    for scenario in to_run:
        ok = run_scenario(scenario, args.duration, python_exe)
        results[scenario["SCENARIO_ID"]] = ok

    # Restore original config
    shutil.copy2(CONFIG_BACKUP, CONFIG_FILE)
    print(f"\n[runner] Original config restored.")

    # Summary
    print(f"\n{'='*68}")
    print("  SCENARIO RUNNER SUMMARY")
    print(f"{'='*68}")
    all_ok = True
    for sid, ok in results.items():
        status = "[OK]" if ok else "[WARN - no CSV generated]"
        print(f"  Scenario {sid}: {status}")
        if not ok:
            all_ok = False

    print(f"\n  Dataset written to: {LOG_ROOT}/")
    print(f"  To merge all scenarios into one CSV, run:")
    print(f"    python merge_scenarios.py")
    print(f"{'='*68}\n")
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
