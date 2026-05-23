"""
Quarantine orphan mutation_metrics rows:
1. Find mutation_metrics rows whose mutation_id isn't present in evolution_branches.
2. Dump those rows to outputs/orphaned_metrics_backup_<ts>.json
3. Create table `orphaned_metrics` and insert backed-up rows (preserve original id)
4. Delete the orphan rows from mutation_metrics inside a transaction

This script performs a safety backup and is idempotent for repeated runs.
"""
from pathlib import Path
import sqlite3
import json
import time
import sys

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "living_field_state.db"
OUT = ROOT / "outputs"
OUT.mkdir(parents=True, exist_ok=True)

if not DB.exists():
    print("DB not found:", DB)
    sys.exit(2)

con = sqlite3.connect(DB)
cur = con.cursor()

# get known mutation ids
cur.execute("SELECT DISTINCT mutation_id FROM evolution_branches WHERE mutation_id IS NOT NULL")
known = set(r[0] for r in cur.fetchall() if r[0])

# fetch candidate orphan rows (limit safety)
cur.execute("SELECT id, mutation_id, timestamp, semantic_ms, behavioral_ms, rollback_ms, total_latency_ms, accepted, regression_type, parent_version, candidate_version FROM mutation_metrics ORDER BY id DESC")
rows = cur.fetchall()
orphans = [r for r in rows if r[1] and r[1] not in known]

if not orphans:
    print("No orphan mutation_metrics found.")
    con.close()
    sys.exit(0)

ts = int(time.time())
backup_path = OUT / f"orphaned_metrics_backup_{ts}.json"
with backup_path.open("w", encoding="utf-8") as fh:
    json.dump([
        {
            "id": r[0],
            "mutation_id": r[1],
            "timestamp": r[2],
            "semantic_ms": r[3],
            "behavioral_ms": r[4],
            "rollback_ms": r[5],
            "total_latency_ms": r[6],
            "accepted": r[7],
            "regression_type": r[8],
            "parent_version": r[9],
            "candidate_version": r[10],
        }
        for r in orphans
    ], fh, indent=2)

print(f"Backed up {len(orphans)} orphan rows to {backup_path}")

# create orphaned_metrics table if not exists
cur.execute(
    """
    CREATE TABLE IF NOT EXISTS orphaned_metrics (
        original_id INTEGER PRIMARY KEY,
        mutation_id TEXT,
        timestamp REAL,
        semantic_ms REAL,
        behavioral_ms REAL,
        rollback_ms REAL,
        total_latency_ms REAL,
        accepted INTEGER,
        regression_type TEXT,
        parent_version TEXT,
        candidate_version TEXT,
        quarantined_at REAL
    )
    """
)
con.commit()

ids = [r[0] for r in orphans]

try:
    # perform copy+delete in a transaction
    with con:
        for r in orphans:
            cur.execute(
                "INSERT OR REPLACE INTO orphaned_metrics (original_id, mutation_id, timestamp, semantic_ms, behavioral_ms, rollback_ms, total_latency_ms, accepted, regression_type, parent_version, candidate_version, quarantined_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10], time.time()),
            )
        cur.execute(f"DELETE FROM mutation_metrics WHERE id IN ({','.join(['?']*len(ids))})", ids)
    print(f"Quarantined {len(ids)} rows into orphaned_metrics and removed them from mutation_metrics.")
    print("Backup file:", backup_path)
except Exception as e:
    print("ERROR during quarantine:", e)
    sys.exit(3)
finally:
    con.close()

sys.exit(0)
