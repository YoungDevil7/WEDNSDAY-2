"""
Lightweight DB integrity checker for WEDNSDAY.
- Reports orphan `mutation_metrics` (no matching evolution_branches.mutation_id)
- Reports replay ledger entries with missing branches
- Falls back to reading `consistency_report.json` if DB is missing
"""
from pathlib import Path
import sqlite3
import json
import sys

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "living_field_state.db"
REPORT = ROOT / "consistency_report.json"


def run_against_db(db_path: Path) -> int:
    con = sqlite3.connect(db_path)
    cur = con.cursor()
    exit_code = 0

    # Gather mutation_ids from evolution_branches
    try:
        cur.execute("SELECT DISTINCT mutation_id FROM evolution_branches WHERE mutation_id IS NOT NULL")
        known = set(r[0] for r in cur.fetchall() if r[0])
    except Exception as e:
        print("ERROR reading evolution_branches:", e)
        return 2

    # Check mutation_metrics for orphan mutation_id
    try:
        cur.execute("SELECT id, mutation_id, timestamp, semantic_ms, behavioral_ms, rollback_ms FROM mutation_metrics ORDER BY id DESC LIMIT 5000")
        rows = cur.fetchall()
    except Exception as e:
        print("ERROR reading mutation_metrics:", e)
        return 3

    orphaned = [r for r in rows if r[1] and r[1] not in known]
    print(f"mutation_metrics checked: {len(rows)}, orphaned: {len(orphaned)}")
    if orphaned:
        exit_code = 1
        print("Sample orphan metrics (id, mutation_id, timestamp):")
        for r in orphaned[:10]:
            print(r[0], r[1], r[2])

    # Check replay ledger
    try:
        cur.execute("SELECT mutation_id FROM system_replay_ledger WHERE mutation_id IS NOT NULL")
        ledger_ids = set(r[0] for r in cur.fetchall() if r[0])
    except Exception as e:
        print("ERROR reading system_replay_ledger:", e)
        return 4

    missing_in_branches = [mid for mid in ledger_ids if mid not in known]
    print(f"replay_ledger entries: {len(ledger_ids)}, missing_in_branches: {len(missing_in_branches)}")
    if missing_in_branches:
        exit_code = max(exit_code, 1)
        print("Sample missing replay ids:", missing_in_branches[:10])

    con.close()
    return exit_code


def run_against_report(report_path: Path) -> int:
    try:
        data = json.loads(report_path.read_text(encoding="utf-8"))
    except Exception as e:
        print("ERROR reading report:", e)
        return 2
    orphans = data.get("orphan_metrics", {}).get("count", 0)
    print(f"consistency_report: ok={data.get('ok')}, orphan_metrics={orphans}")
    samples = data.get("orphan_metrics", {}).get("samples", [])[:10]
    if samples:
        print("Sample orphan metrics:")
        for s in samples:
            print(s.get('id'), s.get('mutation_id'), s.get('timestamp'))
    return 1 if orphans else 0


if __name__ == '__main__':
    if DB.exists():
        rc = run_against_db(DB)
        sys.exit(rc)
    elif REPORT.exists():
        rc = run_against_report(REPORT)
        sys.exit(rc)
    else:
        print("No DB or consistency_report.json found in project root.")
        sys.exit(3)
