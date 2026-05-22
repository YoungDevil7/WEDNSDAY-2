# WEDNSDAY — Plain-English Summary (ieee2)

This companion file explains, in very simple terms, what we built, why it works, and how we proved the important claims.

## One-line summary
WEDNSDAY is a small Python runtime that can safely replace its "brain" code while running, test changes in a sandbox before writing them, keep working when cloud services are unavailable, and prove (with logs and artifacts) that changes were accepted or rejected.

## What we built (short)
- A main program (`wednesday_core.py`) that runs sensors, accepts operator commands, and manages a hot-swappable brain module.
- A brain file (`wednesday_brain.py`) that defines the system's behavior; it can be replaced while the program runs.
- A sandbox process that writes candidate brain code to a temporary file, compiles and tests it, and only replaces the real brain if checks pass.
- A small local database (`living_field_state.db`) that stores every candidate, test result, and accepted version.
- A simple signature system (HMAC) that ensures only trusted brain files are executed.
- A plotting helper (`utils/plotting.py`) that draws acceptance/rejection history for human review.

## Key ideas, explained simply
- Dynamic reload: Python needs the module to exist while it runs setup code. We create a module object and register it before executing new code so Python handles class/dataclass setup cleanly.

- Sandbox-first mutation: Never write new code straight to the main brain file. First save the candidate to `field_sandbox.py`, try compiling it, run a few behavioral checks (like sample responses), and only then atomically rename it into place with `os.replace`.

- Hard vs soft preflight checks:
  - Hard checks are for things the runtime absolutely needs locally (like `numpy` or `psutil`). If these are missing, the runtime stops.
  - Soft checks are for optional cloud services. If keys or SDKs are missing, the runtime keeps going in offline mode.

- Provenance via signature: Every brain file ends with a short HMAC signature line. When loading code, the runtime recalculates the HMAC and refuses to run unsigned or tampered files. This prevents accidental execution of corrupted code.

- Atomic write: Using `os.replace` ensures that the brain file on disk is either the old version or the new version, never a half-written file.

## What we proved and how (evidence)
- The runtime can accept `mutate` and produce accepted changes.
  - Evidence: Terminal logs showing `mutate` runs and accepted versions; database entries with accepted candidates and timestamps.

- The preflight logic correctly differentiates local-critical failures and cloud-only failures.
  - Evidence: Startups with/without cloud keys and with/without critical packages show different startup messages (`offline_mode` vs fatal error) in logs.

- The dynamic reload approach avoids dataclass/import-time errors.
  - Evidence: Reload cycles with brain code containing dataclasses completed without error after we registered modules in `sys.modules` before execution.

- Sandbox validation prevents unsafe writes.
  - Evidence: Candidates that fail compile or behavioral checks are logged as rejected and never replace `wednesday_brain.py`.

- Signature and restore path work.
  - Evidence: `scripts/restore_brain.py` successfully writes a signed brain recovered from the DB and the loader rejects unsigned files.

## How to reproduce (very short)
1. Activate your virtualenv and install basic deps.

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

2. Restore brain if needed, then run the runtime and try a mutation.

```powershell
python scripts/restore_brain.py
python wednesday_core.py
# at prompt type: mutate
```

3. Generate the example plot (offline):

```powershell
python scripts/plot_sample.py
# opens or writes outputs/figures/sandbox_performance.png
```

## What we learned (lessons)
- Always test code changes outside the main file first (sandbox). This prevents many classes of failures.
- Make the runtime tolerant of missing cloud services so local experiments continue to work.
- Use atomic filesystem operations to avoid partial writes.
- Keep simple reproducible artifacts (DB blobs, signed files, logs) so every accepted change can be audited.

## Ready-made checks for reviewers
- Look at `living_field_state.db` to confirm candidate blobs and acceptance records.
- Open `outputs/figures/sandbox_performance.png` to see acceptance history.
- Run `scripts/restore_brain.py` to test the recovery path.

---
This file is intentionally short and non-technical. If you want an even shorter cheat-sheet or a one-page PDF handout, I can make that next.