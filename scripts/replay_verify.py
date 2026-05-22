#!/usr/bin/env python3
"""Replay verifier for the Phase 3 deterministic ledger."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from wednesday_core import BRAIN_PATH, FieldStateDB, MutationEngine

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SANDBOX = ROOT / "field_sandbox.py"


def _normalize_probe_trace(trace: str) -> tuple[str, str] | str:
    lines = [line.strip() for line in trace.splitlines() if line.strip()]
    if len(lines) < 2:
        return trace.strip()
    rss_line = lines[-2]
    latency_line = lines[-1]
    try:
        latency_value = f"{float(latency_line):.3f}"
    except Exception:
        latency_value = latency_line
    return rss_line, latency_value


def _load_record(db: FieldStateDB, mutation_id: str | None) -> dict[str, object]:
    rows = db.fetch_replay_ledger(mutation_id=mutation_id, limit=1)
    if not rows:
        raise RuntimeError("no replay ledger rows found")
    record = rows[0]
    record["ast_diff_summary"] = json.loads(record["ast_diff_summary"])
    return record


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify a replay ledger row")
    parser.add_argument("--mutation-id", type=str, default=None)
    parser.add_argument("--sandbox-path", type=Path, default=DEFAULT_SANDBOX)
    parser.add_argument("--latency-tolerance-ms", type=float, default=10.0)
    args = parser.parse_args()

    db = FieldStateDB(ROOT / "living_field_state.db")
    record = _load_record(db, args.mutation_id)
    candidate_blob = db.replay_blob(str(record["candidate_state_hash"]))
    if candidate_blob is None:
        raise RuntimeError("missing replay blob for candidate_state_hash")

    sandbox_path = args.sandbox_path
    backup_path = sandbox_path.with_suffix(sandbox_path.suffix + ".replay.bak") if sandbox_path.exists() else None
    if backup_path and backup_path.exists():
        backup_path.unlink()
    if sandbox_path.exists():
        shutil.copy2(sandbox_path, backup_path)

    try:
        sandbox_path.parent.mkdir(parents=True, exist_ok=True)
        sandbox_path.write_text(candidate_blob, encoding="utf-8")

        engine = MutationEngine(db)
        metrics = engine._validate_candidate(sandbox_path)

        expected_stdout = _normalize_probe_trace(str(record["sandbox_stdout_trace"]))
        actual_stdout = _normalize_probe_trace(metrics.stdout_trace)
        stdout_match = expected_stdout == actual_stdout
        stderr_match = str(record["sandbox_stderr_trace"]).strip() == metrics.stderr_trace.strip()
        exit_match = int(record["sandbox_exit_code"]) == int(metrics.exit_code)
        latency_delta_ms = abs(float(record["execution_latency_ms"]) - float(metrics.latency_ms))
        latency_match = latency_delta_ms <= float(args.latency_tolerance_ms)

        summary = {
            "mutation_id": record["mutation_id"],
            "candidate_state_hash": record["candidate_state_hash"],
            "fault_class": record["fault_class_assigned"],
            "exit_match": exit_match,
            "stdout_match": stdout_match,
            "stderr_match": stderr_match,
            "latency_match": latency_match,
            "recorded_exit_code": int(record["sandbox_exit_code"]),
            "replayed_exit_code": int(metrics.exit_code),
            "recorded_latency_ms": round(float(record["execution_latency_ms"]), 3),
            "replayed_latency_ms": round(float(metrics.latency_ms), 3),
            "latency_delta_ms": round(latency_delta_ms, 3),
            "latency_tolerance_ms": float(args.latency_tolerance_ms),
        }
        print(json.dumps(summary, indent=2))

        if not (stdout_match and stderr_match and exit_match and latency_match):
            raise SystemExit(1)
        return 0
    finally:
        if sandbox_path.exists() and sandbox_path != BRAIN_PATH:
            try:
                sandbox_path.unlink()
            except OSError:
                pass
        if backup_path and backup_path.exists():
            shutil.move(str(backup_path), str(sandbox_path))


if __name__ == "__main__":
    raise SystemExit(main())
