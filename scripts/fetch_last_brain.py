import sqlite3
import sys
from pathlib import Path

DB = Path('living_field_state.db')
if not DB.exists():
    sys.exit(0)
conn = sqlite3.connect(str(DB))
row = conn.execute("SELECT architectural_mutation FROM field_ripples WHERE json_extract(homeostatic_balance, '$.status') = 'SUCCESS' ORDER BY id DESC LIMIT 1").fetchone()
if not row:
    sys.exit(0)
print(row[0])
