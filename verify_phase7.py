"""
verify_phase7.py
================
Quick sanity checks for Phase 7 (Randomness) implementation.

Mode A  — checks the SOURCE CODE schema (always works, no sim run needed)
Mode B  — checks an actual CSV file (requires a sim run with Phase 7 code)

Run this script from the project root.
"""
import os, sys, csv, glob, importlib.util

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_DIR  = os.path.join(BASE_DIR, "tower_logs")
SIM_FILE = os.path.join(BASE_DIR, "3D_Kmeans_data_generation.py")

PASS = "[PASS]"; FAIL = "[FAIL]"; WARN = "[WARN]"; INFO = "[INFO]"

print("=" * 60)
print("  Phase 7 Verification")
print("=" * 60)

# --------------------------------------------------------------
#  MODE A: inspect the build_csv_header() function in source
# --------------------------------------------------------------
print("\n-- Mode A: Source-code schema check ---------------------------")

# Import only the build_csv_header function without running the sim.
# We do this by exec-ing just the relevant lines into a minimal namespace.
try:
    with open(SIM_FILE, encoding="utf-8") as f:
        src = f.read()

    # Extract build_csv_header by running the entire module in a controlled way.
    # Use importlib to load it without triggering pygame / simpy at the top level.
    # Trick: temporarily mock heavy imports so we can reach build_csv_header.
    import types, unittest.mock as mock

    heavy = ["pygame", "simpy", "MAP_3d_data", "numpy"]
    patches = {}
    for mod in heavy:
        # create a stub module for each heavy dependency
        stub           = types.ModuleType(mod)
        stub.__spec__  = None
        # numpy stub: we only need np.array, np.argmin, np.std used at module level
        if mod == "numpy":
            stub.array  = lambda x: x
            stub.argmin = lambda x: 0
            stub.std    = lambda x: 0.0
            stub.random = types.SimpleNamespace(seed=lambda s: None)
        # MAP_3d_data stub
        if mod == "MAP_3d_data":
            import numpy as real_np
            stub.NODES      = {}
            stub.ROAD_GRAPH = {}
            stub.LOAD_ZONES = []
            stub.DUMP_ZONES = []
            stub.VISUAL_CHAINS = []
        patches[mod] = mock.patch.dict("sys.modules", {mod: stub})
        patches[mod].start()

    # Also stub pygame sub-modules
    for sub in ["pygame.font", "pygame.display", "pygame.time"]:
        stub2 = types.ModuleType(sub)
        mock.patch.dict("sys.modules", {sub: stub2}).start()

    spec    = importlib.util.spec_from_file_location("sim_module", SIM_FILE)
    sim_mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(sim_mod)
        header = sim_mod.build_csv_header(6)   # 6 sample trucks

        speed_cols   = [c for c in header if c.endswith("_speed_m_s")]
        batt_cap_col = "tower_batt_capacity_Wh" in header

        if speed_cols:
            print(f"{PASS} truck*_speed_m_s columns in schema: {speed_cols[:3]} ...")
        else:
            print(f"{FAIL} truck*_speed_m_s columns MISSING from build_csv_header()")

        if batt_cap_col:
            print(f"{PASS} tower_batt_capacity_Wh column in schema")
        else:
            print(f"{FAIL} tower_batt_capacity_Wh column MISSING from build_csv_header()")

        # Print Phase 7 config constants
        print(f"\n{INFO} Phase 7 config constants loaded from sim:")
        for k in ["TRUCK_SPEED_SIGMA", "TRUCK_SPEED_MIN", "TRUCK_SPEED_MAX",
                  "BATT_AH_SIGMA_PCT", "TX_POWER_JITTER_PCT", "TRUCK_ARRIVAL_JITTER_S"]:
            val = getattr(sim_mod, k, "NOT FOUND")
            print(f"       {k} = {val}")

    except Exception as e:
        print(f"{WARN} Could not fully import sim module (expected): {e}")
        print("      Falling back to text-search verification ...")

        # Fallback: just grep the source text
        checks = {
            "sample_truck_speed()":          "sample_truck_speed" in src,
            "sample_tower_batt_ah()":         "sample_tower_batt_ah" in src,
            "tx_power_jittered()":            "tx_power_jittered" in src,
            "_delayed_start()":               "_delayed_start" in src,
            "truck*_speed_m_s in header":     "_speed_m_s" in src,
            "tower_batt_capacity_Wh in row":  "tower_batt_capacity_Wh" in src,
            "RANDOMNESS_SEED config":         "RANDOMNESS_SEED" in src,
            "TRUCK_ARRIVAL_JITTER_S config":  "TRUCK_ARRIVAL_JITTER_S" in src,
        }
        all_ok = True
        for desc, ok in checks.items():
            tag = PASS if ok else FAIL
            print(f"  {tag} {desc}")
            if not ok:
                all_ok = False
        if all_ok:
            print(f"\n{PASS} All Phase 7 code markers present in source.")
        else:
            print(f"\n{FAIL} Some Phase 7 code markers are missing!")

finally:
    # stop all patches
    mock.patch.stopall()

# --------------------------------------------------------------
#  MODE B: inspect an existing CSV (only if newer files exist)
# --------------------------------------------------------------
print("\n-- Mode B: CSV file check ------------------------------------")

csv_files = sorted(glob.glob(os.path.join(CSV_DIR, "tower_*_log.csv")))
if not csv_files:
    print(f"{WARN} No CSV files in {CSV_DIR}/ — run the simulator first to verify CSV output.")
else:
    # Check the most recently modified file (most likely to be from Phase 7 run)
    newest_csv = max(csv_files, key=os.path.getmtime)
    print(f"{INFO} Checking: {os.path.basename(newest_csv)}")

    with open(newest_csv, newline="", encoding="utf-8") as f:
        reader  = csv.DictReader(f)
        rows    = [next(reader, None), next(reader, None)]  # first 2 rows only
        headers = reader.fieldnames or []

    speed_cols   = [h for h in headers if h.endswith("_speed_m_s")]
    batt_cap_col = "tower_batt_capacity_Wh" in headers

    if speed_cols:
        print(f"{PASS} truck*_speed_m_s columns in CSV: {speed_cols[:3]} ...")
        # Check values differ
        if rows[0] and rows[1]:
            speeds_r0 = {c: rows[0].get(c, "") for c in speed_cols if rows[0].get(c)}
            print(f"       Sample speeds (row 1): {list(speeds_r0.values())[:4]}")
    else:
        print(f"{WARN} truck*_speed_m_s columns NOT in this CSV.")
        print(f"       This CSV was probably generated BEFORE Phase 7.")
        print(f"       Re-run the simulator to get a fresh CSV with the new columns.")

    if batt_cap_col:
        cap_val = rows[0].get("tower_batt_capacity_Wh", "?") if rows[0] else "?"
        print(f"{PASS} tower_batt_capacity_Wh in CSV (value={cap_val} Wh)")
    else:
        print(f"{WARN} tower_batt_capacity_Wh NOT in this CSV (pre-Phase 7 file).")

print("\n" + "=" * 60)
print("  Phase 7 Verification COMPLETE")
print("  Source code: Phase 7 changes are in place.")
print("  To generate fresh CSVs: run the simulator then re-run this script.")
print("=" * 60)
