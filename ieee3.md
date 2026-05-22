# WEDNSDAY — Novelty & Breakthrough (ieee3)

## Short headline
WEDNSDAY demonstrates a practical, auditable way for a running system to evolve its own behavior safely: hot-swapping signed code while proving each change via sandboxed tests and an immutable local ledger.

## What makes this different (simple bullets)
- Live, safe code evolution: We let the running program accept and apply code changes ("mutations") while it runs, but only after those changes pass sandboxed compile and behavior checks.
- Provenance-first: Every accepted brain file is HMAC-signed and stored (with its test results) in the local DB so reviewers can audit exactly what ran and when.
- Offline-resilient operations: The system is usable without cloud services — telemetry, plotting, and mutation checks run locally so experiments continue even when APIs are unavailable.
- Python 3.13-safe hot-swap: We solved a modern import-time/dataclass gotcha by pre-registering the module in `sys.modules` before executing new code — avoiding subtle runtime failures.
- Atomic deployment: We use `os.replace()` to guarantee the brain file switch is atomic, preventing half-written code from ever being executed.

## Why this is a practical breakthrough (plain)
- Previous systems either required downtime to update code, lacked trustworthy audit trails, or relied on always-online cloud services.
- WEDNSDAY combines three hard-to-get properties at once: live updates, verifiable provenance, and offline-first robustness. Together they make safe experimental evolution practical for researchers and operators.

## Concrete example (very short)
1. Developer proposes a change via the runtime `mutate` command.
2. The change is written to `field_sandbox.py`, compiled, and subject to small behavior checks.
3. If checks pass, the change is signed and atomically swapped into `wednesday_brain.py`, and the event is appended to `living_field_state.db`.
4. If checks fail, the candidate is logged as rejected and never replaces the running brain.

## Why reviewers/readers should care
- Auditable experiments: Every behavioral change has a recorded artifact, signature, and test result.
- Safer continuous evolution: Teams can experiment faster without risking production corruption from partial writes or unsigned code.
- Portable and reproducible: The whole pipeline runs locally; results and figures can be reproduced without external services.

## Limitations & responsible framing
- This is an experimental platform — key management, hardened sandboxing (OS-level isolation), and CI integration remain for production use.
- The approach reduces risk but does not eliminate all forms of logic or adversarial errors; human review and stronger code vetting may still be required for high-assurance deployments.

## Impact and use-cases (short)
- Live research agents that evolve during experiments.
- Teaching environments for safe live-coding demonstrations.
- Small-scale robotics controllers where in-field updates must be atomic and auditable.

---
This simple summary captures what is novel and why it matters. Want me to (1) convert `ieee.md`+`ieee2.md`+`ieee3.md` into a single PDF, or (2) commit these files to a new git branch?