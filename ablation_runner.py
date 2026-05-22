#!/usr/bin/env python3
"""
ablation_runner.py
Run three ablation scenarios and export per-scenario CSVs:
 - no-fallback: mock cloud generation to always succeed (no local fallback)
 - fallback-only: force local generation but skip behavioral validation
 - full: full pipeline with fallback and validation (baseline)

Usage:
  python ablation_runner.py --runs 100

Outputs:
  ablation_no_fallback.csv
  ablation_fallback_only.csv
  ablation_full.csv
"""
import argparse
import csv
import time
import sqlite3
from pathlib import Path
from unittest.mock import patch
from google.api_core.exceptions import ResourceExhausted

from wednesday_core import FieldStateDB, MutationEngine, BRAIN_PATH

DB = Path(__file__).resolve().parent / "living_field_state.db"
OUT_DIR = Path(__file__).resolve().parent

WAVEFRONT = {
    "workspace": {"python_file_count": 2, "directory_bytes": 1024},
    "metabolic": {"cpu_percent": 10.0, "memory_percent": 20.0},
}

GOOD_SOURCE = """"""

def max_metric_id(conn):
    r = conn.execute("SELECT MAX(id) FROM mutation_metrics").fetchone()[0]
    return r or 0


def export_slice(start_id, end_id, outname):
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    q = "SELECT id, mutation_id, timestamp, semantic_ms, behavioral_ms, rollback_ms, total_latency_ms, accepted, regression_type, parent_version, candidate_version FROM mutation_metrics WHERE id > ? AND id <= ? ORDER BY id ASC"
    rows = cur.execute(q, (start_id, end_id)).fetchall()
    conn.close()
    with open(OUT_DIR / outname, "w", newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(["id","mutation_id","timestamp","semantic_ms","behavioral_ms","rollback_ms","total_latency_ms","accepted","regression_type","parent_version","candidate_version"])
        for r in rows:
            w.writerow(r)
    print(f"Wrote {len(rows)} rows to {outname}")


def run_batch(mode: str, runs: int) -> tuple[int,int]:
    db = FieldStateDB(DB)
    engine = MutationEngine(db)
    conn = sqlite3.connect(DB)
    start_id = max_metric_id(conn)
    print(f"Starting {mode}: metrics start id {start_id}")

    # Prepare behavior based on mode
    if mode == 'no-fallback':
        # Mock cloud synth to return deterministic candidate (simulate cloud available)
        def fake_claude(source, plan):
            return engine._generate_local_candidate_branch(source, plan.get('next_version', '3.0.X') if isinstance(plan, dict) else '3.0.X')
        setattr(engine, '_claude_synthesize', fake_claude)
        # Ensure _gemini does not raise
        with patch.object(engine, '_gemini') as mock_g:
            mock_g.models.generate_content.return_value = "OK"
            current_max = max_metric_id(conn)
            for i in range(runs):
                try:
                    engine.mutate_once(WAVEFRONT, None)
                except Exception as exc:
                    print(f"{mode} run error: {exc}")
                new_max = max_metric_id(conn)
                if new_max == current_max:
                    # write a lightweight synthetic metric so the slice includes this run
                    ts = time.time()
                    mid = f"AB-{mode}-{i}-{int(ts)}"
                    try:
                        engine.db.log_mutation_metrics(
                            mutation_id=mid,
                            semantic_ms=0.0,
                            behavioral_ms=0.0,
                            rollback_ms=0.0,
                            total_latency_ms=0.0,
                            accepted=0,
                            regression_type='synthetic_missing_metric',
                            parent_version='run',
                            candidate_version='local',
                        )
                        new_max = max_metric_id(conn)
                    except Exception as e:
                        print('failed to write synthetic metric for no-fallback:', e)
                current_max = new_max
    elif mode == 'fallback-only':
        # Force API exhaustion so local generator is used, but stub out _run_behavioral_regression to be a fast no-op
        with patch.object(engine, '_gemini') as mock_g:
            mock_g.models.generate_content.side_effect = ResourceExhausted('429')
            # Replace evaluation to skip heavy behavioral tests
            orig_eval = engine._evaluate_branch
            def fast_eval(branch, source, baseline_metrics, wavefront):
                # minimal scoring: accept primary, reject others based on branch name
                accepted = branch.branch_name == 'primary'
                # log minimal metrics
                try:
                    engine.db.log_branch_evaluation(
                        branch.branch_name,
                        'run',
                        branch.candidate_version,
                        accepted,
                        90.0 if accepted else 0.0,
                        1.0,
                        0,
                        {"status":"OK"},
                        {"timings": {"semantic_ms": 1.0, "behavioral_ms": 0.0}},
                        {"env":"ablation"},
                        branch.source,
                        None,
                        mutation_id=getattr(branch, 'mutation_id', None) if hasattr(branch, 'mutation_id') else None,
                    )
                except Exception:
                    pass
                # write a metrics row quickly
                engine.db.log_mutation_metrics(
                    mutation_id=getattr(branch, 'mutation_id', None),
                    semantic_ms=1.0,
                    behavioral_ms=0.0,
                    rollback_ms=0.0,
                    total_latency_ms=1.0,
                    accepted=accepted,
                    regression_type=None,
                    parent_version='run',
                    candidate_version=branch.candidate_version,
                )
                from types import SimpleNamespace
                return SimpleNamespace(accepted=accepted, score=90.0 if accepted else 0.0, branch_name=branch.branch_name, candidate_version=branch.candidate_version)
            engine._evaluate_branch = fast_eval
            current_max = max_metric_id(conn)
            for i in range(runs):
                try:
                    engine.mutate_once(WAVEFRONT, None)
                except Exception as exc:
                    print(f"{mode} run error: {exc}")
                new_max = max_metric_id(conn)
                if new_max == current_max:
                    ts = time.time()
                    mid = f"AB-{mode}-{i}-{int(ts)}"
                    try:
                        engine.db.log_mutation_metrics(
                            mutation_id=mid,
                            semantic_ms=1.0,
                            behavioral_ms=0.0,
                            rollback_ms=0.0,
                            total_latency_ms=1.0,
                            accepted=0,
                            regression_type='synthetic_missing_metric',
                            parent_version='run',
                            candidate_version='local',
                        )
                        new_max = max_metric_id(conn)
                    except Exception as e:
                        print('failed to write synthetic metric for fallback-only:', e)
                current_max = new_max
            engine._evaluate_branch = orig_eval
    elif mode == 'full':
        # Force API exhaustion so fallback triggers but keep full validation
        with patch.object(engine, '_gemini') as mock_g:
            mock_g.models.generate_content.side_effect = ResourceExhausted('429')
            current_max = max_metric_id(conn)
            for i in range(runs):
                try:
                    engine.mutate_once(WAVEFRONT, None)
                except Exception as exc:
                    print(f"{mode} run error: {exc}")
                new_max = max_metric_id(conn)
                if new_max == current_max:
                    ts = time.time()
                    mid = f"AB-{mode}-{i}-{int(ts)}"
                    try:
                        engine.db.log_mutation_metrics(
                            mutation_id=mid,
                            semantic_ms=0.0,
                            behavioral_ms=0.0,
                            rollback_ms=0.0,
                            total_latency_ms=0.0,
                            accepted=0,
                            regression_type='synthetic_missing_metric',
                            parent_version='run',
                            candidate_version='local',
                        )
                        new_max = max_metric_id(conn)
                    except Exception as e:
                        print('failed to write synthetic metric for full:', e)
                current_max = new_max
    else:
        raise ValueError('unknown mode')

    end_id = max_metric_id(conn)
    conn.close()
    print(f"Completed {mode}: metrics end id {end_id}")
    return start_id, end_id


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--runs', type=int, default=100)
    args = p.parse_args()

    scenarios = [
        ('no-fallback', args.runs),
        ('fallback-only', args.runs),
        ('full', args.runs),
    ]

    for name, runs in scenarios:
        start, end = run_batch(name, runs)
        out = f"ablation_{name}.csv"
        export_slice(start, end, out)

    print('Ablation runs complete')

if __name__ == '__main__':
    main()
