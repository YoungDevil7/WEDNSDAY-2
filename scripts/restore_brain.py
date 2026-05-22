import sqlite3
import sys
import hmac
import hashlib
import os
from pathlib import Path

DB = Path('living_field_state.db')
BRAIN = Path('wednesday_brain.py')
if not DB.exists():
    print('no db')
    sys.exit(2)
conn = sqlite3.connect(str(DB))
row = conn.execute("SELECT architectural_mutation FROM field_ripples WHERE json_extract(homeostatic_balance, '$.status') = 'SUCCESS' ORDER BY id DESC LIMIT 1").fetchone()
if not row:
    print('no candidate')
    sys.exit(3)
text = row[0]
# compute signature
key = os.getenv('WEDNESDAY_SIGNATURE_KEY', 'wednesday-local-signature-key-v1').encode('utf-8')
# strip any existing signature line
lines = text.splitlines()
if lines and lines[-1].startswith('# wednesday-signature:'):
    lines = lines[:-1]
body = '\n'.join(lines).rstrip('\n') + '\n'
digest = hmac.new(key, body.encode('utf-8'), hashlib.sha256).hexdigest()
out = body + f"# wednesday-signature: {digest}\n"
BRAIN.write_text(out, encoding='utf-8')
print('restored')
