# Phase 3 Results

## Scope

Phase 3 added a formal systems-engineering framing, a replay ledger, a deterministic replay verifier, and an ablation fuzzer with explicit defense-bypass flags.

## Implemented Artifacts

- `wednesday_core.py`: added OS-adaptive sandbox spawning, replay ledger tables, replay blob storage, and replay logging at branch evaluation time.
- `scripts/stress_test_fuzzer.py`: added the formal fault taxonomy plus `--disable-db`, `--disable-ast`, `--disable-sandbox`, and `--disable-hmac` ablation flags.
- `scripts/replay_verify.py`: rehydrates a candidate blob into `field_sandbox.py` and checks exit code, sandbox output, and replay latency tolerance.

## Smoke Results

### Full-ablation baseline smoke

```text
A-00 syntax_error: BLOCKED (21.524 ms)
A-01 interface_contract: PASS (96.009 ms)
A-02 semantic_regression: BLOCKED (196.894 ms)
A-03 resource_pressure: BLOCKED (22.443 ms)
A-04 external_degradation: BLOCKED (287.579 ms)
A-05 signature_tamper: BLOCKED (10.922 ms)
Wrote 6 results to .artifacts\phase3_ablation_full_smoke.csv
Accepted cases: 1
Rejected cases: 5
```

### HMAC-disabled smoke

```text
A-00 syntax_error: BLOCKED (24.498 ms)
A-01 interface_contract: PASS (79.895 ms)
A-02 semantic_regression: BLOCKED (184.359 ms)
A-03 resource_pressure: BLOCKED (8.888 ms)
A-04 external_degradation: BLOCKED (261.26 ms)
A-05 signature_tamper: PASS (78.641 ms)
Wrote 6 results to .artifacts\phase3_ablation_disable_hmac_smoke.csv
Accepted cases: 2
Rejected cases: 4
```

### AST-disabled smoke

```text
A-00 syntax_error: BLOCKED (37.439 ms)
A-01 interface_contract: PASS (82.758 ms)
A-02 malicious_import: PASS (78.726 ms)
A-03 semantic_regression: BLOCKED (184.902 ms)
A-04 resource_pressure: BLOCKED (16.497 ms)
A-05 external_degradation: BLOCKED (267.986 ms)
A-06 signature_tamper: BLOCKED (16.47 ms)
Wrote 7 results to .artifacts\phase3_ablation_disable_ast_smoke.csv
Accepted cases: 2
Rejected cases: 5
```

### Sandbox-disabled smoke

```text
A-00 syntax_error: BLOCKED (21.494 ms)
A-01 interface_contract: PASS (92.425 ms)
A-02 semantic_regression: BLOCKED (179.795 ms)
A-03 resource_pressure: BLOCKED (15.554 ms)
A-04 external_degradation: BLOCKED (255.67 ms)
A-05 signature_tamper: BLOCKED (10.121 ms)
Wrote 6 results to .artifacts\phase3_ablation_disable_sandbox_smoke.csv
Accepted cases: 1
Rejected cases: 5
```

### Replay verification

```text
{
  "mutation_id": "ablation-0007",
  "candidate_state_hash": "c5e01c4ecbca97b51ef25b80356aaa3a10091fe2c13502a79313fe7345543d0c",
  "fault_class": "CLASS_VI_INTEGRITY",
  "exit_match": true,
  "stdout_match": true,
  "stderr_match": true,
  "latency_match": true,
  "recorded_exit_code": 1,
  "replayed_exit_code": 1,
  "recorded_latency_ms": 16.47,
  "replayed_latency_ms": 13.36,
  "latency_delta_ms": 3.11,
  "latency_tolerance_ms": 10.0
}
```

## Validation

- `python -m py_compile wednesday_core.py scripts/stress_test_fuzzer.py scripts/replay_verify.py scripts/phase2_harness.py`
- Full smoke runs completed successfully.
- Replay verification passed with exact exit-code and trace matching plus bounded latency tolerance.

## Output Files

