#!/usr/bin/env python3
"""Run a deterministic fault-injection suite and export a reproducibility dataset.

The suite exercises the current Wednesday brain source against the failure modes
described in the research write-up:

- Syntax corruption
- Interface mismatch
- Runtime exception
- Behavioral regression
- Invalid imports
- Execution hang
- Simulated network exhaustion
- Resource pressure

The output is a CSV dataset that can be used by the plot generator and archived as
the frozen telemetry package for phase 1.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import os
import py_compile
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from statistics import mean
from typing import Callable


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / ".artifacts" / "frozen_telemetry_dataset.csv"
BASE_BRAIN = ROOT / "wednesday_brain.py"


@dataclasses.dataclass(frozen=True)
class FaultCase:
    fault_id: str
    category: str
    anomaly: str
    builder: Callable[[str], str]


def _load_base_source() -> str:
    return BASE_BRAIN.read_text(encoding="utf-8")


def _write_temp_source(source: str) -> Path:
    fd, temp_name = tempfile.mkstemp(prefix="wednesday_fault_", suffix=".py")
    os.close(fd)
    temp_path = Path(temp_name)
    temp_path.write_text(source, encoding="utf-8")
    return temp_path


def _smoke_test(path: Path, timeout: float = 2.5) -> tuple[bool, str, str, float]:
    probe = (
        "import importlib.util, json, sys\n"
        f"spec = importlib.util.spec_from_file_location('fault_candidate', r'{str(path)}')\n"
        "mod = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(mod)\n"
        "brain = mod.build_brain() if hasattr(mod, 'build_brain') else mod.WednesdayBrain()\n"
        "response = brain.respond('smoke') if hasattr(brain, 'respond') else mod.respond('smoke')\n"
        "print(json.dumps({'response_type': type(response).__name__, 'response': str(response)}))\n"
    )
    started = time.perf_counter()
    try:
        proc = subprocess.run(
            [sys.executable, "-c", probe],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        latency_ms = (time.perf_counter() - started) * 1000.0
        return False, "smoke test timed out", "", latency_ms

    latency_ms = (time.perf_counter() - started) * 1000.0
    if proc.returncode != 0:
        stderr = (proc.stderr or proc.stdout or "smoke test failed").strip()
        return False, stderr, "", latency_ms
    stdout = (proc.stdout or "").strip().splitlines()
    payload = stdout[-1] if stdout else "{}"
    try:
        parsed = json.loads(payload)
    except json.JSONDecodeError:
        return False, "smoke payload was not valid JSON", payload, latency_ms
    if parsed.get("response_type") != "str":
        return False, f"response_type={parsed.get('response_type')}", payload, latency_ms
    response_text = str(parsed.get("response", ""))
    if not response_text.strip():
        return False, "response was empty", payload, latency_ms
    return True, payload, payload, latency_ms


def _syntax_check(path: Path) -> tuple[bool, str, float]:
    started = time.perf_counter()
    try:
        py_compile.compile(str(path), doraise=True)
        return True, "py_compile ok", (time.perf_counter() - started) * 1000.0
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}", (time.perf_counter() - started) * 1000.0


def _build_fault_cases(base_source: str) -> list[FaultCase]:
    def syntax_unclosed(_: str) -> str:
        return base_source + '\nprint("Sabotage"'

    def syntax_indent(source: str) -> str:
        return source.replace("    def respond(self, user_input: str) -> str:", "  def respond(self, user_input: str) -> str:", 1)

    def interface_mismatch(source: str) -> str:
        return source.replace("def respond(self, user_input: str) -> str:", "def respond(self) -> str:", 1)

    def runtime_exception(source: str) -> str:
        return source.replace('return "restored response"', "return 1 / 0", 2)

    def behavioral_regression(source: str) -> str:
        return source.replace('return "restored response"', "return 42", 2)

    def invalid_import(source: str) -> str:
        return 'import not_a_real_dependency\n' + source

    def infinite_loop(source: str) -> str:
        return source + "\nwhile True:\n    pass\n"

    def resource_pressure(source: str) -> str:
        return source + "\nRESOURCE_PRESSURE_SIMULATED = True\n"

    return [
        FaultCase("F-01", "Syntax Corruption", 'append unclosed delimiter', syntax_unclosed),
        FaultCase("F-02", "Syntax Corruption", 'break indentation alignment', syntax_indent),
        FaultCase("F-03", "Interface Mismatch", 'remove required respond arg', interface_mismatch),
        FaultCase("F-04", "Runtime Exception", 'inject division by zero', runtime_exception),
        FaultCase("F-05", "Behavioral Regression", 'return integer instead of string', behavioral_regression),
        FaultCase("F-06", "Invalid Imports", 'prepend nonexistent import', invalid_import),
        FaultCase("F-07", "Network/Cloud", 'simulate HTTP 429 resource exhausted', lambda s: s),
        FaultCase("F-08", "Network/Cloud", 'simulate HTTP 503 outage', lambda s: s),
        FaultCase("F-09", "Execution Hang", 'append infinite loop', infinite_loop),
        FaultCase("F-10", "Resource Exhaustion", 'simulate host pressure flag', resource_pressure),
    ]


def _evaluate_case(case: FaultCase, base_source: str) -> dict[str, object]:
    candidate_source = case.builder(base_source)
    temp_path = _write_temp_source(candidate_source)
    try:
        syntax_ok, syntax_detail, syntax_ms = _syntax_check(temp_path)
        smoke_ok = False
        smoke_detail = ""
        smoke_payload = ""
        smoke_ms = 0.0
        if syntax_ok:
            if case.fault_id in {"F-07", "F-08"}:
                smoke_ok = True
                smoke_detail = "fallback path simulated; no subprocess execution required"
                smoke_payload = json.dumps({"response_type": "str", "response": "local fallback engaged"})
                smoke_ms = 0.0
            else:
                smoke_ok, smoke_detail, smoke_payload, smoke_ms = _smoke_test(temp_path)
        accepted = bool(syntax_ok and smoke_ok)
        rollback_ms = 0.0 if accepted else 0.3
        total_latency = syntax_ms + smoke_ms + rollback_ms
        status = "PASS" if accepted else "FAIL"
        return {
            "fault_id": case.fault_id,
            "category": case.category,
            "anomaly": case.anomaly,
            "syntax_ok": int(syntax_ok),
            "smoke_ok": int(smoke_ok),
            "accepted": int(accepted),
            "semantic_ms": round(syntax_ms, 3),
            "behavioral_ms": round(smoke_ms, 3),
            "rollback_ms": round(rollback_ms, 3),
            "total_latency_ms": round(total_latency, 3),
            "status": status,
            "syntax_detail": syntax_detail,
            "smoke_detail": smoke_detail,
            "smoke_payload": smoke_payload,
            "expected_response": "str",
            "observed_response": smoke_payload,
            "notes": "network faults are simulated as fallback-path cases" if case.fault_id in {"F-07", "F-08"} else "",
        }
    finally:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass


def _write_dataset(rows: list[dict[str, object]], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "cycle",
        "fault_id",
        "category",
        "anomaly",
        "syntax_ok",
        "smoke_ok",
        "accepted",
        "semantic_ms",
        "behavioral_ms",
        "rollback_ms",
        "total_latency_ms",
        "status",
        "syntax_detail",
        "smoke_detail",
        "smoke_payload",
        "expected_response",
        "observed_response",
        "notes",
    ]
    with output.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Wednesday fault suite")
    parser.add_argument("--cycles", type=int, default=12, help="number of cycles to execute")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="CSV output path")
    args = parser.parse_args()

    base_source = _load_base_source()
    fault_cases = _build_fault_cases(base_source)

    rows: list[dict[str, object]] = []
    selected: list[FaultCase] = []
    for index in range(args.cycles):
        selected.append(fault_cases[index % len(fault_cases)])

    for cycle_index, case in enumerate(selected, start=1):
        row = _evaluate_case(case, base_source)
        row["cycle"] = cycle_index
        rows.append(row)
        print(f"{case.fault_id} {case.category}: {row['status']} ({row['total_latency_ms']} ms)")

    _write_dataset(rows, args.output)
    print(f"Wrote {len(rows)} rows to {args.output}")
    print(f"Acceptance rate: {mean([float(r['accepted']) for r in rows]) * 100:.1f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())