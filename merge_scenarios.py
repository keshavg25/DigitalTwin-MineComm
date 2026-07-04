#!/usr/bin/env python
"""
merge_scenarios.py  –  Phase 6 utility
========================================
Merges all per-scenario CSVs into one flat training dataset.

Usage:
    python merge_scenarios.py
    python merge_scenarios.py --out my_dataset.csv

Output columns are identical to the simulator output (scenario_id and
scenario_name are the first two columns so you can filter easily).
"""

import argparse
import csv
import os
import sys

BASE_DIR  = os.path.dirname(os.path.abspath(__file__))
LOG_ROOT  = os.path.join(BASE_DIR, "tower_logs")
OUT_FILE  = os.path.join(BASE_DIR, "training_dataset.csv")


def find_csv_files(root):
    """Walk root and return all .csv files, sorted by scenario folder."""
    found = []
    for dirpath, _, filenames in os.walk(root):
        for fname in sorted(filenames):
            if fname.endswith(".csv"):
                found.append(os.path.join(dirpath, fname))
    return sorted(found)


def merge(csv_files, out_path):
    header_written = False
    total_rows = 0

    with open(out_path, "w", newline="", encoding="utf-8") as out_f:
        writer = None

        for fpath in csv_files:
            rel = os.path.relpath(fpath, BASE_DIR)
            with open(fpath, "r", encoding="utf-8", errors="replace") as in_f:
                reader = csv.DictReader(in_f)
                rows = list(reader)

            if not rows:
                print(f"  [skip] {rel}  (empty)")
                continue

            if not header_written:
                writer = csv.DictWriter(out_f, fieldnames=reader.fieldnames,
                                        extrasaction="ignore")
                writer.writeheader()
                header_written = True

            writer.writerows(rows)
            total_rows += len(rows)
            print(f"  [add]  {rel:55s}  {len(rows):>6} rows")

    return total_rows


def main():
    parser = argparse.ArgumentParser(description="Merge scenario CSVs")
    parser.add_argument("--out", default=OUT_FILE,
                        help=f"Output CSV path (default: {OUT_FILE})")
    parser.add_argument("--root", default=LOG_ROOT,
                        help=f"Folder to scan (default: {LOG_ROOT})")
    args = parser.parse_args()

    print(f"\n[merge] Scanning: {args.root}")
    csv_files = find_csv_files(args.root)

    if not csv_files:
        print("[merge] No CSV files found. Run scenario_runner.py first.")
        sys.exit(1)

    print(f"[merge] Found {len(csv_files)} CSV file(s)\n")
    total = merge(csv_files, args.out)

    size_kb = os.path.getsize(args.out) / 1024
    print(f"\n[merge] Done.")
    print(f"        Rows   : {total:,}")
    print(f"        Output : {args.out}")
    print(f"        Size   : {size_kb:.1f} KB\n")


if __name__ == "__main__":
    main()
