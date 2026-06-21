import csv

csv_file = 'tower_logs/tower_0_log.csv'
with open(csv_file, 'r') as f:
    reader = csv.DictReader(f)
    if reader.fieldnames:
        print(f"CSV columns: {len(reader.fieldnames)}")
        if 'tower_stress_score' in reader.fieldnames:
            print("✓ tower_stress_score column present")
            # Get sample values
            rows = list(reader)
            if rows:
                print(f"Sample values (last 5):")
                for row in rows[-5:]:
                    time_s = row.get('timestamp_s', '?')
                    stress = row.get('tower_stress_score', '?')
                    print(f"  t={time_s}s -> stress={stress}")
        else:
            print("✗ tower_stress_score column MISSING")
            print("Available columns:", reader.fieldnames[-5:])
