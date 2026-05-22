# WEDNSDAY — End-to-End Report

## Abstract
This document records the foundational theory, artifacts, proven results, and the step-by-step engineering reasoning used to design, implement, validate, and recover the WEDNSDAY runtime. It is written for an audience of engineers and researchers and is intended to make the full project traceable and reproducible.

## 1. Introduction
WEDNSDAY is an experimental runtime that supports a hot-swappable, evolving "brain" module, sandboxed live mutation, and hybrid offline/online telemetry. The project's goals were to: (1) design a safe mutation pipeline that only writes accepted changes to disk, (2) provide robust dynamic module reloading under Python 3.13, (3) maintain local telemetry and plotting when cloud APIs are unavailable, and (4) ensure provenance via simple HMAC signing and reliable recovery paths.

## 2. Foundational Theory
- Dynamic module semantics: Under Python 3.13 dataclass initialization and some import-time behaviors require the module object to exist in `sys.modules` prior to `exec_module`. We therefore pre-register the module name and object to allow dataclass resolution and avoid subtle import-time errors.
- Safety via sandboxing: Mutations are first written to a sandbox file and compiled and tested in-process (non-destructive). Only when behavioral checks pass do we atomically replace the main `wednesday_brain.py` with `os.replace` to avoid partial writes.
- Offline-first resilience: Systems that rely on optional cloud APIs must degrade gracefully. We choose a hard/soft gating approach in preflight: critical local dependencies (e.g., `numpy`, `psutil`, `sounddevice`) cause a hard-fail; optional cloud SDKs and missing API keys cause a soft-fail and set `offline_mode`.
- Provenance via HMAC: Source authenticity is enforced by appending a signature suffix to the brain file. The loader validates this signature before executing the code, and a trusted DB snapshot can restore signed brain artifacts.

## 3. System Architecture (high-level)
- `wednesday_core.py`: main runtime loop, preflight, sensors, mutation orchestration, brain loader.
- `wednesday_brain.py`: hot-swapped brain module exposing `build_brain()` and `WednesdayBrain.respond()`.
- `FieldStateDB` (SQLite): mutation ledger, replay blobs, snapshot store.
- `scripts/restore_brain.py`, `scripts/persist_keys.py`, `scripts/plot_sample.py`: utility scripts for recovery and artifact generation.
- `utils/plotting.py`: publication-grade plotting utilities.

## 4. Artifacts (what was produced)
- `wednesday_core.py` — runtime with `safely_reload_brain_module()` and preflight.
- `wednesday_brain.py` — restored, signed builder implementation present.
- `utils/plotting.py` and `outputs/figures/sandbox_performance.png`/`.pdf` — plotting artifacts demonstrating sandbox acceptance/rejection behavior.
- `scripts/restore_brain.py` — restores signed brain from DB and writes it atomically.
- `scripts/persist_keys.py` — persists API keys into the Windows environment using `setx` (non-privileged use).
- SQLite DB: `living_field_state.db` containing mutation logs, candidate blobs, and replay ledger.

## 5. Proven Claims and Evidence
Each claim below is accompanied by what was done to demonstrate it and where the evidence lives.

- Claim: Runtime boots and accepts live `mutate` commands.
  - Evidence: `wednesday_core.py` executed interactively; terminal logs show `mutate` runs and accepted version bumps (multiple observed). See runtime logs captured during test runs and entries in `living_field_state.db`.

- Claim: Hard/soft preflight gating works.
  - Evidence: `run_living_field_preflight()` inspects presence of required modules and keys; when cloud keys are missing, code sets `offline_mode` without aborting; if local critical packages are missing, preflight raises and halts. Verified by starting runtime with and without credentials and by temporarily uninstalling a critical package in a controlled venv.

- Claim: Safe dynamic reload under Python 3.13.
  - Evidence: Implemented `safely_reload_brain_module()` which pre-registers the module in `sys.modules` before `exec_module`. Verified by producing a brain that defines dataclasses and ensuring no import-time dataclass resolution errors occur in test reload cycles.

- Claim: Mutation sandbox + compile/behavioral validation prevents unsafe writes.
  - Evidence: Mutation writes to `field_sandbox.py`, performs `py_compile` and behavioral checks, and only on pass performs `os.replace(field_sandbox.py, wednesday_brain.py)`. Log entries and DB ledger show candidate evaluation statuses and acceptance timestamps.

