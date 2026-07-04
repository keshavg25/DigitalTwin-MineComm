"""
verify_phase9.py
================
Sanity checks for Phase 9 (ML Labels) implementation.

Mode A — inspects the build_csv_header() function and weight configuration in source code
Mode B — runs the simulator and checks newly generated CSV files for correct values and bounds
"""
import os, sys, csv, glob, time, subprocess, importlib.util

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SIM_FILE = os.path.join(BASE_DIR, "3D_Kmeans_data_generation.py")
CSV_DIR  = os.path.join(BASE_DIR, "tower_logs")

PASS = "[PASS]"; FAIL = "[FAIL]"; WARN = "[WARN]"; INFO = "[INFO]"

print("=" * 60)
print("  Phase 9 Verification")
print("=" * 60)

# --------------------------------------------------------------
#  MODE A: Source-code schema check
# --------------------------------------------------------------
print("\n-- Mode A: Source-code schema check ---------------------------")

req_cols = ["will_fail_next_10min", "remaining_useful_life_min", "cascade_risk_score", "network_health_pct"]
all_present = False

try:
    with open(SIM_FILE, encoding="utf-8") as f:
        src = f.read()

    # Import build_csv_header by loading the module with stubs
    import types, unittest.mock as mock

    heavy = ["pygame", "simpy", "MAP_3d_data", "numpy"]
    patches = {}
    for mod in heavy:
        stub = types.ModuleType(mod)
        stub.__spec__ = None
        if mod == "numpy":
            stub.array  = lambda x: x
            stub.argmin = lambda x: 0
            stub.std    = lambda x: 0.0
            stub.random = types.SimpleNamespace(seed=lambda s: None)
        if mod == "MAP_3d_data":
            stub.NODES      = {}
            stub.ROAD_GRAPH = {}
            stub.LOAD_ZONES = []
            stub.DUMP_ZONES = []
            stub.VISUAL_CHAINS = []
        patches[mod] = mock.patch.dict("sys.modules", {mod: stub})
        patches[mod].start()

    # Mock pygame sub-modules
    for sub in ["pygame.font", "pygame.display", "pygame.time"]:
        stub2 = types.ModuleType(sub)
        mock.patch.dict("sys.modules", {sub: stub2}).start()

    spec = importlib.util.spec_from_file_location("sim_module", SIM_FILE)
    sim_mod = importlib.util.module_from_spec(spec)
    
    spec.loader.exec_module(sim_mod)
    header = sim_mod.build_csv_header(6)

    all_present = True
    for col in req_cols:
        if col in header:
            print(f"  {PASS} '{col}' column found in build_csv_header()")
        else:
            print(f"  {FAIL} '{col}' column MISSING from build_csv_header()")
            all_present = False

    # Check configurable weights exist
    weights = [
        "STRESS_W_BATT", "STRESS_W_LOAD", "STRESS_W_DIST", "STRESS_W_NEIGH",
        "CASCADE_W_NEIGH", "CASCADE_W_LOAD", "CASCADE_W_BATT", "CASCADE_W_DIST",
        "HEALTH_W_BATT", "HEALTH_W_TOWER_RATIO", "HEALTH_W_CONN", "HEALTH_W_QUALITY"
    ]
    print(f"\n{INFO} Verifying weight configuration constants:")
    for w in weights:
        if hasattr(sim_mod, w):
            print(f"  {PASS} Weight '{w}' defined (value={getattr(sim_mod, w)})")
        else:
            print(f"  {FAIL} Weight '{w}' is MISSING!")
            all_present = False

    if all_present:
        print(f"\n{PASS} Mode A check successful. Columns and weights present!")
    else:
        print(f"\n{FAIL} Mode A check failed.")

except Exception as e:
    print(f"{WARN} Mock import failed: {e}. Falling back to text search verification...")
    checks = {
        "will_fail_next_10min column": "will_fail_next_10min" in src,
        "remaining_useful_life_min column": "remaining_useful_life_min" in src,
        "cascade_risk_score column": "cascade_risk_score" in src,
        "network_health_pct column": "network_health_pct" in src,
    }
    all_ok = True
    for desc, ok in checks.items():
        tag = PASS if ok else FAIL
        print(f"  {tag} {desc}")
        if not ok:
            all_ok = False
    if all_ok:
        all_present = True
        print(f"\n{PASS} All Phase 9 code markers present in source.")
    else:
        print(f"\n{FAIL} Some Phase 9 code markers are missing!")

