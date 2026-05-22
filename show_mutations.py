#!/usr/bin/env python3
"""
show_mutations.py
Joined lineage and metrics view from `evolution_branches` + `mutation_metrics`.

Usage:
  python show_mutations.py --last 20
  python show_mutations.py --csv > mutation_lineage.csv
  python show_mutations.py --accepted-only --last 50
"""

import argparse
import csv
import sqlite3
import sys
from pathlib import Path

DB = Path(__file__).resolve().parent / "living_field_state.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def fetch_joined_rows(limit: int | None = None, accepted_only: bool = False) -> list[sqlite3.Row]:
    where = "WHERE e.accepted = 1" if accepted_only else ""
    q = f"""
        SELECT
            e.id AS branch_row_id,
            e.mutation_id,
            e.timestamp AS branch_timestamp,
            e.branch_name,
            e.parent_version,
            e.candidate_version,
            e.accepted,
            e.score,
            e.failure_type,
            m.id AS metric_row_id,
            m.timestamp AS metric_timestamp,
            m.semantic_ms,
            m.behavioral_ms,
            m.rollback_ms,
            m.total_latency_ms,
            m.regression_type
        FROM evolution_branches e
        LEFT JOIN mutation_metrics m
          ON m.mutation_id = e.mutation_id
        {where}
        ORDER BY e.id DESC
    """
    if limit and limit > 0:
        q += f" LIMIT {int(limit)}"

    with _connect() as conn:
        rows = conn.execute(q).fetchall()
    return rows


def print_table(rows: list[sqlite3.Row]) -> None:
    print(f"Rows: {len(rows)}")
    print(
        "branch_id | mutation_id | branch | parent -> candidate | accepted | score | semantic_ms | behavioral_ms | rollback_ms | regression/failure"
    )
    for r in rows:
        reg = r["regression_type"] or r["failure_type"] or "-"
        print(
            f"{r['branch_row_id']} | {r['mutation_id'] or '-'} | {r['branch_name']} | "
            f"{r['parent_version']} -> {r['candidate_version']} | {r['accepted']} | "
            f"{float(r['score'] or 0.0):.3f} | {float(r['semantic_ms'] or 0.0):.2f} | "
            f"{float(r['behavioral_ms'] or 0.0):.2f} | {float(r['rollback_ms'] or 0.0):.2f} | {reg}"
        )


def export_csv(rows: list[sqlite3.Row]) -> None:
    writer = csv.writer(sys.stdout)
    writer.writerow(
        [
            "branch_row_id",
            "mutation_id",
            "branch_timestamp",
            "branch_name",
            "parent_version",
            "candidate_version",
            "accepted",
            "score",
            "failure_type",
            "metric_row_id",
            "metric_timestamp",
            "semantic_ms",
            "behavioral_ms",
            "rollback_ms",
            "total_latency_ms",
            "regression_type",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r["branch_row_id"],
                r["mutation_id"],
                r["branch_timestamp"],
                r["branch_name"],
                r["parent_version"],
                r["candidate_version"],
                r["accepted"],
                r["score"],
                r["failure_type"],
                r["metric_row_id"],
                r["metric_timestamp"],
                r["semantic_ms"],
                r["behavioral_ms"],
                r["rollback_ms"],
                r["total_latency_ms"],
                r["regression_type"],
            ]
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Show joined branch lineage and mutation metrics")
    parser.add_argument("--last", type=int, default=20, help="Number of most recent branch rows to show")
    parser.add_argument("--accepted-only", action="store_true", help="Only include accepted branches")
    parser.add_argument("--csv", action="store_true", help="Write joined rows as CSV")
    args = parser.parse_args()

    rows = fetch_joined_rows(limit=args.last, accepted_only=args.accepted_only)
    if args.csv:
        export_csv(rows)
    else:
        print_table(rows)


if __name__ == "__main__":
    if not DB.exists():
        print("Database not found:", DB)
        raise SystemExit(1)
    main()
