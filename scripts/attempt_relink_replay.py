"""
Attempt automated relinking of quarantined `unverified_replay_ledger` entries
to `evolution_branches` using conservative heuristics.

Heuristics (scored):
- exact candidate_version == candidate_state_hash -> score 1.0
- evolution_branches.timestamp within 5s AND semantic_summary equal -> score 0.95
- semantic_summary token overlap > 0.6 -> score 0.6
- timestamp within 5s -> score 0.5

Only apply relinks with score >= 0.9.
Backups:
- outputs/evolution_branches_relink_backup_<ts>.json
- outputs/relink_report_<ts>.json

This is risky; script is conservative by default.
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

# fetch unverified entries
cur.execute("SELECT rowid, original_mutation_id, timestamp, parent_state_hash, candidate_state_hash, fault_class_assigned, ast_diff_summary, sandbox_exit_code, sandbox_stdout_trace, sandbox_stderr_trace, rollback_executed, execution_latency_ms FROM unverified_replay_ledger")
unverified = cur.fetchall()
if not unverified:
    print("No unverified entries to relink.")
    con.close()
    sys.exit(0)

# fetch evolution branches
cur.execute("SELECT id, mutation_id, timestamp, branch_name, parent_version, candidate_version, semantic_summary, source_code FROM evolution_branches")
branches = cur.fetchall()

# helper
def parse_semantic(s):
    if not s:
        return {}
    try:
        if isinstance(s, str):
            return json.loads(s)
        return s
    except Exception:
        # fallback: tokenise string
        return {"_text": str(s)}

import math

def similarity(a,b):
    # simple token overlap on JSON-dumped strings
    sa = set(str(a).lower().split())
    sb = set(str(b).lower().split())
    if not sa or not sb:
        return 0.0
    inter = sa & sb
    return len(inter) / max(len(sa), len(sb))

proposals = []
for row in unverified:
    rowid, orig_mid, ts, psh, csh, fault, ast, sx, so, se, rb, el = row
    best = (None, 0.0, None)
    for b in branches:
        bid, bmid, bts, bname, parent_v, candidate_v, sem_sum, src = b
        score = 0.0
        # exact candidate_version match
        if candidate_v and csh and str(candidate_v).strip() == str(csh).strip():
            score = 1.0
        else:
            # timestamp closeness
            try:
                bts_f = float(bts)
                ts_f = float(ts)
                if abs(bts_f - ts_f) <= 5.0:
                    # exact semantic equality
                    try:
                        sem_a = parse_semantic(sem_sum)
                        sem_b = parse_semantic(ast)
                        if sem_a == sem_b and sem_a:
                            score = max(score, 0.95)
                        else:
                            sim = similarity(sem_a, sem_b)
                            if sim >= 0.6:
                                score = max(score, 0.6)
                            else:
                                score = max(score, 0.5)
                    except Exception:
                        score = max(score, 0.5)
                else:
                    # semantic similarity without timestamp
                    sim = similarity(sem_sum, ast)
                    if sim >= 0.75:
                        score = max(score, 0.6)
            except Exception:
                # ignore timestamp parse errors and continue
                pass
        if score > best[1]:
            best = (bid, score, b)
    if best[0] is not None:
        proposals.append({
            "rowid": rowid,
            "original_mutation_id": orig_mid,
            "candidate_state_hash": csh,
            "best_branch_id": best[0],
            "score": best[1],
        })

# Only apply very high-confidence (>=0.9)
apply_now = [p for p in proposals if p["score"] >= 0.9]
report = {
    "timestamp": int(time.time()),
    "total_unverified": len(unverified),
    "proposals_total": len(proposals),
    "apply_count": len(apply_now),
    "applied": [],
    "skipped": [p for p in proposals if p["score"] < 0.9],
}

if apply_now:
    tsf = int(time.time())
    # backup affected branches
    ids = [p['best_branch_id'] for p in apply_now]
    cur.execute(f"SELECT id, mutation_id, timestamp, branch_name, parent_version, candidate_version, semantic_summary, source_code FROM evolution_branches WHERE id IN ({','.join(['?']*len(ids))})", ids)
    affected = cur.fetchall()
    backup_path = OUT / f"evolution_branches_relink_backup_{tsf}.json"
    with backup_path.open('w', encoding='utf-8') as fh:
        json.dump([{
            'id': a[0], 'mutation_id': a[1], 'timestamp': a[2], 'branch_name': a[3], 'parent_version': a[4], 'candidate_version': a[5], 'semantic_summary': a[6], 'source_code': a[7]
        } for a in affected], fh, indent=2)

    # apply updates in transaction
    try:
        with con:
            for p in apply_now:
                bid = p['best_branch_id']
                orig_mid = p['original_mutation_id']
                # set mutation_id if null or different
                cur.execute("SELECT mutation_id FROM evolution_branches WHERE id = ?", (bid,))
                curr_mid = cur.fetchone()[0]
                if not curr_mid:
                    cur.execute("UPDATE evolution_branches SET mutation_id = ? WHERE id = ?", (orig_mid, bid))
                    report['applied'].append({'branch_id': bid, 'set_to': orig_mid, 'score': p['score']})
                else:
                    # skip if already assigned
                    report['applied'].append({'branch_id': bid, 'already_assigned': curr_mid, 'score': p['score']})
                # remove from unverified_replay_ledger
                cur.execute("DELETE FROM unverified_replay_ledger WHERE rowid = ?", (p['rowid'],))
    except Exception as e:
        print("ERROR applying relinks:", e)
        con.close()
        sys.exit(3)

# write report
rpath = OUT / f"relink_report_{int(time.time())}.json"
with rpath.open('w', encoding='utf-8') as fh:
    json.dump(report, fh, indent=2)

print(f"Relink report written to {rpath}")
print(f"Apply count: {len(apply_now)}")
con.close()

sys.exit(0)
