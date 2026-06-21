"""
Detailed Phase 2 Verification - Shows what simulator is doing
"""

import subprocess
import time
import os
import csv

print("\n" + "="*80)
print("PHASE 2 DETAILED VERIFICATION")
print("="*80)

# Clear old logs
if os.path.exists('tower_logs'):
    import shutil
    shutil.rmtree('tower_logs')
    os.makedirs('tower_logs')

print("\n[1/3] Running simulator (capturing output)...")
print("-" * 80)

proc = subprocess.Popen(
    ['python', '3D_Kmeans_data_generation.py'],
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True
)

# Run for 8 seconds
time.sleep(8)

# Terminate
proc.terminate()
stdout, stderr = proc.communicate()

print("STDOUT:")
print(stdout[:1000] if stdout else "[none]")
print("\nSTDERR:")
print(stderr[:1000] if stderr else "[none]")

print("\n" + "-" * 80)
print("[2/3] Checking CSV files...")

csv_file = 'tower_logs/tower_0_log.csv'
if os.path.exists(csv_file):
    file_size = os.path.getsize(csv_file)
    with open(csv_file, 'r') as f:
        lines = f.readlines()
    print(f"✓ File exists: {file_size} bytes, {len(lines)} lines")
    
    if len(lines) > 1:
        print("✓ Data rows found!")
        with open(csv_file, 'r') as f:
            reader = csv.DictReader(f)
            for i, row in enumerate(reader):
                if i < 3:
                    print(f"  Row {i+1}: t={row['timestamp_s']}s, "
                          f"batt={row['battery_pct']}%, "
                          f"status={row['tower_status']}, "
                          f"trucks={row['connected_truck_count']}")
                else:
                    break
    else:
        print("✗ Only header row, no data written")
else:
    print("✗ CSV file not found")

print("\n" + "-" * 80)
print("[3/3] Summary")
print("="*80)

if os.path.exists(csv_file) and len(lines) > 1:
    print("✓ Phase 2 SUCCESSFUL - Tower state tracking works!")
else:
    print("✗ Phase 2 INCOMPLETE - CSV not being written")
    print("\nDiagnosis:")
    print("  - Simulator starts but main loop may not be running")
    print("  - Pygame window might be blocking execution")
    print("  - Solution: Add --headless flag to skip graphics")

print("="*80 + "\n")
