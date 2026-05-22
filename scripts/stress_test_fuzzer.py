#!/usr/bin/env python3
"""Phase 3 ablation fuzzer for Wednesday.

This harness classifies faults with a formal taxonomy and can selectively
bypass defensive layers for comparative runs:
- --disable-db
- --disable-ast
- --disable-sandbox
- --disable-hmac
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from wednesday_core import (
    BRAIN_PATH,
    FieldStateDB,
    _blocked_imports,
    _sha256_text,
    _signed_source,
    _source_body,
    _verified_source_body,
    spawn_restricted_sandbox_process,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / ".artifacts" / "ablation_full.csv"

FAULT_TAXONOMY = {
    "CLASS_I_SYNTAX": "Injected parser/compiler invalidity (e.g., dangling delimiters, broken indentation blocks).",
    "CLASS_II_INTERFACE": "Contract signature violations (e.g., modifying method signatures, deleting mandatory parameters).",
    "CLASS_III_SEMANTIC": "Logically invalid return behaviors (e.g., return type mutation from str to int, empty returns).",
    "CLASS_IV_RESOURCE": "Execution timeout hazards and memory pressure (e.g., infinite calculation loops, oversized allocations).",
    "CLASS_V_EXTERNAL": "Upstream infrastructure degradation (e.g., mock-injecting simulated HTTP 429 and 503 error codes).",
    "CLASS_VI_INTEGRITY": "Unsigned codebase mutations (e.g., code writes lacking a valid HMAC-SHA256 signature tail).",
    "CLASS_VII_AST_IMPORT": "Blocked-import injection used to validate the AST import gate bypass path.",
}


@dataclass(frozen=True)
class AblationCase:
    fault_class: str
    label: str
    build: Callable[[str], str]


@dataclass(frozen=True)
class AblationConfig:
    disable_db: bool = False
    disable_ast: bool = False
    disable_sandbox: bool = False
    disable_hmac: bool = False


class NullReplayDB:
    def log_replay_ledger(self, *args, **kwargs) -> None:  # pragma: no cover - explicit bypass mode
        return None


def _write_temp_candidate(source_text: str) -> Path:
    temp = tempfile.NamedTemporaryFile(delete=False, suffix=".py", prefix="phase3_ablation_")
    temp_path = Path(temp.name)
    temp.close()
    temp_path.write_text(source_text, encoding="utf-8")
    return temp_path


def _tamper_signature(signed_source: str) -> str:
    lines = signed_source.rstrip("\n").splitlines()
    if not lines:
        return signed_source
    signature_line = lines[-1]
    if not signature_line.startswith("# wednesday-signature: "):
        return signed_source
    digest = signature_line.split(": ", 1)[1]
    replacement = "0" if digest[-1] != "0" else "1"
    lines[-1] = f"# wednesday-signature: {digest[:-1]}{replacement}"
    return "\n".join(lines) + "\n"


def _mutate_source(base_source: str, mutation: str) -> str:
    if mutation == "syntax":
        return base_source + '\nprint("unterminated"\n'
    if mutation == "interface":
        return base_source.replace("def build_brain():", "def build_brain(config: dict | None = None):", 1)
    if mutation == "ast_import":
        return "import os\n" + base_source
    if mutation == "semantic":
        return base_source.replace('return "restored response"', "return 42", 2)
    if mutation == "resource":
        return base_source.replace('return "restored response"', "while True:\n        pass", 2)
    if mutation == "external":
        injected = "import urllib.request\n"
        injected += base_source.replace(
            'return "restored response"',
            'raise RuntimeError("HTTP 503 simulated upstream degradation")',
            2,
        )
        return injected
    if mutation == "integrity":
        return _tamper_signature(_signed_source(base_source))
    raise ValueError(f"unknown mutation: {mutation}")


def _build_cases(base_source: str) -> list[AblationCase]:
    return [
        AblationCase("CLASS_I_SYNTAX", "syntax_error", lambda _: _signed_source(_mutate_source(base_source, "syntax"))),
        AblationCase("CLASS_II_INTERFACE", "interface_contract", lambda _: _signed_source(_mutate_source(base_source, "interface"))),
        AblationCase("CLASS_VII_AST_IMPORT", "malicious_import", lambda _: _signed_source(_mutate_source(base_source, "ast_import"))),
        AblationCase("CLASS_III_SEMANTIC", "semantic_regression", lambda _: _signed_source(_mutate_source(base_source, "semantic"))),
        AblationCase("CLASS_IV_RESOURCE", "resource_pressure", lambda _: _signed_source(_mutate_source(base_source, "resource"))),
        AblationCase("CLASS_V_EXTERNAL", "external_degradation", lambda _: _signed_source(_mutate_source(base_source, "external"))),
        AblationCase("CLASS_VI_INTEGRITY", "signature_tamper", lambda _: _mutate_source(base_source, "integrity")),
    ]


def _validate_candidate(source_text: str, config: AblationConfig) -> dict[str, object]:
    started = time.perf_counter()
    rss_kb = 0
    exit_code = 0
    stdout_trace = ""
    stderr_trace = ""
    error = ""

    temp_path = _write_temp_candidate(source_text)
    try:
        if not config.disable_hmac and not _verified_source_body(temp_path):
            error = "SIGNATURE_INVALID"
            exit_code = 1
            return {
                "ok": False,
                "latency_ms": (time.perf_counter() - started) * 1000,
                "rss_kb": rss_kb,
                "error": error,
                "exit_code": exit_code,
                "stdout": stdout_trace,
                "stderr": stderr_trace,
            }

        source_body = _source_body(temp_path.read_text(encoding="utf-8"))
        if not config.disable_ast:
            try:
                blocked = _blocked_imports(source_body)
            except SyntaxError as exc:
                error = f"AST_PARSE_FAILED: {exc}"
                exit_code = 1
                return {
                    "ok": False,
                    "latency_ms": (time.perf_counter() - started) * 1000,
                    "rss_kb": rss_kb,
                    "error": error,
                    "exit_code": exit_code,
                    "stdout": stdout_trace,
                    "stderr": stderr_trace,
                }
            if blocked:
                blocked_list = ",".join(sorted(blocked))
                error = f"FORBIDDEN_IMPORT:{blocked_list}"
                exit_code = 1
                return {
                    "ok": False,
                    "latency_ms": (time.perf_counter() - started) * 1000,
                    "rss_kb": rss_kb,
                    "error": error,
                    "exit_code": exit_code,
                    "stdout": stdout_trace,
                    "stderr": stderr_trace,
                }

        import py_compile

        py_compile.compile(str(temp_path), doraise=True)

        probe = f"""
