"""
Check if simulation is running and generating data
"""

import subprocess
import time
import sys

print("Starting Phase 2 simulator with output capture...\n")

proc = subprocess.Popen(
    ['python', '3D_Kmeans_data_generation.py'],
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True,
    bufsize=1
)

# Collect output for 8 seconds
output_lines = []
try:
    for _ in range(80):  # 80 * 0.1 = 8 seconds
        try:
            line = proc.stdout.readline()
            if line:
                output_lines.append(line.strip())
                print(line.rstrip())
        except:
            pass
        time.sleep(0.1)
except KeyboardInterrupt:
    pass

# Terminate
proc.terminate()
stdout, stderr = proc.communicate(timeout=5)

print("\n" + "="*80)
print("ADDITIONAL OUTPUT:")
print("="*80)
if stdout:
    print("STDOUT:", stdout[:500])
if stderr:
    print("STDERR:", stderr[:500])

print("\n" + "="*80)
print(f"Simulation appears to {'have run' if output_lines else 'NOT have run'}")
print(f"Lines of output captured: {len(output_lines)}")
print("="*80)
