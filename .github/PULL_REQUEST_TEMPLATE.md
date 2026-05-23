## Summary

This PR contains Tier-1 integrity fixes and tools:

- Fix SQL bug in `log_causal_regression`.
- Enable SQLite WAL + synchronous pragmas in `FieldStateDB`.
- Add `scripts/check_db_integrity.py` for nightly checks.
- Add quarantine utilities: `scripts/quarantine_orphan_metrics.py`, `scripts/quarantine_replay_ledger.py`.
- Add conservative relink attempt script: `scripts/attempt_relink_replay.py` (no-op by default).
- Add GitHub Actions workflow `db-integrity.yml` to run checks nightly.

## Testing

- Runs `python scripts/check_db_integrity.py` locally to verify orphan counts.
- Quarantine scripts produce backups in `outputs/`.

## Notes

- Quarantined data preserved; automated relink is conservative and disabled by default.
- Recommend reviewing backup files before any restore operations.
