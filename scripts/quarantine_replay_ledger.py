"""
Quarantine `system_replay_ledger` entries whose `mutation_id` is missing from `evolution_branches`.
- Back up to outputs/replay_ledger_unverified_backup_<ts>.json
- Create table `unverified_replay_ledger` and insert backed-up rows with `flagged_at` and `flag_reason`
- Delete the moved rows from `system_replay_ledger` inside a transaction

Non-destructive: backups are kept and original rows moved to a quarantined table.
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

# collect known mutation ids
cur.execute("SELECT DISTINCT mutation_id FROM evolution_branches WHERE mutation_id IS NOT NULL")
known = set(r[0] for r in cur.fetchall() if r[0])

# fetch ledger rows with mutation_id
cur.execute("SELECT mutation_id, timestamp, parent_state_hash, candidate_state_hash, fault_class_assigned, ast_diff_summary, sandbox_exit_code, sandbox_stdout_trace, sandbox_stderr_trace, rollback_executed, execution_latency_ms FROM system_replay_ledger WHERE mutation_id IS NOT NULL")
rows = cur.fetchall()
missing = [r for r in rows if r[0] and r[0] not in known]

if not missing:
    print("No unresolved system_replay_ledger entries found.")
    con.close()
    sys.exit(0)

ts = int(time.time())
backup_path = OUT / f"replay_ledger_unverified_backup_{ts}.json"
with backup_path.open("w", encoding="utf-8") as fh:
    json.dump([
        {
            "mutation_id": r[0],
            "timestamp": r[1],
            "parent_state_hash": r[2],
            "candidate_state_hash": r[3],
            "fault_class_assigned": r[4],
            "ast_diff_summary": r[5],
            "sandbox_exit_code": r[6],
            "sandbox_stdout_trace": r[7],
            "sandbox_stderr_trace": r[8],
            "rollback_executed": r[9],
            "execution_latency_ms": r[10],
        }
        for r in missing
    ], fh, indent=2)

print(f"Backed up {len(missing)} unresolved ledger rows to {backup_path}")

# create unverified_replay_ledger table if not exists
cur.execute(
    """
    CREATE TABLE IF NOT EXISTS unverified_replay_ledger (
        original_mutation_id TEXT,
        timestamp REAL,
        parent_state_hash TEXT,
        candidate_state_hash TEXT,
        fault_class_assigned TEXT,
        ast_diff_summary TEXT,
        sandbox_exit_code INTEGER,
        sandbox_stdout_trace TEXT,
        sandbox_stderr_trace TEXT,
        rollback_executed INTEGER,
        execution_latency_ms REAL,
        flagged_at REAL,
        flag_reason TEXT
    )
    """
)
con.commit()

# perform move in transaction
try:
    with con:
        for r in missing:
            cur.execute(
                "INSERT INTO unverified_replay_ledger (original_mutation_id, timestamp, parent_state_hash, candidate_state_hash, fault_class_assigned, ast_diff_summary, sandbox_exit_code, sandbox_stdout_trace, sandbox_stderr_trace, rollback_executed, execution_latency_ms, flagged_at, flag_reason) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10], time.time(), 'UNVERIFIED_LINEAGE'),
            )
        # delete moved rows from system_replay_ledger by matching candidate_state_hash and original mutation id
        ids_to_delete = [(r[0], r[3]) for r in missing]
        # use delete with mutation_id and candidate_state_hash to be specific
        for mid, csh in ids_to_delete:
            cur.execute("DELETE FROM system_replay_ledger WHERE mutation_id = ? AND candidate_state_hash = ?", (mid, csh))
    print(f"Quarantined {len(missing)} ledger rows into unverified_replay_ledger and removed from system_replay_ledger.")
    print("Backup file:", backup_path)
except Exception as e:
    print("ERROR during quarantine:", e)
    sys.exit(3)
finally:
    con.close()

sys.exit(0)