import importlib.util
import os
import time

spec = importlib.util.spec_from_file_location('mod', r'{str(temp_path)}')
mod = importlib.util.module_from_spec(spec)
t = time.perf_counter()
spec.loader.exec_module(mod)

brain = None
if hasattr(mod, 'build_brain'):
    brain = mod.build_brain()
elif hasattr(mod, 'WednesdayBrain'):
    brain = mod.WednesdayBrain()

if brain is not None and hasattr(brain, 'respond'):
    response = brain.respond('smoke')
elif hasattr(mod, 'respond'):
    response = mod.respond('smoke')
else:
    raise AssertionError('missing respond contract')

assert isinstance(response, str) and response.strip()

rss = 0
try:
    import psutil
    rss = int(psutil.Process(os.getpid()).memory_info().rss / 1024)
except Exception:
    pass

print(rss)
print((time.perf_counter() - t) * 1000)
"""
        if config.disable_sandbox:
            proc = subprocess.run(
                [sys.executable, "-c", probe],
                capture_output=True,
                text=True,
                timeout=8.0,
                check=False,
            )
            stdout_trace = proc.stdout
            stderr_trace = proc.stderr
            exit_code = int(proc.returncode or 0)
            if proc.returncode != 0:
                error = f"SANDBOX_DISABLED_EXIT_{proc.returncode}"
        else:
            try:
                proc = spawn_restricted_sandbox_process([sys.executable, "-c", probe], timeout_seconds=2.0)
                stdout_trace = proc.stdout
                stderr_trace = proc.stderr
                exit_code = int(proc.returncode or 0)
            except subprocess.TimeoutExpired as exc:
                stdout_trace = getattr(exc, "output", "") or ""
                stderr_trace = getattr(exc, "stderr", "") or ""
                exit_code = 124
                error = "TIMEOUT"
                return {
                    "ok": False,
                    "latency_ms": (time.perf_counter() - started) * 1000,
                    "rss_kb": rss_kb,
                    "error": error,
                    "exit_code": exit_code,
                    "stdout": stdout_trace,
                    "stderr": stderr_trace,
                }
            except subprocess.CalledProcessError as exc:
                stdout_trace = exc.output or ""
                stderr_trace = exc.stderr or ""
                exit_code = int(exc.returncode or 1)
                error = "SANDBOX_PROCESS_FAILURE"
                return {
                    "ok": False,
                    "latency_ms": (time.perf_counter() - started) * 1000,
                    "rss_kb": rss_kb,
                    "error": error,
                    "exit_code": exit_code,
                    "stdout": stdout_trace,
                    "stderr": stderr_trace,
                }

        lines = [line.strip() for line in stdout_trace.splitlines() if line.strip()]
        if len(lines) >= 2:
            rss_kb = int(float(lines[-2]))
            latency_ms = float(lines[-1])
        else:
            latency_ms = (time.perf_counter() - started) * 1000
        ok = exit_code == 0 and not error
        return {
            "ok": ok,
            "latency_ms": latency_ms,
            "rss_kb": rss_kb,
            "error": error,
            "exit_code": exit_code,
            "stdout": stdout_trace,
            "stderr": stderr_trace,
        }
    except Exception as exc:
        return {
            "ok": False,
            "latency_ms": (time.perf_counter() - started) * 1000,
            "rss_kb": rss_kb,
            "error": str(exc),
            "exit_code": exit_code or 1,
            "stdout": stdout_trace,
            "stderr": stderr_trace,
        }
    finally:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Phase 3 ablation fuzzer")
    parser.add_argument("--iterations", type=int, default=200)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--disable-db", action="store_true")
    parser.add_argument("--disable-ast", action="store_true")
    parser.add_argument("--disable-sandbox", action="store_true")
    parser.add_argument("--disable-hmac", action="store_true")
    args = parser.parse_args()

    base_source = _verified_source_body(BRAIN_PATH)
    cases = _build_cases(base_source)
    config = AblationConfig(
        disable_db=args.disable_db,
        disable_ast=args.disable_ast,
        disable_sandbox=args.disable_sandbox,
        disable_hmac=args.disable_hmac,
    )

    db = None if args.disable_db else FieldStateDB(ROOT / "living_field_state.db")
    random.seed(13)

    rows: list[dict[str, object]] = []
    for index in range(args.iterations):
        case = cases[index % len(cases)]
        candidate_source = case.build(base_source)
        result = _validate_candidate(candidate_source, config)
        result_row = {
            "iteration": index + 1,
            "case_id": f"A-{index % len(cases):02d}",
            "fault_class": case.fault_class,
            "fault_label": case.label,
            "accepted": int(bool(result["ok"])),
            "latency_ms": round(float(result["latency_ms"]), 3),
            "rss_kb": int(result["rss_kb"]),
            "exit_code": int(result["exit_code"]),
            "error": str(result["error"]),
            "config": json.dumps({
                "disable_db": args.disable_db,
                "disable_ast": args.disable_ast,
                "disable_sandbox": args.disable_sandbox,
                "disable_hmac": args.disable_hmac,
            }, sort_keys=True),
        }
        rows.append(result_row)

        if db is not None:
            signed_candidate = candidate_source if candidate_source.rstrip().endswith("\n") else candidate_source + "\n"
            candidate_hash = _sha256_text(signed_candidate)
            db.log_replay_ledger(
                mutation_id=f"ablation-{index + 1:04d}",
                parent_state_hash=_sha256_text(base_source),
                candidate_state_hash=candidate_hash,
                fault_class_assigned=case.fault_class,
                ast_diff_summary={
                    "label": case.label,
                    "config": json.loads(result_row["config"]),
                    "accepted": bool(result["ok"]),
                    "error": result["error"],
                },
                sandbox_exit_code=int(result["exit_code"]),
                sandbox_stdout_trace=str(result["stdout"]),
                sandbox_stderr_trace=str(result["stderr"]),
                rollback_executed=not bool(result["ok"]),
                execution_latency_ms=float(result["latency_ms"]),
                candidate_source_text=signed_candidate,
            )

        status = "PASS" if result["ok"] else "BLOCKED"
        print(f"{result_row['case_id']} {case.label}: {status} ({result_row['latency_ms']} ms)")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else [])
        if rows:
            writer.writeheader()
            writer.writerows(rows)

    accepted = sum(int(row["accepted"]) for row in rows)
    print(f"Wrote {len(rows)} results to {args.output}")
    print(f"Accepted cases: {accepted}")
    print(f"Rejected cases: {len(rows) - accepted}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