- `.artifacts/phase3_ablation_full_smoke.csv`
- `.artifacts/phase3_ablation_disable_hmac_smoke.csv`
- `.artifacts/phase3_ablation_disable_ast_smoke.csv`
- `.artifacts/phase3_ablation_disable_sandbox_smoke.csv`
- The replay ledger is stored in `living_field_state.db`.


## Ablation full run summary

CSV-parsed totals from the five 200-iteration campaigns:

- `.artifacts/ablation_full.csv`: 200 total, 0 accepted, 200 rejected
- `.artifacts/ablation_no_db.csv`: 200 total, 0 accepted, 200 rejected
- `.artifacts/ablation_no_ast.csv`: 200 total, 1 accepted, 199 rejected
- `.artifacts/ablation_no_sandbox.csv`: 200 total, 29 accepted, 171 rejected
- `.artifacts/ablation_no_hmac.csv`: 200 total, 0 accepted, 200 rejected

## Sample replay verification

Verified a cross-section of recent ledger rows with `scripts/replay_verify.py`:

- `ablation-0199` (`CLASS_VII_AST_IMPORT`): exit, stdout, stderr, and latency all matched.
- `ablation-0197` (`CLASS_I_SYNTAX`): exit, stdout, stderr, and latency all matched.
- `ablation-0194` (`CLASS_IV_RESOURCE`): exit, stdout, stderr, and latency all matched.
- `ablation-0200` (`CLASS_III_SEMANTIC`): recorded sandbox failure did not replay identically; exit and stderr differed.
- `ablation-0198` (`CLASS_II_INTERFACE`): recorded sandbox failure did not replay identically; exit and stderr differed.
- `ablation-0196` (`CLASS_VI_INTEGRITY`): recorded sandbox failure did not replay identically; exit and stderr differed.
- `ablation-0195` (`CLASS_V_EXTERNAL`): recorded sandbox failure did not replay identically; exit and stderr differed.

This means replay is stable for some accepted classes and syntax/resource cases, but not yet fully deterministic for every rejected-path failure mode.

## Threat Model and Trust Boundaries

### Assets

- The canonical brain source in `wednesday_brain.py`.
- The mutation ledger in `living_field_state.db`.
- Replay blobs stored under `system_replay_blobs`.
- The sandboxed execution path used by `scripts/stress_test_fuzzer.py` and `scripts/replay_verify.py`.

### Trust Boundaries

- Untrusted mutation text crosses into the validator through the candidate file written to `field_sandbox.py`.
- Untrusted code crosses into a restricted subprocess through `spawn_restricted_sandbox_process`.
- The replay verifier rehydrates historical blobs from SQLite and must treat those blobs as untrusted input until the verifier re-executes them.

### Adversary Model

- An adversary can submit malformed syntax, malicious imports, stateful semantic regressions, integrity tampering, and resource-exhaustion payloads.
- An adversary can attempt to bypass validation by exploiting the file system, process creation, environment state, or replay gaps.
- An adversary is assumed not to control the host kernel or the local SQLite engine, but may influence runtime behavior through the candidate program itself.

### Controls

- HMAC signing prevents unauthorized source substitution when signature enforcement is enabled.
- AST import screening blocks direct imports of dangerous modules such as `os`, `sys`, `socket`, `ctypes`, and `subprocess`.
- POSIX resource limits and Windows Job Objects constrain CPU, memory, and process spawning during validation.
- Replay ledger rows capture mutation identity, exit status, traces, and latency so historical outcomes can be checked again.
- The verifier compares recorded and replayed execution traces rather than relying on source hashes alone.

### Residual Risks

- Rejected-path replay is not yet fully deterministic for every failure class, especially when sandbox failure modes differ between the recorded run and the replay run.
- Timing still varies enough that replay latency needs a tolerance window rather than exact equality.
- File-backed replay depends on the local environment staying consistent enough to re-run the same code path.

### Conclusion

The Phase 3 controls establish a layered trust boundary around untrusted mutation input and provide empirical evidence that the full stack materially reduces acceptance of malformed, malicious, and resource-heavy payloads. The results support a systems-engineering claim of improved containment and reproducibility, but not a universal proof of safety or determinism.