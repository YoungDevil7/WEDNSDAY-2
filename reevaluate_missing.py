#!/usr/bin/env python3
"""
reevaluate_missing.py
Re-evaluate `evolution_branches` rows that lack `mutation_metrics` entries by executing their `source_code` in isolation
and measuring import/load time (`semantic_ms`) and a small behavioral invocation (`behavioral_ms`).

Inserts metric rows for successful evaluations and records failures as `regression_type`.
"""
import sqlite3
import tempfile
import traceback
import time
import json
import os
import sys
from pathlib import Path
import subprocess

DB = Path(__file__).resolve().parent / "living_field_state.db"

PROBE_TEMPLATE = r"""
import importlib.util, time, sys, json
candidate_path = r'''{path}'''
start = time.perf_counter()
spec = importlib.util.spec_from_file_location('wednesday_candidate_runtime', candidate_path)
if spec is None or spec.loader is None:
    print('ERROR:spec')
    sys.exit(2)
module = importlib.util.module_from_spec(spec)
try:
    spec.loader.exec_module(module)
except Exception as e:
    print('EXC:'+type(e).__name__+':'+str(e))
    sys.exit(3)
import_time_ms = (time.perf_counter()-start)*1000
# Behavioral check: call respond() if present, otherwise instantiate WednesdayBrain and call respond
bstart = time.perf_counter()
beh_ok = False
err = ''
try:
    if hasattr(module, 'respond'):
        try:
            r = module.respond('test')
            beh_ok = True
        except Exception as e:
            err = 'respond_err:'+type(e).__name__
    elif hasattr(module, 'WednesdayBrain'):
        try:
            inst = module.WednesdayBrain()
            if hasattr(inst, 'respond'):
                r = inst.respond('test')
                beh_ok = True
        except Exception as e:
            err = 'brain_err:'+type(e).__name__
    elif hasattr(module, 'build_brain'):
        try:
            inst = module.build_brain()
            if hasattr(inst, 'respond'):
                r = inst.respond('test')
                beh_ok = True
        except Exception as e:
            err = 'build_err:'+type(e).__name__
except Exception as e:
    err = 'call_err:'+type(e).__name__
behavioral_ms = (time.perf_counter()-bstart)*1000
print(json.dumps({'import_ms': import_time_ms, 'behavioral_ms': behavioral_ms, 'beh_ok': beh_ok, 'err': err}))
"""


def _connect():
    return sqlite3.connect(DB)


def find_missing():
    conn = _connect()
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    rows = cur.execute(
        "SELECT e.id, e.mutation_id, e.branch_name, e.source_code, e.parent_version, e.candidate_version, e.accepted FROM evolution_branches e LEFT JOIN mutation_metrics m ON e.mutation_id = m.mutation_id WHERE (e.mutation_id IS NOT NULL AND e.mutation_id != '') AND m.id IS NULL ORDER BY e.id DESC"
    ).fetchall()
    conn.close()
    return rows


def run_probe_on_source(source_code: str, row_id: int) -> dict:
    # write to temp file
    tf = tempfile.NamedTemporaryFile('w', suffix=f'_candidate_{row_id}.py', delete=False, encoding='utf-8')
    path = tf.name
    tf.write(source_code)
    tf.close()
    # Avoid str.format() because PROBE_TEMPLATE contains JSON braces; use replace
    probe = PROBE_TEMPLATE.replace('{path}', path.replace('\\', '\\\\'))
    try:
        proc = subprocess.run([os.environ.get('PYTHON', sys.executable), '-c', probe], capture_output=True, text=True, timeout=12)
    except Exception as e:
        os.unlink(path)
        return {'ok': False, 'error': 'subprocess_failed', 'detail': str(e)}
    finally:
        pass
    # cleanup file
    try:
        os.unlink(path)
    except Exception:
        pass
    stdout = proc.stdout.strip()
    stderr = proc.stderr.strip()
    if proc.returncode != 0:
        return {'ok': False, 'error': 'probe_failed', 'stdout': stdout, 'stderr': stderr}
    try:
        obj = json.loads(stdout)
        return {'ok': True, 'import_ms': float(obj.get('import_ms', 0.0)), 'behavioral_ms': float(obj.get('behavioral_ms', 0.0)), 'beh_ok': obj.get('beh_ok', False), 'err': obj.get('err')}
    except Exception as e:
        return {'ok': False, 'error': 'parse_failed', 'stdout': stdout, 'stderr': stderr}


def insert_metric(mutation_id, semantic_ms, behavioral_ms, rollback_ms, accepted, regression_type, parent, candidate):
    conn = _connect()
    cur = conn.cursor()
    timestamp = time.time()
    total = semantic_ms + behavioral_ms + (rollback_ms or 0.0)
    cur.execute(
        "INSERT INTO mutation_metrics (mutation_id, timestamp, semantic_ms, behavioral_ms, rollback_ms, total_latency_ms, accepted, regression_type, parent_version, candidate_version) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (mutation_id, timestamp, semantic_ms, behavioral_ms, rollback_ms or 0.0, total, int(accepted or 0), regression_type, parent, candidate),
    )
    conn.commit()
    conn.close()


if __name__ == '__main__':
    rows = find_missing()
    print(f'Found {len(rows)} branches missing metrics')
    created = 0
    failures = []
    for r in rows:
        row = dict(r)
        print('Re-evaluating row id', row['id'], 'mutation_id', row['mutation_id'])
        source = row.get('source_code') or ''
        if not source.strip():
            failures.append({'id': row['id'], 'reason': 'no_source'})
            continue
        res = run_probe_on_source(source, row['id'])
        if not res.get('ok'):
            failures.append({'id': row['id'], 'reason': res})
            continue
        semantic_ms = res.get('import_ms', 0.0)
        behavioral_ms = res.get('behavioral_ms', 0.0)
        rollback_ms = 0.0
        regression_type = None if res.get('beh_ok') else (res.get('err') or 'behavior_failed')
        insert_metric(row['mutation_id'], semantic_ms, behavioral_ms, rollback_ms, row.get('accepted'), regression_type, row.get('parent_version'), row.get('candidate_version'))
        created += 1
    print('Done. created:', created, 'failures:', len(failures))
    if failures:
        print('failures sample:', failures[:10])
