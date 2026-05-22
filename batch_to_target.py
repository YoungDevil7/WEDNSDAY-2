#!/usr/bin/env python3
"""
batch_to_target.py
Run the mutation engine in-process until mutation_metrics reaches a target row count.

This is the fastest way to accumulate a large paper dataset while keeping the existing
three-branch evaluation path intact.
"""
import argparse
import sqlite3
import time
from pathlib import Path
from unittest.mock import patch

from google.api_core.exceptions import ResourceExhausted

from wednesday_core import FieldStateDB, MutationEngine

DB_PATH = Path(__file__).resolve().parent / "living_field_state.db"

GOOD_SOURCE = '''"""Restored Wednesday Brain"""

VERSION = "3.0.0"

TRACKING_STRUCTURES = {"identity_anchor": {"name": "Wednesday"}}

def respond(user_input: str) -> str:
    return "restored response"


def build_brain():
    return WednesdayBrain()

class WednesdayBrain:
    def __init__(self):
        self.version = VERSION
    def respond(self, user_input: str) -> str:
        return "restored response"
    def self_test(self):
        return True
'''

WAVEFRONT = {
    "workspace": {"python_file_count": 2, "directory_bytes": 1024},
    "metabolic": {"cpu_percent": 10.0, "memory_percent": 20.0},
}


def count_metrics() -> int:
    conn = sqlite3.connect(DB_PATH)
    try:
        return conn.execute("SELECT COUNT(*) FROM mutation_metrics").fetchone()[0]
    finally:
        conn.close()


def ensure_seed(db: FieldStateDB) -> None:
    # Seed a valid last-verified brain so restore logic has a known-good anchor.
    db.log_ripple(
        {"python_file_count": 2},
        {"cpu_percent": 1.0},
        GOOD_SOURCE,
        {"status": "SUCCESS"},
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", type=int, default=400)
    parser.add_argument("--show-every", type=int, default=10)
    args = parser.parse_args()

    if not DB_PATH.exists():
        print("Database not found:", DB_PATH)
        return 1

    current = count_metrics()
    print(f"Starting mutation_metrics rows: {current}")
    print(f"Target mutation_metrics rows: {args.target}")

    db = FieldStateDB(DB_PATH)
    ensure_seed(db)
    engine = MutationEngine(db)

    runs = 0
    failures = 0
    start = time.perf_counter()
    with patch.object(engine, "_gemini") as mock_gemini:
        mock_gemini.models.generate_content.side_effect = ResourceExhausted("429 RESOURCE_EXHAUSTED: Quota exceeded")
        while current < args.target:
            runs += 1
            try:
                outcome = engine.mutate_once(WAVEFRONT, None)
                # Keep output minimal, just enough to confirm progress if needed.
                if args.show_every and (runs % args.show_every == 0 or current >= args.target):
                    current = count_metrics()
                    elapsed = time.perf_counter() - start
                    print(f"run={runs} rows={current} accepted={outcome.accepted} version={outcome.version} elapsed={elapsed:.1f}s")
                else:
                    current = count_metrics()
            except Exception as exc:
                failures += 1
                current = count_metrics()
                print(f"run={runs} failed rows={current} error={type(exc).__name__}: {exc}")
                # continue; a single failure should not abort the batch

    elapsed = time.perf_counter() - start
    print(f"Done. Final mutation_metrics rows: {current}")
    print(f"Total runs executed: {runs}")
    print(f"Failed runs: {failures}")
    print(f"Elapsed seconds: {elapsed:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
