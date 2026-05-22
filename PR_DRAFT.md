## Title
Add structured mutation metrics exporter and joined lineage CLI

## Summary
This PR completes two operator workflows for the WEDNESDAY mutation pipeline:

1. Structured mutation metrics export
- Adds/uses `mutation_metrics` for queryable performance and regression telemetry.
- Keeps `metrics_export.py` as the aggregate/export interface (`--summary`, `--csv`, `--last N`).

2. Joined lineage inspection
- Adds `show_mutations.py` to join `evolution_branches` + `mutation_metrics` by `mutation_id`.
- Supports `--last`, `--accepted-only`, and `--csv` for quick branch-level lineage audits.

## Why
Mutation outcomes were persisted, but operational analysis required reading nested JSON and cross-referencing tables manually. This change makes evolution telemetry reproducible and paper/demo friendly:
- clean aggregate summaries
- tabular CSV exports
- per-branch lineage visibility

## Key Changes
### `wednesday_core.py`
- Ensures `mutation_metrics` table exists.
- Logs per-branch metrics (semantic/behavioral timings).
- Captures rollback timing on failed mutation restore path and records `rollback_ms` + `total_latency_ms`.
- Carries `mutation_id` through branch generation and persistence.

### `metrics_export.py`
- `--summary`: total/accepted/rejected/rollback counts and mean timings.
- `--csv`: exports rows from `mutation_metrics`.
- `--last N`: prints latest N metric rows.

### `show_mutations.py` (new)
- Joins branch table and metrics table on `mutation_id`.
- Human-readable table mode and CSV mode.

## Verification
- `python -m py_compile wednesday_core.py metrics_export.py show_mutations.py`
- `python metrics_export.py --summary`
- `python show_mutations.py --last 5`

## Follow-ups
- Optional: add a grouped lineage summary command (per parent->candidate edge).
- Optional: add plotting notebook for latency/regression trend lines.
