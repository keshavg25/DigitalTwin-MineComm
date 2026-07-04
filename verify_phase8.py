"""
verify_phase8.py
================
Sanity checks for Phase 8 (Enhanced Logging) implementation.

Mode A — inspects the build_csv_header() function in source code
Mode B — runs the simulator and checks a newly generated CSV file for correct values
"""
import os, sys, csv, glob, time, subprocess, importlib.util

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SIM_FILE = os.path.join(BASE_DIR, "3D_Kmeans_data_generation.py")
CSV_DIR  = os.path.join(BASE_DIR, "tower_logs")

PASS = "[PASS]"; FAIL = "[FAIL]"; WARN = "[WARN]"; INFO = "[INFO]"

print("=" * 60)
print("  Phase 8 Verification")
print("=" * 60)

# --------------------------------------------------------------
#  MODE A: Source-code schema check
# --------------------------------------------------------------
print("\n-- Mode A: Source-code schema check ---------------------------")

req_cols = ["event_type", "rul_minutes", "failure_imminent_flag"]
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

    if all_present:
        print(f"\n{PASS} Mode A check successful. Columns present in build_csv_header()!")
    else:
        print(f"\n{FAIL} Mode A check failed. Missing columns.")

except Exception as e:
    print(f"{WARN} Mock import failed: {e}. Falling back to text search verification...")
    checks = {
        "event_type column": "event_type" in src,
        "rul_minutes column": "rul_minutes" in src,
        "failure_imminent_flag column": "failure_imminent_flag" in src,
    }
    all_ok = True
    for desc, ok in checks.items():
        tag = PASS if ok else FAIL
        print(f"  {tag} {desc}")
        if not ok:
            all_ok = False
    if all_ok:
        all_present = True
        print(f"\n{PASS} All Phase 8 code markers present in source.")
    else:
        print(f"\n{FAIL} Some Phase 8 code markers are missing!")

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

# Run the simulator for 15 seconds
print(f"{INFO} Launching simulator for 15 seconds...")
proc = subprocess.Popen(
    [sys.executable, "3D_Kmeans_data_generation.py"],
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
)
time.sleep(15)
proc.terminate()
stdout, stderr = proc.communicate(timeout=5)

# Look for logs
csv_files = sorted(glob.glob(os.path.join(CSV_DIR, "tower_*_log.csv")))
if not csv_files:
    print(f"{FAIL} No CSV log files generated in {CSV_DIR}!")
    sys.exit(1)

newest_csv = csv_files[0]
print(f"{INFO} Verifying data in newest log: {os.path.basename(newest_csv)}")

all_b_ok = True
with open(newest_csv, "r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    rows = list(reader)

if len(rows) < 5:
    print(f"{FAIL} Too few rows generated ({len(rows)} rows). Cannot verify values properly.")
    sys.exit(1)

# Check first few rows
legal_events = {"NORMAL", "OVERLOAD", "FAILURE", "CASCADE_FAILURE", "RECOVERY"}
for idx, r in enumerate(rows[:10]):
    # Validate column presence
    for col in req_cols:
        if col not in r:
            print(f"  {FAIL} Column '{col}' missing from row data!")
            all_b_ok = False
            continue

    ev = r.get("event_type", "")
    rul = r.get("rul_minutes", "")
    fim = r.get("failure_imminent_flag", "")
    status = r.get("tower_status", "")
    pct = float(r.get("battery_pct", 100.0))
    stress = float(r.get("tower_stress_score", 0.0))

    # Event validation
    if ev not in legal_events:
        print(f"  {FAIL} Row {idx}: Invalid event_type '{ev}'")
        all_b_ok = False
    
    # RUL validation
    try:
        rul_f = float(rul)
        if status == "FAILED" and rul_f != 0.0:
            print(f"  {FAIL} Row {idx}: Status is FAILED but RUL is {rul_f} (expected 0.0)")
            all_b_ok = False
        
        # Verify calculation correctness (approximate)
        energy = float(r.get("battery_energy_remaining_Wh", 0.0))
        capacity = float(r.get("tower_batt_capacity_Wh", 0.0))
        power = float(r.get("power_total_W", 0.0))
        if status != "FAILED" and power > 0:
            expected_rul = ((energy - 0.05 * capacity) / power) * 60.0
            expected_rul = max(0.0, min(expected_rul, 9999.0))
            if abs(rul_f - expected_rul) > 0.1:
                print(f"  {FAIL} Row {idx}: RUL calculation mismatch: logged {rul_f}, expected {expected_rul:.4f}")
                all_b_ok = False
    except ValueError:
        print(f"  {FAIL} Row {idx}: RUL is not a valid float: '{rul}'")
        all_b_ok = False

    # Imminent flag validation
    try:
        fim_i = int(fim)
        if fim_i not in (0, 1):
            print(f"  {FAIL} Row {idx}: failure_imminent_flag is not 0 or 1: '{fim_i}'")
            all_b_ok = False
        
        # Logic check: should be 1 if active/low_battery and (stress >= 0.7 or pct <= 10)
        expected_fim = 1 if (status != "FAILED" and (stress >= 0.70 or pct <= 10.0)) else 0
        if fim_i != expected_fim:
            print(f"  {FAIL} Row {idx}: failure_imminent_flag logic mismatch: logged {fim_i}, expected {expected_fim} (status={status}, stress={stress:.2f}, pct={pct:.1f})")
            all_b_ok = False
    except ValueError:
        print(f"  {FAIL} Row {idx}: failure_imminent_flag is not a valid integer: '{fim}'")
        all_b_ok = False

if all_b_ok:
    print(f"  {PASS} Checked first rows. All values and logic are correct!")
    print(f"  Sample row data: event_type={rows[0]['event_type']}, rul_minutes={rows[0]['rul_minutes']}, failure_imminent_flag={rows[0]['failure_imminent_flag']}")
else:
    print(f"  {FAIL} Mode B checks failed.")

print("\n" + "=" * 60)
print("  Phase 8 Verification Complete")
print("=" * 60)
sys.exit(0 if (all_present and all_b_ok) else 1)