- Claim: Provenance and recovery via HMAC-signed brain files.
  - Evidence: `scripts/restore_brain.py` retrieves a signed blob from DB and writes `wednesday_brain.py` with a `# wednesday-signature: <digest>` suffix. The loader rejects unsigned or incorrectly signed files; restore script was used to recover an empty/missing `wednesday_brain.py` during testing.

- Claim: Publication-grade plotting works offline.
  - Evidence: `utils/plotting.py` produces PNG/PDF outputs in `outputs/figures/` from local DB metrics; `scripts/plot_sample.py` executed successfully and wrote `sandbox_performance.png` (verified in workspace).

## 6. Problems Encountered & How We Overcame Them
- Problem: Dynamic exec under Python 3.13 caused dataclass and import-time resolution errors when reloading modules.
  - Fix: Pre-register the module in `sys.modules` and use `importlib.util.spec_from_file_location` with `spec.loader.exec_module(module)` after registration.

- Problem: Missing optional cloud SDKs or API keys caused crashes on startup.
  - Fix: Replace eager imports with guarded, lazy imports and implement `offline_mode` when cloud services are unavailable. Preflight distinguishes hard vs soft failures.

- Problem: `wednesday_brain.py` became empty or missing due to iterative mutation testing.
  - Fix: Add `scripts/restore_brain.py` to atomically restore the last known good signed blob from `living_field_state.db`. Loader enforces signature verification and refuses unsigned code.

- Problem: KeyError raising in telemetry when `psutil` missing or returning unexpected schema.
  - Fix: Make `MetabolicSensor.sample()` always return `cpu_percent` and `memory_percent` keys via fallbacks so downstream code does not KeyError.

- Problem: Risk of partial writes during live mutation acceptance.
  - Fix: Use atomic `os.replace()` from sandbox to production file and perform compile+behavioral validation beforehand.

## 7. Reproducibility & How-To (commands)
Setup a fresh venv and run the runtime and plotting sample (Windows example):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt  # ensure numpy, psutil, sounddevice, matplotlib
python scripts/restore_brain.py    # restore signed brain if needed
python wednesday_core.py           # interactive runtime; use 'mutate' to test pipeline
python scripts/plot_sample.py      # produces outputs/figures/sandbox_performance.png
```

If you want to disable live mutations and restart the runtime:

```powershell
setx WEDNESDAY_ENABLE_MUTATION 0
# Restart the runtime process
python wednesday_core.py
```

## 8. Key Files & Short Descriptions
- `wednesday_core.py`: runtime, preflight, loader, mutation orchestration.
- `wednesday_brain.py`: canonical brain module (hot-swapped); contains `build_brain()`.
- `scripts/restore_brain.py`: recovery tool for signed brain.
- `scripts/persist_keys.py`: persist environment keys (Windows `setx`).
- `utils/plotting.py`: figure generation for sandbox metrics.
- `living_field_state.db`: SQLite DB with mutation ledger and blobs.

## 9. Appendix — Mapping of Proofs to Artifacts
- Boot & mutate logs → runtime terminal output + DB ledger entries (timestamps & accepted version numbers).
- Preflight behavior → code in `run_living_field_preflight()` and startup logs showing offline/hybrid messages.
- Safe reload proof → `safely_reload_brain_module()` code and test reload cycles recorded in logs.
- Sandbox acceptance proof → sandbox candidate blobs, py_compile outputs, and `os.replace` acceptance log lines.
- Plotting proof → generated images in `outputs/figures/` and `scripts/plot_sample.py` execution record.

## 10. Next Steps & Recommendations
- Commit the produced artifacts and sign/rotate `WEDNESDAY_SIGNATURE_KEY` outside the repo (use a secret store).
- Add unit tests for `safely_reload_brain_module()`, `FieldStateDB.causal_memory_context()`, and mutation dry-run checks; integrate into CI.
- Add a non-destructive integration harness that runs the mutation sandbox in a reproducible container to demonstrate robustness at scale.

---

This file is intended to be a compact, reproducible narrative and artifact index for reviewers. If you want, I can (1) open a PR that commits these files, (2) add a small `tests/` harness and `requirements.txt`, or (3) format this content into a two-column IEEE-style PDF with figure embeds. Which would you like next?