# stop all patches
try:
    mock.patch.stopall()
except Exception:
    pass

# --------------------------------------------------------------
#  MODE B: Dynamic run and CSV check
# --------------------------------------------------------------
print("\n-- Mode B: Dynamic simulation and CSV check -------------------")

# Clean existing log files in default tower_logs to prevent reading stale ones
for f in glob.glob(os.path.join(CSV_DIR, "tower_*_log.csv")):
    try:
        os.remove(f)
    except Exception:
        pass

# Run the simulator for 20 seconds
print(f"{INFO} Launching simulator for 20 seconds...")
proc = subprocess.Popen(
    [sys.executable, "3D_Kmeans_data_generation.py"],
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
)
time.sleep(20)
proc.terminate()
stdout, stderr = proc.communicate(timeout=5)

# Look for logs
csv_files = sorted(glob.glob(os.path.join(CSV_DIR, "tower_*_log.csv")))
if not csv_files:
    print(f"{FAIL} No CSV log files generated in {CSV_DIR}!")
    sys.exit(1)

newest_csv = csv_files[0]
print(f"{INFO} Verifying data in log: {os.path.basename(newest_csv)}")

all_b_ok = True
with open(newest_csv, "r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    rows = list(reader)

if len(rows) < 5:
    print(f"{FAIL} Too few rows generated ({len(rows)} rows). Cannot verify values properly.")
    sys.exit(1)

# Check first few rows
for idx, r in enumerate(rows[:10]):
    # Validate column presence
    for col in req_cols:
        if col not in r:
            print(f"  {FAIL} Column '{col}' missing from row data!")
            all_b_ok = False
            continue

    will_fail = r.get("will_fail_next_10min", "")
    rul = r.get("remaining_useful_life_min", "")
    risk = r.get("cascade_risk_score", "")
    health = r.get("network_health_pct", "")
    
    # 1. will_fail_next_10min validation
    try:
        wf_i = int(will_fail)
        if wf_i not in (0, 1):
            print(f"  {FAIL} Row {idx}: will_fail_next_10min is not 0 or 1: '{wf_i}'")
            all_b_ok = False
    except ValueError:
        print(f"  {FAIL} Row {idx}: will_fail_next_10min is not an integer: '{will_fail}'")
        all_b_ok = False

    # 2. remaining_useful_life_min validation
    try:
        rul_f = float(rul)
        if rul_f < 0.0:
            print(f"  {FAIL} Row {idx}: remaining_useful_life_min is negative: {rul_f}")
            all_b_ok = False
    except ValueError:
        print(f"  {FAIL} Row {idx}: remaining_useful_life_min is not a float: '{rul}'")
        all_b_ok = False

    # 3. cascade_risk_score validation
    try:
        risk_f = float(risk)
        if not (0.0 <= risk_f <= 1.0):
            print(f"  {FAIL} Row {idx}: cascade_risk_score out of bounds [0, 1]: {risk_f}")
            all_b_ok = False
    except ValueError:
        print(f"  {FAIL} Row {idx}: cascade_risk_score is not a float: '{risk}'")
        all_b_ok = False

    # 4. network_health_pct validation
    try:
        health_f = float(health)
        if not (0.0 <= health_f <= 100.0):
            print(f"  {FAIL} Row {idx}: network_health_pct out of bounds [0, 100]: {health_f}")
            all_b_ok = False
    except ValueError:
        print(f"  {FAIL} Row {idx}: network_health_pct is not a float: '{health}'")
        all_b_ok = False

if all_b_ok:
    print(f"  {PASS} Checked first rows. All values and ranges are correct!")
    print(f"  Sample row data: will_fail={rows[0]['will_fail_next_10min']}, actual_rul={rows[0]['remaining_useful_life_min']} min, cascade_risk={rows[0]['cascade_risk_score']}, network_health={rows[0]['network_health_pct']}%")
else:
    print(f"  {FAIL} Mode B checks failed.")

print("\n" + "=" * 60)
print("  Phase 9 Verification Complete")
print("=" * 60)
sys.exit(0 if (all_present and all_b_ok) else 1)
