#!/usr/bin/env python3
"""
batch_mutation_runs.py
Run `run_mutation_scenario.py` repeatedly until the mutation_metrics table reaches a target size.

This keeps the existing three-branch pipeline intact and accumulates realistic branch evaluations.

Usage:
  python batch_mutation_runs.py --target 400
  python batch_mutation_runs.py --target 400 --show-every 10
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path
import sqlite3

DB = Path(__file__).resolve().parent / "living_field_state.db"
RUNNER = Path(__file__).resolve().parent / "run_mutation_scenario.py"


def count_metrics() -> int:
    conn = sqlite3.connect(DB)
    try:
        return conn.execute("SELECT COUNT(*) FROM mutation_metrics").fetchone()[0]
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", type=int, default=400)
    parser.add_argument("--show-every", type=int, default=5)
    args = parser.parse_args()

    if not DB.exists():
        print("Database not found:", DB)
        return 1
    if not RUNNER.exists():
        print("Runner not found:", RUNNER)
        return 1

    start_count = count_metrics()
    print(f"Starting mutation_metrics rows: {start_count}")
    print(f"Target mutation_metrics rows: {args.target}")

    run_num = 0
    failures = 0
    while count_metrics() < args.target:
        run_num += 1
        t0 = time.perf_counter()
        proc = subprocess.run([sys.executable, str(RUNNER)], capture_output=True, text=True)
        elapsed = time.perf_counter() - t0
        if proc.returncode != 0:
            failures += 1
            print(f"Run {run_num} failed (rc={proc.returncode}) after {elapsed:.2f}s")
            if proc.stdout.strip():
                print(proc.stdout.strip().splitlines()[-5:])
            if proc.stderr.strip():
                print(proc.stderr.strip().splitlines()[-5:])
        else:
            if args.show_every and (run_num % args.show_every == 0 or count_metrics() >= args.target):
                current = count_metrics()
                print(f"Run {run_num} ok in {elapsed:.2f}s; metrics rows now {current}")

    final_count = count_metrics()
    print(f"Done. Final mutation_metrics rows: {final_count}")
    print(f"Total runs executed: {run_num}")
    print(f"Failed runs: {failures}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
