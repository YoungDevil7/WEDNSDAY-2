#!/usr/bin/env python3
"""
consistency_audit.py
Checks consistency between `evolution_branches` and `mutation_metrics` tables.
Produces a human-readable summary and writes `consistency_report.json`.

Exit code: 0 on pass (no inconsistencies), 2 on fail.
"""
import json
import sqlite3
from pathlib import Path
import sys

DB = Path(__file__).resolve().parent / "living_field_state.db"
REPORT = Path(__file__).resolve().parent / "consistency_report.json"


def _connect():
    return sqlite3.connect(DB)


def run_audit():
    if not DB.exists():
        print("Database not found:", DB)
        return {"ok": False, "error": "db_missing"}

    conn = _connect()
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Total rows
    total_branches = cur.execute("SELECT COUNT(*) FROM evolution_branches").fetchone()[0]
    total_metrics = cur.execute("SELECT COUNT(*) FROM mutation_metrics").fetchone()[0]

    # Branches with null or empty mutation_id
    branches_no_mid = cur.execute(
        "SELECT id, timestamp, branch_name, parent_version, candidate_version FROM evolution_branches WHERE mutation_id IS NULL OR mutation_id = '' ORDER BY id DESC LIMIT 50"
    ).fetchall()
    branches_no_mid_count = cur.execute(
        "SELECT COUNT(*) FROM evolution_branches WHERE mutation_id IS NULL OR mutation_id = ''"
    ).fetchone()[0]

    # Branches with missing metric row (mutation_id not present in mutation_metrics)
    branches_missing_metric = cur.execute(
        "SELECT e.id, e.mutation_id, e.branch_name, e.parent_version, e.candidate_version FROM evolution_branches e LEFT JOIN mutation_metrics m ON e.mutation_id = m.mutation_id WHERE (e.mutation_id IS NOT NULL AND e.mutation_id != '') AND m.id IS NULL ORDER BY e.id DESC LIMIT 100"
    ).fetchall()
    branches_missing_metric_count = cur.execute(
        "SELECT COUNT(*) FROM evolution_branches e LEFT JOIN mutation_metrics m ON e.mutation_id = m.mutation_id WHERE (e.mutation_id IS NOT NULL AND e.mutation_id != '') AND m.id IS NULL"
    ).fetchone()[0]

    # Metrics with missing branch
    metrics_orphan = cur.execute(
        "SELECT m.id, m.mutation_id, m.timestamp, m.semantic_ms, m.behavioral_ms, m.rollback_ms FROM mutation_metrics m LEFT JOIN evolution_branches e ON m.mutation_id = e.mutation_id WHERE (m.mutation_id IS NOT NULL AND m.mutation_id != '') AND e.id IS NULL ORDER BY m.id DESC LIMIT 100"
    ).fetchall()
    metrics_orphan_count = cur.execute(
        "SELECT COUNT(*) FROM mutation_metrics m LEFT JOIN evolution_branches e ON m.mutation_id = e.mutation_id WHERE (m.mutation_id IS NOT NULL AND m.mutation_id != '') AND e.id IS NULL"
    ).fetchone()[0]

    # Branches with multiple metric rows
    multi_metric = cur.execute(
        "SELECT mutation_id, COUNT(*) as cnt FROM mutation_metrics WHERE mutation_id IS NOT NULL GROUP BY mutation_id HAVING cnt > 1 ORDER BY cnt DESC LIMIT 50"
    ).fetchall()
    multi_metric_count = len(multi_metric)

    report = {
        "ok": True,
        "total_branches": total_branches,
        "total_metrics": total_metrics,
        "branches_no_mutation_id": {
            "count": branches_no_mid_count,
            "samples": [dict(r) for r in branches_no_mid],
        },
        "branches_missing_metric": {
            "count": branches_missing_metric_count,
            "samples": [dict(r) for r in branches_missing_metric],
        },
        "orphan_metrics": {
            "count": metrics_orphan_count,
            "samples": [dict(r) for r in metrics_orphan],
        },
        "multi_metric_mutation_ids": {
            "count": multi_metric_count,
            "samples": [dict(r) for r in multi_metric],
        },
    }

    # Determine pass/fail
    inconsistencies = 0
    if branches_no_mid_count > 0:
        inconsistencies += branches_no_mid_count
    if branches_missing_metric_count > 0:
        inconsistencies += branches_missing_metric_count
    if metrics_orphan_count > 0:
        inconsistencies += metrics_orphan_count
    if multi_metric_count > 0:
        inconsistencies += multi_metric_count

    report["ok"] = inconsistencies == 0
    report["inconsistency_count"] = inconsistencies

    with open(REPORT, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)

    conn.close()
    return report


if __name__ == "__main__":
    rep = run_audit()
    # Print concise human readable summary
    print("WEDNESDAY CONSISTENCY AUDIT")
    if not rep or not rep.get("ok"):
        print("STATUS: FAIL")
    else:
        print("STATUS: PASS")
    print(f"Total branches: {rep.get('total_branches')}")
    print(f"Total metrics rows: {rep.get('total_metrics')}")
    print(f"Branches missing mutation_id: {rep.get('branches_no_mutation_id', {}).get('count')}")
    print(f"Branches missing metric row: {rep.get('branches_missing_metric', {}).get('count')}")
    print(f"Orphan metric rows: {rep.get('orphan_metrics', {}).get('count')}")
    print(f"Multi-metric mutation_ids: {rep.get('multi_metric_mutation_ids', {}).get('count')}")
    print('\nReport written to:', REPORT)

    if rep.get('ok'):
        sys.exit(0)
    else:
        sys.exit(2)
