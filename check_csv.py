"""Quick check: Does tower_0_log.csv have reconnection_event column?"""
import os
import csv

csv_file = 'tower_logs/tower_0_log.csv'
if os.path.exists(csv_file):
    with open(csv_file, 'r') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames:
            print(f"CSV columns found: {len(reader.fieldnames)}")
            if 'reconnection_event' in reader.fieldnames:
                print("✓ reconnection_event column present")
            else:
                print("✗ reconnection_event column MISSING")
else:
    print("CSV file not yet created")
