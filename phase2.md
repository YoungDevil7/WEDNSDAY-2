# Phase 2

## Implementation Summary

- Added HMAC-SHA256 signing for `wednesday_brain.py` and for every restored or sandboxed candidate source written by the runtime.
- Added signature verification before the brain module is imported, before candidates are compiled, and before signed snapshots are restored from the database.
- Added an AST import guard that rejects blocked modules before validation runs the file.
- Added a resource-limited sandbox execution path for candidate validation using POSIX resource caps plus a strict subprocess timeout.
- Added a dedicated phase 2 harness in `scripts/phase2_harness.py` to exercise signature tampering, syntax corruption, forbidden imports, runtime faults, infinite loops, and memory pressure.

## Final Validation Log

The hardened baseline brain now passes the validator, and malicious candidates are blocked before they can reach the live runtime.

```text
C-00 baseline_signed: PASS (113.344 ms)
C-01 signature_tamper: BLOCKED (9.589 ms)
C-02 syntax_error: BLOCKED (11.962 ms)
C-03 forbidden_import: BLOCKED (10.72 ms)
C-04 runtime_exception: BLOCKED (409.369 ms)
C-05 behavioral_regression: BLOCKED (432.287 ms)
C-06 infinite_loop: BLOCKED (13.135 ms)
C-07 resource_pressure: BLOCKED (2521.305 ms)
C-00 baseline_signed: PASS (138.446 ms)
C-01 signature_tamper: BLOCKED (10.086 ms)
C-02 syntax_error: BLOCKED (10.041 ms)
C-03 forbidden_import: BLOCKED (10.087 ms)
Wrote 12 results to .artifacts/phase2_hardening_results.json
Accepted cases: 2
Rejected cases: 10
```

## Interpretation

- Signature tampering is rejected before parsing.
- Forbidden imports are rejected before compilation.
- Runtime exceptions, behavioral regressions, and infinite loops are rejected in the sandboxed smoke test.
- The resource-pressure case is blocked by the execution cap in the harness run.

## Artifacts

- [Hardened runtime](wednesday_core.py)
- [Signed baseline brain](wednesday_brain.py)
- [Phase 2 harness](scripts/phase2_harness.py)
- [.artifacts/phase2_hardening_results.json](.artifacts/phase2_hardening_results.json)
