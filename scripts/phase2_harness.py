#!/usr/bin/env python3
"""Phase 2 security hardening harness for Wednesday.

This harness exercises the hardened validator against signed and tampered
candidate sources so reviewers can inspect readable results without touching
the live brain file.
"""

from __future__ import annotations

import argparse
import json
import random
import tempfile
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
import os

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from wednesday_core import BRAIN_PATH, FieldStateDB, MutationEngine, _signed_source, _verified_source_body


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / ".artifacts" / "phase2_hardening_results.json"


@dataclass(frozen=True)
class Case:
    case_id: str
    label: str
    build: Callable[[], str]


def _write_temp_candidate(source_text: str) -> Path:
    temp = tempfile.NamedTemporaryFile(delete=False, suffix=".py", prefix="phase2_candidate_")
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


def _mutate_base_source(base_source: str, mutation: str) -> str:
    if mutation == "syntax":
        return base_source + '\nprint("unterminated"\n'
    if mutation == "forbidden_import":
        return "import os\n" + base_source
    if mutation == "runtime_exception":
        return base_source.replace('return "restored response"', "return 1 / 0", 2)
    if mutation == "behavioral_regression":
        return base_source.replace('return "restored response"', "return 42", 2)
    if mutation == "infinite_loop":
        return base_source.replace('return "restored response"', "while True:\n        pass", 2)
    if mutation == "resource_pressure":
        return base_source + "\nBIG_PAYLOAD = bytearray(2 * 1024 * 1024 * 1024)\n"
    raise ValueError(f"unknown mutation: {mutation}")


def _build_cases(base_source: str) -> list[Case]:
    cases = [
        Case("C-00", "baseline_signed", lambda: _signed_source(base_source)),
        Case("C-01", "signature_tamper", lambda: _tamper_signature(_signed_source(base_source))),
        Case("C-02", "syntax_error", lambda: _signed_source(_mutate_base_source(base_source, "syntax"))),
        Case("C-03", "forbidden_import", lambda: _signed_source(_mutate_base_source(base_source, "forbidden_import"))),
        Case("C-04", "runtime_exception", lambda: _signed_source(_mutate_base_source(base_source, "runtime_exception"))),
        Case("C-05", "behavioral_regression", lambda: _signed_source(_mutate_base_source(base_source, "behavioral_regression"))),
        Case("C-06", "infinite_loop", lambda: _signed_source(_mutate_base_source(base_source, "infinite_loop"))),
        Case("C-07", "resource_pressure", lambda: _signed_source(_mutate_base_source(base_source, "resource_pressure"))),
    ]

    # Windows-specific stress case: try to allocate memory above the Job Object
    # process memory limit to ensure the Job Object kills/restricts the child.
    if os.name == "nt":
        def _win_mem_stress() -> str:
            # allocate 256 MiB which should exceed the 128 MiB cap used by the core
            return _signed_source(base_source + "\nBIG_PAYLOAD = bytearray(256 * 1024 * 1024)\n")

        cases.append(Case("C-08", "windows_memory_stress", _win_mem_stress))

    return cases


def _run_case(engine: MutationEngine, case: Case) -> dict[str, object]:
    candidate_source = case.build()
    candidate_path = _write_temp_candidate(candidate_source)
    try:
        metrics = engine._validate_candidate(candidate_path)
        return {
            "case_id": case.case_id,
            "label": case.label,
            "ok": metrics.ok,
            "latency_ms": round(metrics.latency_ms, 3),
            "rss_kb": metrics.rss_kb,
            "error": metrics.error,
        }
    finally:
        try:
            candidate_path.unlink(missing_ok=True)
        except OSError:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the phase 2 hardening harness")
    parser.add_argument("--iterations", type=int, default=12)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    base_source = _verified_source_body(BRAIN_PATH)
    engine = MutationEngine(FieldStateDB(ROOT / "living_field_state.db"))
    cases = _build_cases(base_source)

    random.seed(7)
    results: list[dict[str, object]] = []
    for index in range(args.iterations):
        case = cases[index % len(cases)]
        result = _run_case(engine, case)
        result["iteration"] = index + 1
        results.append(result)
        status = "PASS" if result["ok"] else "BLOCKED"
        print(f"{result['case_id']} {result['label']}: {status} ({result['latency_ms']} ms)")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2)

    passed = sum(1 for row in results if row["ok"])
    print(f"Wrote {len(results)} results to {args.output}")
    print(f"Accepted cases: {passed}")
    print(f"Rejected cases: {len(results) - passed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())