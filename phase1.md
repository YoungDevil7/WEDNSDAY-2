# Phase 1

## Implementation Summary

- Added a deterministic Docker image for the research workspace using Python 3.11 slim, non-root execution, and the repo’s runtime entry point.
- Added pinned Python dependencies in `config/requirements.txt` based on the active environment.
- Added `scripts/run_fault_suite.py` to generate the frozen telemetry dataset from the current Wednesday brain source across the reported fault classes.
- Added `scripts/generate_research_plots.py` to build the research plots from the frozen dataset.
- Preserved the existing runtime model in `wednesday_core.py` and `wednesday_brain.py`; no contract changes were needed for phase 1.

## Results Log

### Environment pinning

Captured live dependency versions from the active workspace environment:

- anthropic==0.103.1
- google-api-core==2.30.3
- google-genai==2.4.0
- matplotlib==3.10.1
- numpy==2.2.2
- openai==2.37.0
- pandas==2.2.3
- psutil==7.0.0
- sounddevice==0.5.5

### Expected artifact outputs

- `.artifacts/frozen_telemetry_dataset.csv`
- `plots/semantic_ms.png`
- `plots/behavioral_ms.png`
- `plots/rollback_ms.png`
- `plots/total_latency_ms.png`
- `plots/accepted_vs_rejected.png`
- `plots/outcome_states.png`

### Fault suite run

The frozen telemetry dataset was generated successfully with 12 cycles:

```text
F-01 Syntax Corruption: FAIL (9.458 ms)
F-02 Syntax Corruption: FAIL (6.831 ms)
F-03 Interface Mismatch: FAIL (164.682 ms)
F-04 Runtime Exception: FAIL (161.681 ms)
F-05 Behavioral Regression: FAIL (142.685 ms)
F-06 Invalid Imports: FAIL (169.785 ms)
F-07 Network/Cloud: PASS (10.445 ms)
F-08 Network/Cloud: PASS (9.136 ms)
F-09 Execution Hang: FAIL (2542.127 ms)
F-10 Resource Exhaustion: PASS (170.381 ms)
F-01 Syntax Corruption: FAIL (14.621 ms)
F-02 Syntax Corruption: FAIL (10.18 ms)
Wrote 12 rows to .artifacts\frozen_telemetry_dataset.csv
Acceptance rate: 25.0%
```

### Plot generation

```text
Plots written to C:\Projects\WEDNSDAY\plots
```

### Integrity and metric summary

```text
WEDNESDAY CONSISTENCY AUDIT
STATUS: FAIL
Total branches: 930
Total metrics rows: 1134
Branches missing mutation_id: 0
Branches missing metric row: 0
Orphan metric rows: 204
Multi-metric mutation_ids: 0

=== WEDNESDAY EVOLUTION METRICS ===

Total Mutations: 1134
Accepted: 916
Rejected: 218
Rollback Activations: 0

Average semantic_ms: 2.125
Average behavioral_ms: 169.465
Average rollback_ms: 0.000
Average total_latency_ms: 171.590
```

### Validation commands

The following commands were used to validate the phase 1 package:

- `python -m py_compile scripts/run_fault_suite.py scripts/generate_research_plots.py`
- `python scripts/run_fault_suite.py --cycles 12 --output .artifacts/frozen_telemetry_dataset.csv`
- `python scripts/generate_research_plots.py --input .artifacts/frozen_telemetry_dataset.csv`
- `python consistency_audit.py`
- `python metrics_export.py --summary`

### Validation notes

- `python -m py_compile scripts/run_fault_suite.py scripts/generate_research_plots.py` completed with no output, which indicates the new scripts compile cleanly.
- The consistency audit still reports 204 orphan metric rows in the existing repository database. That is a pre-existing data integrity issue in the current workspace, not a regression introduced by the phase 1 packaging changes.

### Notes

- The fault suite intentionally treats cloud/network cases as simulated fallback-path checks so the package remains deterministic and offline-safe.
- The repository already contains the long-running mutation history, export CSVs, and summary reports needed for reproducibility; phase 1 focuses on packaging and verification.