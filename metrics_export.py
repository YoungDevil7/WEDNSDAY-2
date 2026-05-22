#!/usr/bin/env python3
"""
metrics_export.py
CLI exporter for `mutation_metrics` in living_field_state.db

Usage:
  python metrics_export.py --csv > metrics.csv
  python metrics_export.py --summary
  python metrics_export.py --last 20
"""
import argparse
import csv
import sqlite3
import sys
from collections import Counter
from pathlib import Path

DB = Path(__file__).resolve().parent / "living_field_state.db"


def fetch_rows(limit=None):
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    q = "SELECT id, mutation_id, timestamp, semantic_ms, behavioral_ms, rollback_ms, total_latency_ms, accepted, regression_type, parent_version, candidate_version FROM mutation_metrics ORDER BY id DESC"
    if limit:
        q += f" LIMIT {int(limit)}"
    cur.execute(q)
    rows = cur.fetchall()
    conn.close()
    return rows


def export_csv(limit=None):
    rows = fetch_rows(limit)
    writer = csv.writer(sys.stdout)
    writer.writerow(["id","mutation_id","timestamp","semantic_ms","behavioral_ms","rollback_ms","total_latency_ms","accepted","regression_type","parent_version","candidate_version"])
    for r in rows:
        writer.writerow(r)


def summary():
    rows = fetch_rows()
    total = len(rows)
    accepted = sum(1 for r in rows if r[7])
    rejected = total - accepted
    rollback_activations = sum(1 for r in rows if r[5] and float(r[5]) > 0)
    semantic_vals = [float(r[3] or 0.0) for r in rows]
    behavioral_vals = [float(r[4] or 0.0) for r in rows]
    rollback_vals = [float(r[5] or 0.0) for r in rows]
    total_vals = [float(r[6] or 0.0) for r in rows]
    def avg(xs):
        return sum(xs)/len(xs) if xs else 0.0
    causes = Counter([r[8] or 'UNKNOWN' for r in rows])

    print("=== WEDNESDAY EVOLUTION METRICS ===\n")
    print(f"Total Mutations: {total}")
    print(f"Accepted: {accepted}")
    print(f"Rejected: {rejected}")
    print(f"Rollback Activations: {rollback_activations}\n")
    print(f"Average semantic_ms: {avg(semantic_vals):.3f}")
    print(f"Average behavioral_ms: {avg(behavioral_vals):.3f}")
    print(f"Average rollback_ms: {avg(rollback_vals):.3f}")
    print(f"Average total_latency_ms: {avg(total_vals):.3f}\n")
    print("Top Regression Causes:")
    for cause, count in causes.most_common(10):
        print(f"- {cause}: {count}")


def last(n):
    rows = fetch_rows(limit=n)
    print(f"Last {len(rows)} mutations:\n")
    for r in rows:
        print(f"ID:{r[0]} MID:{r[1]} ACC:{r[7]} TS:{r[2]} semantic:{r[3]} beh:{r[4]} rollback:{r[5]} total:{r[6]} cause:{r[8]} parent:{r[9]} cand:{r[10]}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--csv', action='store_true')
    p.add_argument('--summary', action='store_true')
    p.add_argument('--last', type=int, default=0)
    args = p.parse_args()
    if args.csv:
        export_csv(limit=args.last or None)
    elif args.summary:
        summary()
    elif args.last:
        last(args.last)
    else:
        p.print_help()

if __name__ == '__main__':
    if not DB.exists():
        print('Database not found:', DB)
        sys.exit(1)
    main()
