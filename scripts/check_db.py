import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "living_field_state.db"
if not DB.exists():
    print("DB missing:", DB)
    raise SystemExit(1)

con = sqlite3.connect(DB)
cur = con.cursor()

tables = [
    'field_ripples',
    'evolution_branches',
    'causal_regressions',
    'mutation_metrics',
    'system_replay_ledger',
    'system_replay_blobs'
]

for t in tables:
    try:
        cur.execute(f"SELECT COUNT(*) FROM {t}")
        c = cur.fetchone()[0]
    except Exception as e:
        c = f"ERROR: {e}"
    print(f"{t}: {c}")

# show last evolution entry timestamp and accepted count
try:
    cur.execute("SELECT COUNT(*) FROM evolution_branches WHERE accepted=1")
    accepted = cur.fetchone()[0]
    cur.execute("SELECT timestamp, candidate_version FROM evolution_branches ORDER BY id DESC LIMIT 1")
    last = cur.fetchone()
    print("accepted_count:", accepted)
    print("last_evolution_row:", last)
except Exception as e:
    print("evolution query error:", e)

con.close()