"""Wednesday reflex arc (living field chassis, v3).

Core responsibilities:
1) Peripheral skin: asynchronous workspace + metabolic + acoustic sensing.
2) Chassis metabolism: event-gated mutation pipeline and robust rollback.
3) Sovereign memory matrix: SQLite persistence for every field ripple.
"""

from __future__ import annotations

import ast
import importlib
import importlib.util
import json
import hmac
import os
import py_compile
import hashlib
import queue
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import wave
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from affective_regulation import AffectiveRegulationLayer

try:
    import numpy as np
except Exception:  # pragma: no cover - handled by preflight
    np = None  # type: ignore[assignment]

try:
    import psutil
except Exception:  # pragma: no cover - handled by preflight
    psutil = None  # type: ignore[assignment]

try:
    import sounddevice as sd
except Exception:  # pragma: no cover - handled by preflight
    sd = None  # type: ignore[assignment]
try:
    from google import genai
    from google.genai import types
    from google.api_core import exceptions as google_exceptions
except Exception:  # pragma: no cover - optional dependency
    genai = None  # type: ignore[assignment]
    types = None  # type: ignore[assignment]
    google_exceptions = None  # type: ignore[assignment]

try:
    from openai import OpenAI
except Exception:  # pragma: no cover - optional dependency
    OpenAI = None  # type: ignore[assignment]

try:
    import anthropic
except Exception:  # pragma: no cover - optional dependency
    anthropic = None


BASE_DIR = Path(__file__).resolve().parent
BRAIN_PATH = BASE_DIR / "wednesday_brain.py"
DB_PATH = BASE_DIR / "living_field_state.db"
SANDBOX_PATH = BASE_DIR / "field_sandbox.py"
SIGNATURE_PREFIX = "# wednesday-signature: "
SIGNATURE_KEY = os.getenv("WEDNESDAY_SIGNATURE_KEY", "wednesday-local-signature-key-v1").encode("utf-8")
BLOCKED_IMPORTS = {"os", "sys", "socket", "ctypes", "subprocess"}


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _source_body(text: str) -> str:
    lines = text.splitlines()
    if lines and lines[-1].startswith(SIGNATURE_PREFIX):
        lines = lines[:-1]
    return "\n".join(lines).rstrip("\n")


def _signed_source(text: str) -> str:
    body = _source_body(text).rstrip("\n") + "\n"
    digest = hmac.new(SIGNATURE_KEY, body.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{body}{SIGNATURE_PREFIX}{digest}\n"


def _verify_signed_source(text: str) -> bool:
    lines = text.splitlines()
    if len(lines) < 2 or not lines[-1].startswith(SIGNATURE_PREFIX):
        return False
    body = "\n".join(lines[:-1]).rstrip("\n") + "\n"
    expected = hmac.new(SIGNATURE_KEY, body.encode("utf-8"), hashlib.sha256).hexdigest()
    provided = lines[-1][len(SIGNATURE_PREFIX) :].strip()
    return hmac.compare_digest(expected, provided)


def _verified_source_body(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if not _verify_signed_source(text):
        raise ValueError(f"invalid source signature: {path}")
    return _source_body(text)


def safely_reload_brain_module() -> Any:
    """
    Clears the interpreter module cache completely to force
    a hard disk read and verify the factory interface contract.
    """
    module_name = "wednesday_brain"

    # 1. Force absolute eviction from the Python internal symbol cache
    if module_name in sys.modules:
        try:
            del sys.modules[module_name]
        except Exception:
            pass

    try:
        # 2. Re-import the fresh source bytes directly from disk using a file spec
        spec = importlib.util.spec_from_file_location(module_name, BRAIN_PATH)
        if not spec or not spec.loader:
            raise ImportError("could not create import spec for wednesday_brain")
        mod = importlib.util.module_from_spec(spec)
        # register early so dataclasses and relative imports resolve under Python 3.13
        sys.modules[module_name] = mod
        spec.loader.exec_module(mod)

        # 3. Explicitly validate the factory boundary constraint
        if not hasattr(mod, "build_brain"):
            raise AttributeError("Critical: Factory function 'build_brain()' is missing from symbol table.")

        return mod
    except Exception as e:
        print(f"❌ [Loader Fault]: Dynamic signature validation failed: {e}")
        # Ensure we don't leave a broken module in sys.modules
        try:
            if module_name in sys.modules:
                del sys.modules[module_name]
        except Exception:
            pass
        return None


def _blocked_imports(source: str) -> set[str]:
    tree = ast.parse(source)
    blocked: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                base_name = alias.name.split(".", 1)[0]
                if base_name in BLOCKED_IMPORTS:
                    blocked.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            module_name = (node.module or "").split(".", 1)[0]
            if module_name in BLOCKED_IMPORTS:
                blocked.add(node.module or "")
    return blocked


def _limit_resources() -> None:
    if os.name == "nt":
        return
    import resource

    resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
    if hasattr(resource, "RLIMIT_AS"):
        memory_cap = 128 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (memory_cap, memory_cap))
    if hasattr(resource, "RLIMIT_NPROC"):
        resource.setrlimit(resource.RLIMIT_NPROC, (1, 1))


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def spawn_restricted_sandbox_process(command_list: list[str], timeout_seconds: float) -> subprocess.CompletedProcess[str]:
    if os.name != "nt":
        return subprocess.run(
            command_list,
            check=True,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            preexec_fn=_limit_resources,
        )

    import ctypes

    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
    JOB_OBJECT_LIMIT_ACTIVE_PROCESS = 0x00000008
    JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
    JOB_OBJECT_LIMIT_JOB_TIME = 0x00000004
    JobObjectExtendedLimitInformation = 9
    PROCESS_ALL_ACCESS = 0x1F0FFF

    class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", ctypes.c_uint32),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", ctypes.c_uint32),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", ctypes.c_uint32),
            ("SchedulingClass", ctypes.c_uint32),
        ]

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_uint64),
            ("WriteOperationCount", ctypes.c_uint64),
            ("OtherOperationCount", ctypes.c_uint64),
            ("ReadTransferCount", ctypes.c_uint64),
            ("WriteTransferCount", ctypes.c_uint64),
            ("OtherTransferCount", ctypes.c_uint64),
        ]

    class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoInfo", IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    kernel32 = ctypes.windll.kernel32
    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        raise OSError("CreateJobObjectW failed")

    limits = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
    limits.BasicLimitInformation.LimitFlags = (
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        | JOB_OBJECT_LIMIT_ACTIVE_PROCESS
        | JOB_OBJECT_LIMIT_PROCESS_MEMORY
        | JOB_OBJECT_LIMIT_JOB_TIME
    )
    limits.BasicLimitInformation.ActiveProcessLimit = 1
    limits.BasicLimitInformation.PerJobUserTimeLimit = 20_000_000  # 2 seconds in 100ns units
    limits.ProcessMemoryLimit = 128 * 1024 * 1024

    if kernel32.SetInformationJobObject(job, JobObjectExtendedLimitInformation, ctypes.byref(limits), ctypes.sizeof(limits)) == 0:
        kernel32.CloseHandle(job)
        raise OSError("SetInformationJobObject failed")

    proc = subprocess.Popen(command_list, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        proc_handle = kernel32.OpenProcess(PROCESS_ALL_ACCESS, False, proc.pid)
        if proc_handle:
            try:
                if kernel32.AssignProcessToJobObject(job, proc_handle) == 0:
                    proc.kill()
                    raise OSError("AssignProcessToJobObject failed")
            finally:
                kernel32.CloseHandle(proc_handle)
        else:
            proc.kill()
            raise OSError("OpenProcess failed for sandbox child")

        stdout, stderr = proc.communicate(timeout=timeout_seconds)
        if proc.returncode != 0:
            raise subprocess.CalledProcessError(proc.returncode, command_list, output=stdout, stderr=stderr)
        return subprocess.CompletedProcess(command_list, proc.returncode, stdout, stderr)
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, stderr = proc.communicate()
        raise subprocess.TimeoutExpired(command_list, timeout_seconds, output=stdout, stderr=stderr)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
        raise
    finally:
        kernel32.CloseHandle(job)


class FieldStateDB:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._init_schema()

    @contextmanager
    def _connect(self) -> sqlite3.Connection:
        # Enable WAL and reasonable synchronous settings for durability
        conn = sqlite3.connect(self.db_path, timeout=30)
        try:
            try:
                conn.execute("PRAGMA foreign_keys = ON")
                conn.execute("PRAGMA journal_mode = WAL")
                conn.execute("PRAGMA synchronous = NORMAL")
            except Exception:
                # best-effort; don't fail open if pragmas are unsupported
                pass
            yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS field_ripples (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    workspace_state TEXT NOT NULL,
                    metabolic_state TEXT NOT NULL,
                    architectural_mutation TEXT NOT NULL,
                    homeostatic_balance TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS evolution_branches (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    mutation_id TEXT,
                    timestamp TEXT NOT NULL,
                    branch_name TEXT NOT NULL,
                    parent_version TEXT NOT NULL,
                    candidate_version TEXT NOT NULL,
                    accepted INTEGER NOT NULL,
                    score REAL NOT NULL,
                    latency_ms REAL NOT NULL,
                    rss_kb INTEGER NOT NULL,
                    semantic_summary TEXT NOT NULL,
                    behavioral_summary TEXT NOT NULL,
                    environment_snapshot TEXT NOT NULL,
                    source_code TEXT NOT NULL,
                    failure_type TEXT
                )
                """
            )
            # Ensure mutation_id column exists for older DBs
            try:
                cols = [r[1] for r in conn.execute("PRAGMA table_info(evolution_branches)").fetchall()]
                if "mutation_id" not in cols:
                    conn.execute("ALTER TABLE evolution_branches ADD COLUMN mutation_id TEXT")
            except Exception:
                pass
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS causal_regressions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    mutation_type TEXT NOT NULL,
                    failure_type TEXT NOT NULL,
                    cpu_percent REAL NOT NULL,
                    memory_percent REAL NOT NULL,
                    latency_ms REAL NOT NULL,
                    rss_kb INTEGER NOT NULL,
                    branch_name TEXT NOT NULL,
                    semantic_summary TEXT NOT NULL,
                    environment_snapshot TEXT NOT NULL
                )
                """
            )
            conn.commit()

            # Create structured mutation metrics table
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS mutation_metrics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    mutation_id TEXT,
                    timestamp REAL,
                    semantic_ms REAL,
                    behavioral_ms REAL,
                    rollback_ms REAL,
                    total_latency_ms REAL,
                    accepted INTEGER,
                    regression_type TEXT,
                    parent_version TEXT,
                    candidate_version TEXT
                )
                """
            )
            conn.commit()

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS system_replay_ledger (
                    mutation_id TEXT PRIMARY KEY,
                    timestamp REAL,
                    parent_state_hash TEXT,
                    candidate_state_hash TEXT,
                    fault_class_assigned TEXT,
                    ast_diff_summary TEXT,
                    sandbox_exit_code INTEGER,
                    sandbox_stdout_trace TEXT,
                    sandbox_stderr_trace TEXT,
                    rollback_executed INTEGER,
                    execution_latency_ms REAL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS system_replay_blobs (
                    candidate_state_hash TEXT PRIMARY KEY,
                    candidate_source_text TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS affective_state_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp REAL NOT NULL,
                    internal_state TEXT NOT NULL,
                    affective_state TEXT NOT NULL,
                    value_formation TEXT NOT NULL,
                    salience TEXT NOT NULL,
                    memory TEXT NOT NULL,
                    goals TEXT NOT NULL,
                    reflection TEXT NOT NULL,
                    homeostasis TEXT NOT NULL,
                    identity TEXT NOT NULL,
                    regulation_actions TEXT NOT NULL
                )
                """
            )
            try:
                cols = [r[1] for r in conn.execute("PRAGMA table_info(affective_state_snapshots)").fetchall()]
                if "value_formation" not in cols:
                    conn.execute("ALTER TABLE affective_state_snapshots ADD COLUMN value_formation TEXT")
            except Exception:
                pass
            conn.commit()

    def log_ripple(
        self,
        workspace_state: dict[str, Any],
        metabolic_state: dict[str, Any],
        architectural_mutation: str,
        homeostatic_balance: dict[str, Any],
    ) -> None:
        signed_mutation = _signed_source(architectural_mutation)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO field_ripples (
                    timestamp,
                    workspace_state,
                    metabolic_state,
                    architectural_mutation,
                    homeostatic_balance
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    _now_iso(),
                    json.dumps(workspace_state, ensure_ascii=True),
                    json.dumps(metabolic_state, ensure_ascii=True),
                    signed_mutation,
                    json.dumps(homeostatic_balance, ensure_ascii=True),
                ),
            )
            conn.commit()

    def last_verified_brain(self) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT architectural_mutation
                FROM field_ripples
                WHERE json_extract(homeostatic_balance, '$.status') = 'SUCCESS'
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        if not row:
            return None
        candidate = row[0]
        return candidate if _verify_signed_source(candidate) else None

    def latest_baseline(self) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT homeostatic_balance
                FROM field_ripples
                WHERE json_extract(homeostatic_balance, '$.status') = 'SUCCESS'
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        if not row:
            return None
        try:
            return json.loads(row[0])
        except Exception:
            return None

    def log_branch_evaluation(
        self,
        branch_name: str,
        parent_version: str,
        candidate_version: str,
        accepted: bool,
        score: float,
        latency_ms: float,
        rss_kb: int,
        semantic_summary: dict[str, Any],
        behavioral_summary: dict[str, Any],
        environment_snapshot: dict[str, Any],
        source_code: str,
        failure_type: str | None = None,
        mutation_id: str | None = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO evolution_branches (
                    mutation_id,
                    timestamp,
                    branch_name,
                    parent_version,
                    candidate_version,
                    accepted,
                    score,
                    latency_ms,
                    rss_kb,
                    semantic_summary,
                    behavioral_summary,
                    environment_snapshot,
                    source_code,
                    failure_type
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mutation_id,
                    _now_iso(),
                    branch_name,
                    parent_version,
                    candidate_version,
                    int(accepted),
                    float(score),
                    float(latency_ms),
                    int(rss_kb),
                    json.dumps(semantic_summary, ensure_ascii=True),
                    json.dumps(behavioral_summary, ensure_ascii=True),
                    json.dumps(environment_snapshot, ensure_ascii=True),
                    source_code,
                    failure_type,
                ),
            )
            conn.commit()

    def log_causal_regression(
        self,
        mutation_type: str,
        failure_type: str,
        environment_snapshot: dict[str, Any],
        latency_ms: float,
        rss_kb: int,
        branch_name: str,
        semantic_summary: dict[str, Any],
    ) -> None:
        cpu_percent = float(environment_snapshot.get("metabolic", {}).get("cpu_percent", 0.0))
        memory_percent = float(environment_snapshot.get("metabolic", {}).get("memory_percent", 0.0))
        try:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO causal_regressions (
                        timestamp,
                        mutation_type,
                        failure_type,
                        cpu_percent,
                        memory_percent,
                        latency_ms,
                        rss_kb,
                        branch_name,
                        semantic_summary,
                        environment_snapshot
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        _now_iso(),
                        mutation_type,
                        failure_type,
                        cpu_percent,
                        memory_percent,
                        float(latency_ms),
                        int(rss_kb),
                        branch_name,
                        json.dumps(semantic_summary, ensure_ascii=True),
                        json.dumps(environment_snapshot, ensure_ascii=True),
                    ),
                )
                conn.commit()
        except Exception as e:
            try:
                import traceback

                tb = traceback.format_exc()
                print(f"[DB ERROR] log_causal_regression failed: {e}\n{tb}")
            except Exception:
                print(f"[DB ERROR] log_causal_regression failed: {e}")

    def log_mutation_metrics(
        self,
        mutation_id: str | None,
        semantic_ms: float,
        behavioral_ms: float,
        rollback_ms: float,
        total_latency_ms: float,
        accepted: bool,
        regression_type: str | None,
        parent_version: str,
        candidate_version: str,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO mutation_metrics (
                    mutation_id,
                    timestamp,
                    semantic_ms,
                    behavioral_ms,
                    rollback_ms,
                    total_latency_ms,
                    accepted,
                    regression_type,
                    parent_version,
                    candidate_version
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mutation_id,
                    time.time(),
                    float(semantic_ms),
                    float(behavioral_ms),
                    float(rollback_ms),
                    float(total_latency_ms),
                    int(accepted),
                    regression_type,
                    parent_version,
                    candidate_version,
                ),
            )
            conn.commit()

    def log_replay_ledger(
        self,
        mutation_id: str,
        parent_state_hash: str,
        candidate_state_hash: str,
        fault_class_assigned: str,
        ast_diff_summary: dict[str, Any],
        sandbox_exit_code: int,
        sandbox_stdout_trace: str,
        sandbox_stderr_trace: str,
        rollback_executed: bool,
        execution_latency_ms: float,
        candidate_source_text: str,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO system_replay_ledger (
                    mutation_id,
                    timestamp,
                    parent_state_hash,
                    candidate_state_hash,
                    fault_class_assigned,
                    ast_diff_summary,
                    sandbox_exit_code,
                    sandbox_stdout_trace,
                    sandbox_stderr_trace,
                    rollback_executed,
                    execution_latency_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mutation_id,
                    time.time(),
                    parent_state_hash,
                    candidate_state_hash,
                    fault_class_assigned,
                    json.dumps(ast_diff_summary, ensure_ascii=True),
                    int(sandbox_exit_code),
                    sandbox_stdout_trace,
                    sandbox_stderr_trace,
                    int(rollback_executed),
                    float(execution_latency_ms),
                ),
            )
            conn.execute(
                """
                INSERT OR REPLACE INTO system_replay_blobs (
                    candidate_state_hash,
                    candidate_source_text
                ) VALUES (?, ?)
                """,
                (candidate_state_hash, candidate_source_text),
            )
            conn.commit()

    def fetch_replay_ledger(self, mutation_id: str | None = None, limit: int = 1) -> list[dict[str, Any]]:
        query = "SELECT mutation_id, timestamp, parent_state_hash, candidate_state_hash, fault_class_assigned, ast_diff_summary, sandbox_exit_code, sandbox_stdout_trace, sandbox_stderr_trace, rollback_executed, execution_latency_ms FROM system_replay_ledger"
        params: tuple[Any, ...] = ()
        if mutation_id:
            query += " WHERE mutation_id = ?"
            params = (mutation_id,)
        query += " ORDER BY timestamp DESC LIMIT ?"
        params = params + (limit,)
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [
            {
                "mutation_id": row[0],
                "timestamp": row[1],
                "parent_state_hash": row[2],
                "candidate_state_hash": row[3],
                "fault_class_assigned": row[4],
                "ast_diff_summary": row[5],
                "sandbox_exit_code": row[6],
                "sandbox_stdout_trace": row[7],
                "sandbox_stderr_trace": row[8],
                "rollback_executed": row[9],
                "execution_latency_ms": row[10],
            }
            for row in rows
        ]

    def replay_blob(self, candidate_state_hash: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT candidate_source_text FROM system_replay_blobs WHERE candidate_state_hash = ?",
                (candidate_state_hash,),
            ).fetchone()
        return row[0] if row else None

    def log_affective_snapshot(self, snapshot: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO affective_state_snapshots (
                    timestamp,
                    internal_state,
                    affective_state,
                    value_formation,
                    salience,
                    memory,
                    goals,
                    reflection,
                    homeostasis,
                    identity,
                    regulation_actions
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    float(snapshot.get("timestamp", time.time())),
                    json.dumps(snapshot.get("internal_state", {}), ensure_ascii=True),
                    json.dumps(snapshot.get("affective_state", {}), ensure_ascii=True),
                    json.dumps(snapshot.get("value_formation", {}), ensure_ascii=True),
                    json.dumps(snapshot.get("salience", {}), ensure_ascii=True),
                    json.dumps(snapshot.get("memory", {}), ensure_ascii=True),
                    json.dumps(snapshot.get("goals", {}), ensure_ascii=True),
                    json.dumps(snapshot.get("reflection", {}), ensure_ascii=True),
                    json.dumps(snapshot.get("homeostasis", {}), ensure_ascii=True),
                    json.dumps(snapshot.get("identity", {}), ensure_ascii=True),
                    json.dumps(snapshot.get("regulation_actions", []), ensure_ascii=True),
                ),
            )
            conn.commit()

    def recent_affective_snapshots(self, limit: int = 16) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT timestamp, internal_state, affective_state, value_formation, salience, memory, goals, reflection, homeostasis, identity, regulation_actions
                FROM affective_state_snapshots
                ORDER BY id DESC
                LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
        snapshots: list[dict[str, Any]] = []
        for row in rows:
            snapshots.append(
                {
                    "timestamp": row[0],
                    "internal_state": json.loads(row[1]) if row[1] else {},
                    "affective_state": json.loads(row[2]) if row[2] else {},
                    "value_formation": json.loads(row[3]) if row[3] else {},
                    "salience": json.loads(row[4]) if row[4] else {},
                    "memory": json.loads(row[5]) if row[5] else {},
                    "goals": json.loads(row[6]) if row[6] else {},
                    "reflection": json.loads(row[7]) if row[7] else {},
                    "homeostasis": json.loads(row[8]) if row[8] else {},
                    "identity": json.loads(row[9]) if row[9] else {},
                    "regulation_actions": json.loads(row[10]) if row[10] else [],
                }
            )
        return snapshots


def _attempt_restore_from_db(db: FieldStateDB) -> bool:
    """Try to retrieve the last verified brain from the DB and write it to disk.

    Returns True if a candidate was written, False otherwise.
    """
    try:
        candidate = db.last_verified_brain()
        if not candidate:
            return False
        # candidate is already signed by design of log_ripple
        BRAIN_PATH.write_text(candidate, encoding="utf-8")
        return True
    except Exception:
        return False

    def causal_memory_context(self, cpu_floor: float = 65.0, memory_floor: float = 65.0) -> list[dict[str, Any]]:
        """Return recent causal regression records above provided CPU/memory floors.

        This is a minimal implementation to provide the mutation engine with
        context when the more advanced analytics table is not populated.
        """
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT timestamp, failure_type, cpu_percent, memory_percent, latency_ms, rss_kb, semantic_summary, environment_snapshot FROM causal_regressions WHERE cpu_percent >= ? OR memory_percent >= ? ORDER BY id DESC LIMIT 32",
                (float(cpu_floor), float(memory_floor)),
            ).fetchall()
        results: list[dict[str, Any]] = []
        for r in rows:
            try:
                sem = json.loads(r[6]) if r[6] else {}
            except Exception:
                sem = {}
            try:
                env = json.loads(r[7]) if r[7] else {}
            except Exception:
                env = {}
            results.append(
                {
                    "timestamp": r[0],
                    "failure_type": r[1],
                    "cpu_percent": float(r[2] or 0.0),
                    "memory_percent": float(r[3] or 0.0),
                    "latency_ms": float(r[4] or 0.0),
                    "rss_kb": int(r[5] or 0),
                    "semantic_summary": sem,
                    "environment_snapshot": env,
                }
            )
        return results


class WorkspaceSensor:
    def __init__(self, root: Path) -> None:
        self.root = root
        self._last_snapshot: dict[str, Any] | None = None

    def _python_files(self) -> list[Path]:
        return [p for p in self.root.rglob("*.py") if p.is_file()]

    def _dir_bytes(self) -> int:
        total = 0
        for p in self.root.rglob("*"):
            if p.is_file():
                try:
                    total += p.stat().st_size
                except OSError:
                    continue
        return total

    def _git_log(self) -> str:
        try:
            proc = subprocess.run(
                ["git", "log", "-1", "--oneline"],
                cwd=str(self.root),
                capture_output=True,
                text=True,
                timeout=1.2,
                check=False,
            )
            return (proc.stdout or "").strip() or "no-git-signal"
        except Exception:
            return "no-git-signal"

    def sample(self) -> tuple[dict[str, Any], bool]:
        py_files = self._python_files()
        mtimes = {}
        for p in py_files:
            try:
                mtimes[str(p.relative_to(self.root))] = p.stat().st_mtime_ns
            except OSError:
                continue

        current = {
            "timestamp": time.time(),
            "python_file_count": len(py_files),
            "python_file_mtimes": mtimes,
            "directory_bytes": self._dir_bytes(),
            "git_log": self._git_log(),
        }

        changed = False
        if self._last_snapshot is not None:
            changed = (
                current["python_file_mtimes"] != self._last_snapshot["python_file_mtimes"]
                or current["directory_bytes"] != self._last_snapshot["directory_bytes"]
                or current["git_log"] != self._last_snapshot["git_log"]
            )
            current["directory_bytes_delta"] = current["directory_bytes"] - self._last_snapshot["directory_bytes"]
            current["python_files_changed"] = int(
                len(set(current["python_file_mtimes"].items()) ^ set(self._last_snapshot["python_file_mtimes"].items()))
            )
        else:
            current["directory_bytes_delta"] = 0
            current["python_files_changed"] = 0

        self._last_snapshot = current
        return current, changed


class MetabolicSensor:
    def sample(self) -> dict[str, Any]:
        if psutil is None:
            return {
                "timestamp": time.time(),
                "cpu_percent": 0.0,
                "cpu_freq_current": None,
                "cpu_freq_max": None,
                "memory_percent": 0.0,
                "memory_available": 0,
                "memory_total": 0,
            }
        cpu_freq = psutil.cpu_freq()
        vm = psutil.virtual_memory()
        return {
                "timestamp": time.time(),
                "cpu_percent": psutil.cpu_percent(interval=None),
            "cpu_freq_current": cpu_freq.current if cpu_freq else None,
                "cpu_freq_max": cpu_freq.max if cpu_freq else None,
                "memory_percent": vm.percent,
                "memory_available": vm.available,
                "memory_total": vm.total,
            }


class AcousticSkin:
    def __init__(self, threshold: float = 0.08, cooldown_seconds: float = 2.0) -> None:
        self.sample_rate = 16000
        self.channels = 1
        self.dtype = "float32"
        self.blocksize = 1600
        self.threshold = threshold
        self.cooldown_seconds = cooldown_seconds

        self._lock = threading.Lock()
        self._stream: sd.InputStream | None = None
        self._last_trigger_time = 0.0
        self._amp_history: list[float] = []
        self._recording = False
        self._chunks: list[np.ndarray] = []
        self._events: queue.Queue[dict[str, Any]] = queue.Queue()
        api_key = os.getenv("OPENAI_API_KEY")
        self._openai = OpenAI(api_key=api_key) if api_key else None

    def _callback(self, indata: np.ndarray, frames: int, time_info: Any, status: Any) -> None:
        if status:
            return
        amplitude = float(np.abs(indata).mean())
        with self._lock:
            self._amp_history.append(amplitude)
            self._amp_history = self._amp_history[-80:]

            now = time.time()
            if amplitude >= self.threshold and (now - self._last_trigger_time) >= self.cooldown_seconds:
                self._recording = True
                self._chunks.clear()
                self._last_trigger_time = now
            if self._recording:
                self._chunks.append(indata.copy())
                # Capture approximately 2.2 seconds after threshold trip for fast command snippets.
                if len(self._chunks) >= int((2.2 * self.sample_rate) / self.blocksize):
                    payload = np.concatenate(self._chunks, axis=0)
                    self._recording = False
                    self._chunks.clear()
                    self._events.put({"timestamp": now, "audio": payload})

    def start(self) -> None:
        if self._stream is not None:
            return
        self._stream = sd.InputStream(
            samplerate=self.sample_rate,
            channels=self.channels,
            dtype=self.dtype,
            blocksize=self.blocksize,
            callback=self._callback,
        )
        self._stream.start()

    def stop(self) -> None:
        if self._stream is None:
            return
        self._stream.stop()
        self._stream.close()
        self._stream = None

    def sample_wavefront(self) -> dict[str, Any]:
        if np is None:
            return {
                "timestamp": time.time(),
                "amplitude_peak": 0.0,
                "amplitude_avg": 0.0,
                "voice_triggered": False,
            }
        with self._lock:
            peak = max(self._amp_history) if self._amp_history else 0.0
            avg = (sum(self._amp_history) / len(self._amp_history)) if self._amp_history else 0.0
        return {
            "timestamp": time.time(),
            "amplitude_peak": round(peak, 6),
            "amplitude_avg": round(avg, 6),
            "voice_triggered": not self._events.empty(),
        }

    def poll_transcription(self) -> str | None:
        if not self._openai:
            return None
        try:
            event = self._events.get_nowait()
        except queue.Empty:
            return None
        wav_path = Path(tempfile.gettempdir()) / f"wednesday_field_{int(event['timestamp'] * 1000)}.wav"
        self._write_wav(wav_path, event["audio"])
        try:
            with wav_path.open("rb") as fh:
                text = self._openai.audio.transcriptions.create(
                    model="whisper-1",
                    file=fh,
                    response_format="text",
                )
            return str(text).strip()
        finally:
            try:
                wav_path.unlink(missing_ok=True)
            except OSError:
                pass

    def speak(self, text: str, voice: str = "onyx") -> Path:
        if not self._openai:
            raise RuntimeError("OPENAI_API_KEY is required for TTS")
        out_path = Path(tempfile.gettempdir()) / f"wednesday_tts_{int(time.time() * 1000)}.wav"
        speech = self._openai.audio.speech.create(
            model="tts-1",
            voice=voice,
            input=text,
            response_format="wav",
        )
        speech.stream_to_file(str(out_path))
        self._play_wav(out_path)
        return out_path

    def _write_wav(self, path: Path, frames: np.ndarray) -> None:
        if np is None:
            raise RuntimeError("numpy is required for WAV encoding")
        pcm = np.clip(frames, -1.0, 1.0)
        pcm_i16 = (pcm * 32767).astype(np.int16)
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(self.channels)
            wf.setsampwidth(2)
            wf.setframerate(self.sample_rate)
            wf.writeframes(pcm_i16.tobytes())

    def _play_wav(self, path: Path) -> None:
        if sd is None:
            raise RuntimeError("sounddevice is required for audio playback")
        with wave.open(str(path), "rb") as wf:
            channels = wf.getnchannels()
            fr = wf.getframerate()
            payload = wf.readframes(wf.getnframes())
        data = np.frombuffer(payload, dtype=np.int16)
        if channels > 1:
            data = data.reshape(-1, channels)
        sd.play(data, fr)
        sd.wait()


@dataclass(slots=True)
class LivingFieldPreflight:
    offline_mode: bool
    api_matrix: dict[str, bool]
    critical_ok: bool
    messages: list[str]


def _has_git() -> bool:
    try:
        proc = subprocess.run(
            ["git", "--version"],
            capture_output=True,
            text=True,
            timeout=1.0,
            check=False,
        )
        return proc.returncode == 0
    except Exception:
        return False


def run_living_field_preflight() -> LivingFieldPreflight:
    """Evaluate local readiness and separate hard failures from soft offline mode."""

    print("🖤 [Preflight]: Initializing sensory skin diagnostics...")

    critical_dependencies = ["numpy", "psutil", "sounddevice"]
    messages: list[str] = []
    critical_ok = True

    for module_name in critical_dependencies:
        try:
            __import__(module_name)
            messages.append(f"critical module ok: {module_name}")
        except ImportError:
            critical_ok = False
            messages.append(f"fatal missing critical module: {module_name}")

    if not critical_ok:
        print("❌ [FATAL COMPONENT CRASH]: Core neural receptor missing.")
        print("💾 [Fix]: Run 'pip install numpy psutil sounddevice' before resuscitation.")
        raise SystemExit(1)

    try:
        from dotenv import load_dotenv
    except Exception:
        load_dotenv = None  # type: ignore[assignment]

    if load_dotenv:
        load_dotenv()

    api_matrix = {
        "GEMINI": bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")),
        "OPENAI": bool(os.getenv("OPENAI_API_KEY")),
        "ANTHROPIC": bool(os.getenv("ANTHROPIC_API_KEY")),
    }

    is_fully_offline = not any(api_matrix.values())
    print("-" * 50)
    if is_fully_offline:
        print("🌙 [System Mode]: CLOUD SENSORS OFFLINE. Entering Sovereign Deep Hibernation.")
        print("   -> Wednesday will rely strictly on local SQLite memory and local syntax checks.")
    else:
        print("⚡ [System Mode]: HYBRID METABOLISM ACTIVE. Cloud neural clusters connected.")
        for api_name, active in api_matrix.items():
            status_symbol = "🟢 Connected" if active else "🟡 Severed"
            print(f"   - {api_name} Layer: {status_symbol}")
    print("-" * 50)

    messages.append(f"offline_mode={is_fully_offline}")
    return LivingFieldPreflight(
        offline_mode=is_fully_offline,
        api_matrix=api_matrix,
        critical_ok=True,
        messages=messages,
    )


@dataclass(slots=True)
class ValidationMetrics:
    ok: bool
    latency_ms: float
    rss_kb: int
    error: str
    exit_code: int = 0
    stdout_trace: str = ""
    stderr_trace: str = ""


@dataclass(slots=True)
class MutationOutcome:
    accepted: bool
    version: str
    reason: str
    branch_name: str = ""
    score: float = 0.0


@dataclass(slots=True)
class SemanticDiffSummary:
    status: str
    added_functions: list[str]
    removed_functions: list[str]
    modified_functions: list[str]
    added_classes: list[str]
    removed_classes: list[str]
    modified_classes: list[str]
    tracking_changes: list[str]
    personality_changes: list[str]
    syntax_failure: str
    summary_lines: list[str]


@dataclass(slots=True)
class BranchCandidate:
    branch_name: str
    source: str
    plan: dict[str, Any]
    mutation_id: str | None = None


@dataclass(slots=True)
class BranchEvaluation:
    branch_name: str
    candidate_version: str
    semantic: SemanticDiffSummary
    metrics: ValidationMetrics
    behavioral_summary: dict[str, Any]
    score: float
    accepted: bool
    failure_type: str
    source: str
    mutation_id: str | None = None


class BrainSemanticAnalyzer:
    def __init__(self, baseline_source: str, candidate_source: str) -> None:
        self.baseline_source = baseline_source
        self.candidate_source = candidate_source

    def _signature(self, node: ast.AST) -> str:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = node.args
            positional = [arg.arg for arg in getattr(args, "posonlyargs", [])] + [arg.arg for arg in args.args]
            defaults = len(args.defaults)
            kwonly = [arg.arg for arg in args.kwonlyargs]
            returns = ast.unparse(node.returns) if getattr(node, "returns", None) is not None else "None"
            return f"({','.join(positional)}|defaults={defaults}|kwonly={','.join(kwonly)})->{returns}"
        if isinstance(node, ast.ClassDef):
            bases = ",".join(ast.unparse(base) for base in node.bases) if node.bases else "object"
            return f"bases={bases}"
        return ast.dump(node, include_attributes=False)

    def _extract_profile(self, source: str) -> dict[str, Any]:
        try:
            tree = ast.parse(source)
        except SyntaxError as exc:
            return {
                "syntax_error": f"{exc.msg} (line {exc.lineno}, col {exc.offset})",
                "functions": {},
                "classes": {},
                "tracking_structures": None,
                "personality_fields": {},
            }

        functions: dict[str, str] = {}
        classes: dict[str, dict[str, str]] = {}
        tracking_structures: Any = None
        personality_fields: dict[str, Any] = {}

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions[node.name] = self._signature(node)
            elif isinstance(node, ast.ClassDef):
                methods: dict[str, str] = {}
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        methods[child.name] = self._signature(child)
                classes[node.name] = methods
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "TRACKING_STRUCTURES":
                        try:
                            tracking_structures = ast.literal_eval(node.value)
                        except Exception:
                            tracking_structures = ast.dump(node.value, include_attributes=False)
                    if isinstance(target, ast.Name) and target.id == "VERSION":
                        try:
                            personality_fields["VERSION"] = ast.literal_eval(node.value)
                        except Exception:
                            personality_fields["VERSION"] = ast.dump(node.value, include_attributes=False)

        try:
            tree_dump = ast.dump(tree, include_attributes=False)
        except Exception:
            tree_dump = ""

        personality_fields["tree_hash"] = hashlib.sha256(tree_dump.encode("utf-8")).hexdigest()
        return {
            "syntax_error": None,
            "functions": functions,
            "classes": classes,
            "tracking_structures": tracking_structures,
            "personality_fields": personality_fields,
        }

    def summarize(self) -> SemanticDiffSummary:
        baseline = self._extract_profile(self.baseline_source)
        candidate = self._extract_profile(self.candidate_source)

        baseline_error = baseline.get("syntax_error")
        candidate_error = candidate.get("syntax_error")
        if baseline_error:
            lines = [f"Structural syntax failure in baseline: {baseline_error}"]
            return SemanticDiffSummary(
                status="BASELINE_SYNTAX_FAILURE",
                added_functions=[],
                removed_functions=[],
                modified_functions=[],
                added_classes=[],
                removed_classes=[],
                modified_classes=[],
                tracking_changes=[],
                personality_changes=[],
                syntax_failure=str(baseline_error),
                summary_lines=lines,
            )
        if candidate_error:
            lines = [f"Structural syntax failure in candidate: {candidate_error}"]
            return SemanticDiffSummary(
                status="CANDIDATE_SYNTAX_FAILURE",
                added_functions=[],
                removed_functions=[],
                modified_functions=[],
                added_classes=[],
                removed_classes=[],
                modified_classes=[],
                tracking_changes=[],
                personality_changes=[],
                syntax_failure=str(candidate_error),
                summary_lines=lines,
            )

        baseline_functions = baseline["functions"]
        candidate_functions = candidate["functions"]
        baseline_classes = baseline["classes"]
        candidate_classes = candidate["classes"]

        added_functions = sorted(set(candidate_functions) - set(baseline_functions))
        removed_functions = sorted(set(baseline_functions) - set(candidate_functions))
        modified_functions = sorted(
            name for name in set(baseline_functions) & set(candidate_functions) if baseline_functions[name] != candidate_functions[name]
        )

        added_classes = sorted(set(candidate_classes) - set(baseline_classes))
        removed_classes = sorted(set(baseline_classes) - set(candidate_classes))
        modified_classes: list[str] = []
        for name in sorted(set(baseline_classes) & set(candidate_classes)):
            if baseline_classes[name] != candidate_classes[name]:
                modified_classes.append(name)

        tracking_changes: list[str] = []
        baseline_tracking = baseline.get("tracking_structures")
        candidate_tracking = candidate.get("tracking_structures")
        if baseline_tracking != candidate_tracking:
            tracking_changes.append("TRACKING_STRUCTURES changed")

        personality_changes: list[str] = []
        baseline_personality = baseline.get("personality_fields") or {}
        candidate_personality = candidate.get("personality_fields") or {}
        if baseline_personality.get("VERSION") != candidate_personality.get("VERSION"):
            personality_changes.append(
                f"VERSION {baseline_personality.get('VERSION')} -> {candidate_personality.get('VERSION')}"
            )

        summary_lines: list[str] = []
        if modified_functions:
            summary_lines.append(f"Mutation detected: modified functions {', '.join(modified_functions)}")
        if added_functions:
            summary_lines.append(f"Mutation detected: added functions {', '.join(added_functions)}")
        if removed_functions:
            summary_lines.append(f"Mutation detected: removed functions {', '.join(removed_functions)}")
        if modified_classes:
            summary_lines.append(f"Mutation detected: modified classes {', '.join(modified_classes)}")
        if added_classes:
            summary_lines.append(f"Mutation detected: added classes {', '.join(added_classes)}")
        if removed_classes:
            summary_lines.append(f"Mutation detected: removed classes {', '.join(removed_classes)}")
        if tracking_changes:
            summary_lines.append("Mutation detected: TRACKING_STRUCTURES changed")
        if personality_changes:
            summary_lines.append(f"Mutation detected: personality fields changed ({'; '.join(personality_changes)})")
        if not summary_lines:
            summary_lines.append("Mutation detected: no structural change; candidate is behaviorally equivalent at the AST level")

        return SemanticDiffSummary(
            status="OK",
            added_functions=added_functions,
            removed_functions=removed_functions,
            modified_functions=modified_functions,
            added_classes=added_classes,
            removed_classes=removed_classes,
            modified_classes=modified_classes,
            tracking_changes=tracking_changes,
            personality_changes=personality_changes,
            syntax_failure="",
            summary_lines=summary_lines,
        )


class MutationEngine:
    def __init__(self, db: FieldStateDB) -> None:
        self.db = db
        self.gemini_model = os.getenv("WEDNESDAY_GEMINI_MODEL", "gemini-2.5-flash")
        self.gpt_model = os.getenv("WEDNESDAY_GPT_MODEL", "gpt-4o")
        self.claude_model = os.getenv("WEDNESDAY_CLAUDE_MODEL", "claude-3-5-sonnet-latest")

        gem_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        self._gemini = genai.Client(api_key=gem_key) if gem_key and genai else None
        self._openai = OpenAI(api_key=os.getenv("OPENAI_API_KEY")) if os.getenv("OPENAI_API_KEY") and OpenAI else None
        self._anthropic = (
            anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
            if anthropic and os.getenv("ANTHROPIC_API_KEY")
            else None
        )

    def _extract_version(self, source: str) -> str:
        m = re.search(r'^VERSION\s*=\s*["\']([^"\']+)["\']', source, flags=re.MULTILINE)
        return m.group(1) if m else "0.0.0"

    def _next_version(self, version: str) -> str:
        parts = version.split(".")
        while len(parts) < 3:
            parts.append("0")
        try:
            major, minor, patch = map(int, parts[:3])
            return f"{major}.{minor}.{patch + 1}"
        except ValueError:
            return "3.0.1"

    def _generate_local_candidate_branch(self, source: str, target_version: str) -> str:
        """
        Generate a local mutation candidate when cloud APIs are unavailable.
        Applies deterministic, rule-based modifications to the source code.
        This fallback ensures that the AST analyzer and regression tests can
        still run even during API outages.
        """
        candidate = re.sub(
            r'^VERSION\s*=\s*["\']([^"\']+)["\']',
            f'VERSION = "{target_version}"',
            source,
            flags=re.MULTILINE,
        )
        
        # Add marker to track that this was locally generated
        marker = "# local-deterministic-fallback"
        if marker not in candidate:
            candidate += f"\n\n{marker}\n"
        
        # Add a comment documenting the fallback trigger
        fallback_note = (
            f"# [Metabolism]: Local mutation engine activated at {_now_iso()}\n"
            "# This is a deterministic local fallback due to cloud API unavailability.\n"
        )
        
        # Insert the note after the version bump
        if "# local-deterministic-fallback" in candidate:
            parts = candidate.split("# local-deterministic-fallback")
            candidate = parts[0] + fallback_note + "# local-deterministic-fallback" + parts[1]
        
        return candidate

    def _generate_mutation_id(self, branch_name: str) -> str:
        ts = time.strftime("%Y%m%d")
        rand = hashlib.sha1(f"{branch_name}-{time.time()}".encode("utf-8")).hexdigest()[:8].upper()
        return f"BR-{ts}-{rand}"

    def _safety_settings_block_none(self) -> list[types.SafetySetting]:
        if types is None:
            return []
        category_harassment = (
            getattr(types.HarmCategory, "HARM_CATEGORY_HARASSMENT", None)
            if hasattr(types, "HarmCategory")
            else "HARM_CATEGORY_HARASSMENT"
        )
        category_dangerous = (
            getattr(types.HarmCategory, "HARM_CATEGORY_DANGEROUS_CONTENT", None)
            if hasattr(types, "HarmCategory")
            else "HARM_CATEGORY_DANGEROUS_CONTENT"
        )
        block_none = (
            getattr(types.HarmBlockThreshold, "BLOCK_NONE", None)
            if hasattr(types, "HarmBlockThreshold")
            else "BLOCK_NONE"
        )
        return [
            types.SafetySetting(category=category_harassment, threshold=block_none),
            types.SafetySetting(category=category_dangerous, threshold=block_none),
        ]

    def _gemini_ingest(self, brain_source: str, wavefront: dict[str, Any]) -> str:
        if not self._gemini or types is None:
            return "🟡 [Metabolism]: Gemini unavailable; using local heuristics only."
        
        prompt = (
            "Analyze this living-field telemetry and Python brain source for non-blocking optimization opportunities. "
            "Focus on robust error handling, low-latency paths, and preserving behavior contracts. "
            "Return concise technical findings only.\n\n"
            f"Wavefront: {json.dumps(wavefront, ensure_ascii=True)}\n\n"
            f"Source:\n{brain_source}"
        )
        
        try:
            response = self._gemini.models.generate_content(
                model=self.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                    temperature=0.15,
                    safety_settings=self._safety_settings_block_none(),
                ),
            )
            try:
                return (getattr(response, "text", "") or "").strip()
            except Exception as exc:
                return f"Gemini fallback engaged due to {type(exc).__name__}: {exc}. Using local heuristics only."
        except Exception as exc:
            exc_type = type(exc).__name__
            exc_msg = str(exc)
            
            # Check for rate-limiting or resource exhaustion errors
            is_rate_limit = (
                "429" in exc_msg or 
                "RESOURCE_EXHAUSTED" in exc_msg or
                "ResourceExhausted" in exc_type or
                "quota" in exc_msg.lower() or
                "rate_limit" in exc_msg.lower()
            )
            is_network_error = (
                "503" in exc_msg or
                "SERVICE_UNAVAILABLE" in exc_msg or
                "network" in exc_msg.lower() or
                "connection" in exc_msg.lower() or
                "timeout" in exc_msg.lower()
            )
            
            if is_rate_limit or is_network_error:
                fallback_msg = (
                    f"🟡 [Metabolism]: Cloud API exhausted ({exc_type}). "
                    "Diverting to Local Mutation Engine."
                )
                print(fallback_msg)
                return fallback_msg
            else:
                # For other exceptions, return a generic fallback message
                return f"🟡 [Metabolism]: Gemini exception ({exc_type}). Using local heuristics only."

    def _gpt_plan(self, analysis: str, next_version: str) -> dict[str, Any]:
        if not self._openai:
            return {
                "target_version": next_version,
                "must_keep": ["respond", "TRACKING_STRUCTURES", "build_brain", "self_test"],
                "changes": [
                    "tighten exception handling",
                    "keep deterministic fallback",
                    "avoid import-time side effects",
                ],
            }

        # If analysis contains fallback indicators, return a minimalist plan
        if "🟡 [Metabolism]" in analysis or "local" in analysis.lower():
            return {
                "target_version": next_version,
                "must_keep": ["respond", "TRACKING_STRUCTURES", "build_brain", "self_test"],
                "changes": [
                    "local mutation fallback active",
                    "preserve core response logic",
                    "maintain behavioral contracts",
                ],
                "validation_focus": ["behavioral_regression"],
            }

        schema_hint = {
            "target_version": "string",
            "must_keep": ["string"],
            "changes": ["string"],
            "validation_focus": ["string"],
        }
        completion = self._openai.chat.completions.create(
            model=self.gpt_model,
            temperature=0.0,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Convert analysis into rigid JSON checklist for code mutation. "
                        f"Schema shape: {json.dumps(schema_hint, ensure_ascii=True)}"
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Target version should be >= {next_version}. "
                        "Must preserve function respond and tracking structures.\n"
                        f"Analysis:\n{analysis}"
                    ),
                },
            ],
        )
        raw = (completion.choices[0].message.content or "{}").strip()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {
                "target_version": next_version,
                "must_keep": ["respond", "TRACKING_STRUCTURES", "build_brain", "self_test"],
                "changes": ["repair invalid planner JSON fallback"],
            }

    def _claude_synthesize(self, brain_source: str, plan: dict[str, Any]) -> str:
        target_version = str(plan.get("target_version") or "3.0.1")
        if not self._anthropic:
            return self._local_mutation_fallback(brain_source, target_version)

        prompt = (
            "Rewrite this Python module with the provided plan. "
            "Return ONLY Python code, no markdown. "
            "Hard constraints: preserve respond(), TRACKING_STRUCTURES, build_brain(), self_test(); "
            "increment VERSION; no import-time I/O/processes.\n\n"
            f"Plan JSON:\n{json.dumps(plan, ensure_ascii=True)}\n\n"
            f"Current source:\n{brain_source}"
        )
        msg = self._anthropic.messages.create(
            model=self.claude_model,
            max_tokens=4096,
            temperature=0.2,
            system="You are a strict Python refactoring engine.",
            messages=[{"role": "user", "content": prompt}],
        )
        text_blocks = [block.text for block in msg.content if getattr(block, "type", None) == "text"]
        out = "\n".join(text_blocks).strip()
        if out.startswith("```"):
            out = out.strip("`")
            out = out.replace("python", "", 1).strip()
        return out

    def _local_mutation_fallback(self, source: str, target_version: str) -> str:
        bumped = re.sub(
            r'^VERSION\s*=\s*["\']([^"\']+)["\']',
            f'VERSION = "{target_version}"',
            source,
            flags=re.MULTILINE,
        )
        marker = "# local-mutation-fallback"
        if marker not in bumped:
            bumped += f"\n\n{marker}\n"
        return bumped

    def _semantic_diff(self, baseline_source: str, candidate_source: str) -> SemanticDiffSummary:
        analyzer = BrainSemanticAnalyzer(baseline_source, candidate_source)
        return analyzer.summarize()

    def _print_semantic_summary(self, semantic: SemanticDiffSummary, branch_name: str) -> None:
        print(f"[{branch_name}] AST semantic summary: {semantic.status}")
        for line in semantic.summary_lines:
            print(f"[{branch_name}] {line}")

    def _validate_candidate(self, path: Path) -> ValidationMetrics:
        started = time.perf_counter()
        rss_kb = 0
        try:
            source_text = path.read_text(encoding="utf-8")
            if not _verify_signed_source(source_text):
                return ValidationMetrics(False, (time.perf_counter() - started) * 1000, rss_kb, "SIGNATURE_INVALID", exit_code=1)

            source_body = _source_body(source_text)
            try:
                blocked = _blocked_imports(source_body)
            except SyntaxError as exc:
                return ValidationMetrics(False, (time.perf_counter() - started) * 1000, rss_kb, f"AST_PARSE_FAILED: {exc}", exit_code=1)

            if blocked:
                blocked_list = ",".join(sorted(blocked))
                return ValidationMetrics(False, (time.perf_counter() - started) * 1000, rss_kb, f"FORBIDDEN_IMPORT:{blocked_list}", exit_code=1)

            py_compile.compile(str(path), doraise=True)
            probe = f"""
import importlib.util
import os
import time

spec = importlib.util.spec_from_file_location('mod', r'{str(path)}')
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
            proc = spawn_restricted_sandbox_process([sys.executable, "-c", probe], timeout_seconds=2.0)
            lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
            if len(lines) >= 2:
                rss_kb = int(float(lines[-2]))
                latency_ms = float(lines[-1])
            else:
                latency_ms = (time.perf_counter() - started) * 1000
            return ValidationMetrics(True, latency_ms, rss_kb, "", exit_code=int(proc.returncode or 0), stdout_trace=proc.stdout, stderr_trace=proc.stderr)
        except subprocess.TimeoutExpired as exc:
            return ValidationMetrics(False, (time.perf_counter() - started) * 1000, rss_kb, "TIMEOUT", exit_code=124, stdout_trace=getattr(exc, "output", "") or "", stderr_trace=getattr(exc, "stderr", "") or "")
        except subprocess.CalledProcessError as exc:
            return ValidationMetrics(False, (time.perf_counter() - started) * 1000, rss_kb, traceback.format_exc(), exit_code=int(exc.returncode or 1), stdout_trace=exc.output or "", stderr_trace=exc.stderr or "")
        except Exception:
            return ValidationMetrics(False, (time.perf_counter() - started) * 1000, rss_kb, traceback.format_exc(), exit_code=1)

    def _candidate_pool(self, source: str, plan: dict[str, Any], next_version: str, is_fallback_mode: bool = False) -> list[BranchCandidate]:
        variants: list[tuple[str, dict[str, Any]]] = [
            ("primary", plan),
            (
                "behavior_guarded",
                {
                    **plan,
                    "validation_focus": list(dict.fromkeys([*(plan.get("validation_focus") or []), "behavioral_regression"])),
                },
            ),
            (
                "density_guarded",
                {
                    **plan,
                    "validation_focus": list(dict.fromkeys([*(plan.get("validation_focus") or []), "token_economy"])),
                },
            ),
        ]

        pool: list[BranchCandidate] = []
        
        # In fallback mode, use local generation instead of Claude synthesis
        if is_fallback_mode:
            for branch_name, variant_plan in variants:
                candidate = self._generate_local_candidate_branch(source, next_version)
                if branch_name != "primary" and f"# branch:{branch_name}" not in candidate:
                    candidate = candidate.rstrip() + f"\n\n# branch:{branch_name}\n"
                mutation_id = self._generate_mutation_id(branch_name)
                pool.append(BranchCandidate(branch_name=branch_name, source=candidate, plan=variant_plan, mutation_id=mutation_id))
        else:
            for branch_name, variant_plan in variants:
                candidate = self._claude_synthesize(source, variant_plan)
                if not candidate.strip():
                    candidate = self._local_mutation_fallback(source, next_version)
                if branch_name != "primary" and f"# branch:{branch_name}" not in candidate:
                    candidate = candidate.rstrip() + f"\n\n# branch:{branch_name}\n"
                mutation_id = self._generate_mutation_id(branch_name)
                pool.append(BranchCandidate(branch_name=branch_name, source=candidate, plan=variant_plan, mutation_id=mutation_id))
        return pool

    def _run_behavioral_regression(
        self,
        path: Path,
        baseline_metrics: ValidationMetrics,
        branch_name: str,
        semantic: SemanticDiffSummary,
    ) -> tuple[bool, dict[str, Any], ValidationMetrics, str]:
        probe = (
            "import importlib.util\n"
            "import json\n"
            "import os\n"
            "import sys\n"
            "import time\n\n"
            "try:\n"
            "    import psutil\n"
            "except Exception:\n"
            "    psutil = None\n\n"
            "candidate_path = r'''" + str(path).replace('\\', '\\\\') + "'''\n"
            "start = time.perf_counter()\n"
            "spec = importlib.util.spec_from_file_location('wednesday_candidate_runtime', candidate_path)\n"
            "if spec is None or spec.loader is None:\n"
            "    raise RuntimeError('module spec resolution failed')\n"
            "module = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(module)\n\n"
            "issues = []\n"
            "pass_count = 0\n"
            "total_checks = 4\n\n"
            "if hasattr(module, 'WednesdayBrain'):\n"
            "    pass_count += 1\n"
            "else:\n"
            "    issues.append('missing_WednesdayBrain')\n\n"
            "if hasattr(module, 'build_brain'):\n"
            "    pass_count += 1\n"
            "else:\n"
            "    issues.append('missing_build_brain')\n\n"
            "brain = None\n"
            "if hasattr(module, 'build_brain'):\n"
            "    try:\n"
            "        brain = module.build_brain()\n"
            "        pass_count += 1\n"
            "    except Exception as exc:\n"
            "        issues.append('build_brain_failed:' + type(exc).__name__)\n"
            "        total_checks += 1\n"
            "else:\n"
            "    issues.append('build_brain_unavailable')\n\n"
            "response_text = ''\n"
            "if brain is not None:\n"
            "    try:\n"
            "        response_text = brain.respond('test')\n"
            "        if isinstance(response_text, str) and response_text.strip():\n"
            "            pass_count += 1\n"
            "        else:\n"
            "            issues.append('respond_schema_invalid')\n"
            "    except Exception as exc:\n"
            "        issues.append('respond_runtime_error:' + type(exc).__name__)\n"
            "else:\n"
            "    issues.append('brain_not_constructed')\n\n"
            "rss_kb = 0\n"
            "if psutil is not None:\n"
            "    try:\n"
            "        rss_kb = int(psutil.Process(os.getpid()).memory_info().rss / 1024)\n"
            "    except Exception:\n"
            "        rss_kb = 0\n\n"
            "latency_ms = (time.perf_counter() - start) * 1000\n"
            "payload = {\n"
            "    'branch_name': " + json.dumps(branch_name) + ",\n"
            "    'response_preview': response_text[:80],\n"
            "    'pass_count': pass_count,\n"
            "    'total_checks': total_checks,\n"
            "    'issues': issues,\n"
            "    'latency_ms': latency_ms,\n"
            "    'rss_kb': rss_kb,\n"
            "    'schema_ok': isinstance(response_text, str),\n"
            "}\n"
            "print(json.dumps(payload))\n"
        )
        proc = subprocess.run(
            [sys.executable, "-c", probe],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode != 0:
            failure = (proc.stderr or proc.stdout or "behavioral subprocess failed").strip()
            metrics = ValidationMetrics(False, baseline_metrics.latency_ms * 2.0, baseline_metrics.rss_kb, failure)
            summary = {
                "pass_count": 0,
                "total_checks": 4,
                "issues": ["subprocess_failure"],
                "schema_ok": False,
            }
            return False, summary, metrics, failure

        try:
            payload = json.loads((proc.stdout.splitlines()[-1] if proc.stdout.splitlines() else "{}").strip())
        except Exception as exc:
            metrics = ValidationMetrics(False, baseline_metrics.latency_ms * 2.0, baseline_metrics.rss_kb, str(exc))
            summary = {"pass_count": 0, "total_checks": 4, "issues": ["invalid_regression_payload"], "schema_ok": False}
            return False, summary, metrics, "invalid regression payload"

        latency_ms = float(payload.get("latency_ms", 0.0))
        rss_kb = int(payload.get("rss_kb", 0))
        behavior_ok = int(payload.get("pass_count", 0)) >= int(payload.get("total_checks", 4))
        within_latency = latency_ms <= (baseline_metrics.latency_ms * 1.15 if baseline_metrics.latency_ms > 0 else latency_ms)
        within_memory = (
            rss_kb <= int(max(1, baseline_metrics.rss_kb) * 1.15)
            if baseline_metrics.rss_kb > 0
            else True
        )
        ok = behavior_ok and within_latency and within_memory and bool(payload.get("schema_ok", False))
        failure = ""
        if not behavior_ok:
            failure = "BEHAVIORAL_REGRESSION_FAIL"
        elif not within_latency or not within_memory:
            failure = "PERFORMANCE_REGRESSION_FAIL"

        metrics = ValidationMetrics(ok, latency_ms, rss_kb, failure)
        summary = {
            "pass_count": int(payload.get("pass_count", 0)),
            "total_checks": int(payload.get("total_checks", 4)),
            "issues": payload.get("issues", []),
            "schema_ok": bool(payload.get("schema_ok", False)),
            "response_preview": payload.get("response_preview", ""),
            "latency_delta_pct": round(((latency_ms - baseline_metrics.latency_ms) / baseline_metrics.latency_ms * 100.0), 4)
            if baseline_metrics.latency_ms > 0
            else 0.0,
            "memory_delta_pct": round(((rss_kb - baseline_metrics.rss_kb) / baseline_metrics.rss_kb * 100.0), 4)
            if baseline_metrics.rss_kb > 0
            else 0.0,
        }
        return ok, summary, metrics, failure

    def _score_branch(
        self,
        source: str,
        metrics: ValidationMetrics,
        behavioral_summary: dict[str, Any],
        baseline_metrics: ValidationMetrics,
        baseline_source: str,
    ) -> float:
        baseline_tokens = max(1, len(re.findall(r"\w+|[^\w\s]", baseline_source)))
        candidate_tokens = max(1, len(re.findall(r"\w+|[^\w\s]", source)))
        density_score = min(1.0, baseline_tokens / candidate_tokens)

        if baseline_metrics.latency_ms > 0:
            latency_score = min(1.0, baseline_metrics.latency_ms / max(metrics.latency_ms, 0.001))
        else:
            latency_score = 1.0 if metrics.ok else 0.0

        pass_count = int(behavioral_summary.get("pass_count", 0))
        total_checks = max(1, int(behavioral_summary.get("total_checks", 1)))
        pass_rate = pass_count / total_checks

        return round((latency_score * 45.0) + (density_score * 20.0) + (pass_rate * 35.0), 4)

    def _classify_failure(self, metrics: ValidationMetrics, wavefront: dict[str, Any]) -> str:
        cpu_percent = float(wavefront.get("metabolic", {}).get("cpu_percent", 0.0))
        memory_percent = float(wavefront.get("metabolic", {}).get("memory_percent", 0.0))
        if metrics.ok:
            return ""
        if cpu_percent >= 65.0 or memory_percent >= 65.0:
            return "HIGH_LOAD_BEHAVIORAL_REGRESSION" if metrics.error == "BEHAVIORAL_REGRESSION_FAIL" else "HIGH_LOAD_PERFORMANCE_REGRESSION"
        return metrics.error or "REGRESSION_FAIL"

    def _evaluate_branch(
        self,
        branch: BranchCandidate,
        baseline_source: str,
        baseline_metrics: ValidationMetrics,
        wavefront: dict[str, Any],
    ) -> BranchEvaluation:
        SANDBOX_PATH.write_text(_signed_source(branch.source), encoding="utf-8")
        # Measure semantic analysis time
        sem_start = time.perf_counter()
        semantic = self._semantic_diff(baseline_source, branch.source)
        sem_ms = (time.perf_counter() - sem_start) * 1000.0
        self._print_semantic_summary(semantic, branch.branch_name)

        if semantic.status.endswith("SYNTAX_FAILURE"):
            behavioral_summary = {"pass_count": 0, "total_checks": 4, "issues": [semantic.syntax_failure], "schema_ok": False}
            metrics = ValidationMetrics(False, baseline_metrics.latency_ms * 2.0, baseline_metrics.rss_kb, semantic.syntax_failure)
            failure_type = semantic.status
            score = 0.0
            return BranchEvaluation(branch.branch_name, self._extract_version(branch.source), semantic, metrics, behavioral_summary, score, False, failure_type, branch.source, branch.mutation_id)

        compile_metrics = self._validate_candidate(SANDBOX_PATH)
        if not compile_metrics.ok:
            behavioral_summary = {"pass_count": 0, "total_checks": 4, "issues": [compile_metrics.error], "schema_ok": False}
            failure_type = compile_metrics.error or "SYNTAX_VALIDATION_FAIL"
            score = 0.0
            return BranchEvaluation(branch.branch_name, self._extract_version(branch.source), semantic, compile_metrics, behavioral_summary, score, False, failure_type, branch.source, branch.mutation_id)
        # Measure behavioral regression time
        beh_start = time.perf_counter()
        regression_ok, behavioral_summary, regression_metrics, failure_hint = self._run_behavioral_regression(
            SANDBOX_PATH,
            baseline_metrics,
            branch.branch_name,
            semantic,
        )
        beh_ms = (time.perf_counter() - beh_start) * 1000.0
        # Attach timing metrics
        behavioral_summary.setdefault("timings", {})
        behavioral_summary["timings"]["semantic_ms"] = round(sem_ms, 3)
        behavioral_summary["timings"]["behavioral_ms"] = round(beh_ms, 3)
        stable = regression_ok and self._trajectory_constraints_hold(baseline_source, branch.source)[0]
        failure_type = self._classify_failure(regression_metrics, wavefront) if not stable else ""
        score = self._score_branch(branch.source, regression_metrics, behavioral_summary, baseline_metrics, baseline_source) if stable else 0.0
        accepted = stable

        if regression_metrics.error and not failure_type:
            failure_type = regression_metrics.error
        if failure_hint and not failure_type:
            failure_type = failure_hint

        return BranchEvaluation(
            branch_name=branch.branch_name,
            candidate_version=self._extract_version(branch.source),
            semantic=semantic,
            metrics=regression_metrics,
            behavioral_summary=behavioral_summary,
            score=score,
            accepted=accepted,
            failure_type=failure_type,
            source=branch.source,
            mutation_id=branch.mutation_id,
        )

    def _causal_prompt_context(self, wavefront: dict[str, Any]) -> str:
        patterns = self.db.causal_memory_context(
            cpu_floor=float(os.getenv("WEDNESDAY_CAUSAL_CPU_FLOOR", "65")),
            memory_floor=float(os.getenv("WEDNESDAY_CAUSAL_RAM_FLOOR", "65")),
        )
        if not patterns:
            return "No causal regression history above threshold."
        payload = {
            "wavefront": wavefront,
            "patterns": patterns[:8],
            "instruction": "Avoid mutation shapes correlated with the failure types above.",
        }
        return json.dumps(payload, ensure_ascii=True)

    def _trajectory_constraints_hold(self, baseline_source: str, candidate_source: str) -> tuple[bool, str]:
        required_tokens = ["def respond(", "TRACKING_STRUCTURES", "def build_brain(", "def self_test("]
        for token in required_tokens:
            if token not in candidate_source:
                return False, f"missing required token: {token}"

        if len(candidate_source.strip()) < int(len(baseline_source.strip()) * 0.55):
            return False, "candidate shrank below manifold threshold"

        return True, "ok"

    def _purge_and_restore(self) -> bool:
        try:
            BRAIN_PATH.write_text("", encoding="utf-8")
        except Exception:
            pass
        snapshot = self.db.last_verified_brain()
        if not snapshot:
            return False
        restore_path = BASE_DIR / "field_restore.py"
        start = time.perf_counter()
        restore_path.write_text(_signed_source(snapshot), encoding="utf-8")
        os.replace(restore_path, BRAIN_PATH)
        restore_ms = (time.perf_counter() - start) * 1000.0
        print(f"[Metabolism] Rollback restore time: {restore_ms:.3f} ms")
        return restore_ms

    def mutate_once(self, wavefront: dict[str, Any], baseline: dict[str, Any] | None) -> MutationOutcome:
        raw_source = BRAIN_PATH.read_text(encoding="utf-8")
        current_version = self._extract_version(_source_body(raw_source))
        baseline_metrics = self._validate_candidate(BRAIN_PATH)
        if not baseline_metrics.ok:
            self.db.log_ripple(
                wavefront["workspace"],
                wavefront["metabolic"],
                raw_source,
                {
                    "status": "FAILED",
                    "reason": "baseline_invalid",
                    "error": baseline_metrics.error,
                },
            )
            self._purge_and_restore()
            return MutationOutcome(False, current_version, "baseline invalid")

        source = _verified_source_body(BRAIN_PATH)
        next_version = self._next_version(current_version)

        analysis = self._gemini_ingest(source, wavefront)
        
        # Detect if we're in fallback mode (Cloud API exhausted or unavailable)
        is_fallback_mode = "🟡 [Metabolism]" in analysis or "local" in analysis.lower()
        
        if is_fallback_mode:
            print(f"[FALLBACK_MODE]: Gemini API unavailable. Switching to local mutation engine.")
        
        causal_context = self._causal_prompt_context(wavefront)
        analysis = f"{analysis}\n\nCausal memory context:\n{causal_context}"
        plan = self._gpt_plan(analysis, next_version)
        candidate_pool = self._candidate_pool(source, plan, next_version, is_fallback_mode=is_fallback_mode)

        evaluations: list[BranchEvaluation] = []
        for branch in candidate_pool:
            evaluation = self._evaluate_branch(branch, source, baseline_metrics, wavefront)
            evaluations.append(evaluation)
            self.db.log_branch_evaluation(
                branch_name=branch.branch_name,
                parent_version=current_version,
                candidate_version=evaluation.candidate_version,
                accepted=evaluation.accepted,
                score=evaluation.score,
                latency_ms=evaluation.metrics.latency_ms,
                rss_kb=evaluation.metrics.rss_kb,
                semantic_summary={
                    "status": evaluation.semantic.status,
                    "added_functions": evaluation.semantic.added_functions,
                    "removed_functions": evaluation.semantic.removed_functions,
                    "modified_functions": evaluation.semantic.modified_functions,
                    "added_classes": evaluation.semantic.added_classes,
                    "removed_classes": evaluation.semantic.removed_classes,
                    "modified_classes": evaluation.semantic.modified_classes,
                    "tracking_changes": evaluation.semantic.tracking_changes,
                    "personality_changes": evaluation.semantic.personality_changes,
                    "syntax_failure": evaluation.semantic.syntax_failure,
                },
                behavioral_summary=evaluation.behavioral_summary,
                environment_snapshot=wavefront,
                source_code=branch.source,
                failure_type=evaluation.failure_type or None,
                mutation_id=branch.mutation_id,
            )
            # Record structured mutation metrics (timings are in behavioral_summary)
            timings = evaluation.behavioral_summary.get("timings", {}) if isinstance(evaluation.behavioral_summary, dict) else {}
            semantic_ms = float(timings.get("semantic_ms", 0.0))
            behavioral_ms = float(timings.get("behavioral_ms", 0.0))
            rollback_ms = 0.0
            total_latency = semantic_ms + behavioral_ms + rollback_ms
            self.db.log_mutation_metrics(
                mutation_id=branch.mutation_id,
                semantic_ms=semantic_ms,
                behavioral_ms=behavioral_ms,
                rollback_ms=rollback_ms,
                total_latency_ms=total_latency,
                accepted=evaluation.accepted,
                regression_type=evaluation.failure_type or None,
                parent_version=current_version,
                candidate_version=evaluation.candidate_version,
            )
            if not evaluation.accepted and evaluation.failure_type:
                self.db.log_causal_regression(
                    mutation_type=branch.branch_name,
                    failure_type=evaluation.failure_type,
                    environment_snapshot=wavefront,
                    latency_ms=evaluation.metrics.latency_ms,
                    rss_kb=evaluation.metrics.rss_kb,
                    branch_name=branch.branch_name,
                    semantic_summary={
                        "status": evaluation.semantic.status,
                        "summary_lines": evaluation.semantic.summary_lines,
                        "tracking_changes": evaluation.semantic.tracking_changes,
                        "personality_changes": evaluation.semantic.personality_changes,
                    },
                )

        accepted = [item for item in evaluations if item.accepted]
        parent_state_hash = _sha256_text(raw_source)
        failed_branch_name = ""
        if not accepted:
            failed_branch_name = max(evaluations, key=lambda item: item.score if item.score else -1.0).branch_name

        for evaluation in evaluations:
            signed_candidate = _signed_source(evaluation.source)
            fault_class = evaluation.failure_type or ("PASS" if evaluation.accepted else evaluation.semantic.status or "REJECTED")
            rollback_executed = bool(failed_branch_name and evaluation.branch_name == failed_branch_name)
            self.db.log_replay_ledger(
                mutation_id=evaluation.mutation_id or evaluation.branch_name,
                parent_state_hash=parent_state_hash,
                candidate_state_hash=_sha256_text(signed_candidate),
                fault_class_assigned=fault_class,
                ast_diff_summary={
                    "status": evaluation.semantic.status,
                    "added_functions": evaluation.semantic.added_functions,
                    "removed_functions": evaluation.semantic.removed_functions,
                    "modified_functions": evaluation.semantic.modified_functions,
                    "added_classes": evaluation.semantic.added_classes,
                    "removed_classes": evaluation.semantic.removed_classes,
                    "modified_classes": evaluation.semantic.modified_classes,
                    "tracking_changes": evaluation.semantic.tracking_changes,
                    "personality_changes": evaluation.semantic.personality_changes,
                    "syntax_failure": evaluation.semantic.syntax_failure,
                },
                sandbox_exit_code=int(evaluation.metrics.exit_code),
                sandbox_stdout_trace=evaluation.metrics.stdout_trace,
                sandbox_stderr_trace=evaluation.metrics.stderr_trace or evaluation.metrics.error,
                rollback_executed=rollback_executed,
                execution_latency_ms=float(evaluation.metrics.latency_ms),
                candidate_source_text=signed_candidate,
            )
        if accepted:
            winner = max(accepted, key=lambda item: item.score)
            constraints_ok, constraint_reason = self._trajectory_constraints_hold(source, winner.source)
            homeostasis = {
                "status": "SUCCESS",
                "baseline_latency_ms": round(baseline_metrics.latency_ms, 4),
                "candidate_latency_ms": round(winner.metrics.latency_ms, 4),
                "baseline_rss_kb": int(baseline_metrics.rss_kb),
                "candidate_rss_kb": int(winner.metrics.rss_kb),
                "constraints": constraint_reason,
                "plan": plan,
                "branch_name": winner.branch_name,
                "score": winner.score,
                "semantic": {
                    "status": winner.semantic.status,
                    "added_functions": winner.semantic.added_functions,
                    "removed_functions": winner.semantic.removed_functions,
                    "modified_functions": winner.semantic.modified_functions,
                    "added_classes": winner.semantic.added_classes,
                    "removed_classes": winner.semantic.removed_classes,
                    "modified_classes": winner.semantic.modified_classes,
                    "tracking_changes": winner.semantic.tracking_changes,
                    "personality_changes": winner.semantic.personality_changes,
                },
            }
            if constraints_ok:
                SANDBOX_PATH.write_text(_signed_source(winner.source), encoding="utf-8")
                os.replace(SANDBOX_PATH, BRAIN_PATH)
                self.db.log_ripple(wavefront["workspace"], wavefront["metabolic"], winner.source, homeostasis)
                return MutationOutcome(True, winner.candidate_version, "mutation accepted", branch_name=winner.branch_name, score=winner.score)

        failed_branch = max(evaluations, key=lambda item: item.score if item.score else -1.0)
        homeostasis = {
            "status": "FAILED",
            "baseline_latency_ms": round(baseline_metrics.latency_ms, 4),
            "candidate_latency_ms": round(failed_branch.metrics.latency_ms, 4),
            "baseline_rss_kb": int(baseline_metrics.rss_kb),
            "candidate_rss_kb": int(failed_branch.metrics.rss_kb),
            "constraints": self._trajectory_constraints_hold(source, failed_branch.source)[1],
            "plan": plan,
            "branch_name": failed_branch.branch_name,
            "score": failed_branch.score,
            "error": failed_branch.metrics.error or failed_branch.failure_type or "rejected by manifold criteria",
            "semantic": {
                "status": failed_branch.semantic.status,
                "summary_lines": failed_branch.semantic.summary_lines,
                "tracking_changes": failed_branch.semantic.tracking_changes,
                "personality_changes": failed_branch.semantic.personality_changes,
            },
        }
        self.db.log_ripple(wavefront["workspace"], wavefront["metabolic"], failed_branch.source, homeostasis)
        # Purge and restore, capture rollback timing for metrics
        rollback_ms = 0.0
        try:
            res = self._purge_and_restore()
            rollback_ms = float(res) if isinstance(res, (int, float)) else 0.0
        except Exception:
            rollback_ms = 0.0
        # Try to extract timing from earlier logged entry via behavioral summary if available
        semantic_ms = 0.0
        behavioral_ms = 0.0
        # Find evaluation for failed_branch
        for ev in evaluations:
            if ev.branch_name == failed_branch.branch_name:
                try:
                    t = ev.behavioral_summary.get("timings", {}) if isinstance(ev.behavioral_summary, dict) else {}
                    semantic_ms = float(t.get("semantic_ms", 0.0))
                    behavioral_ms = float(t.get("behavioral_ms", 0.0))
                except Exception:
                    semantic_ms = 0.0
                    behavioral_ms = 0.0
                break
        total_latency = semantic_ms + behavioral_ms + rollback_ms
        self.db.log_mutation_metrics(
            mutation_id=getattr(failed_branch, "mutation_id", None),
            semantic_ms=semantic_ms,
            behavioral_ms=behavioral_ms,
            rollback_ms=rollback_ms,
            total_latency_ms=total_latency,
            accepted=False,
            regression_type=failed_branch.failure_type or failed_branch.semantic.syntax_failure or None,
            parent_version=current_version,
            candidate_version=failed_branch.candidate_version,
        )
        return MutationOutcome(False, failed_branch.candidate_version, "mutation rejected", branch_name=failed_branch.branch_name, score=failed_branch.score)


class WednesdayReflexArc:
    def __init__(self) -> None:
        self.db = FieldStateDB(DB_PATH)
        self.workspace_sensor = WorkspaceSensor(BASE_DIR)
        self.metabolic_sensor = MetabolicSensor()
        self.acoustic_skin = AcousticSkin(
            threshold=float(os.getenv("WEDNESDAY_MIC_THRESHOLD", "0.08")),
            cooldown_seconds=float(os.getenv("WEDNESDAY_MIC_COOLDOWN", "2.0")),
        )
        self.mutation_engine = MutationEngine(self.db)
        self.brain = self._load_brain()
        self.arl = AffectiveRegulationLayer(self.db, identity_seed=self._identity_context())
        self.running = threading.Event()
        self.running.set()
        self._loop_thread: threading.Thread | None = None
        self._baseline = self.db.latest_baseline() or {}

    def _identity_context(self) -> dict[str, Any]:
        return {
            "name": "WEDNESDAY",
            "version": getattr(self.brain, "version", None) if hasattr(self, "brain") else None,
            "capabilities": ["homeostasis", "persistent_cognition", "rollback_safety", "sandboxed_self_modification"],
            "protected_knowledge": ["respond", "build_brain", "TRACKING_STRUCTURES", "rollback_safety"],
            "stable_preferences": ["coherence", "continuity", "stability", "traceability"],
        }

    def _load_brain(self) -> Any:
        # Verify the on-disk signature first (raises on invalid signature)
        try:
            _verified_source_body(BRAIN_PATH)
        except Exception as e:
            print(f"[Preflight] brain signature invalid or missing: {e}. Attempting restore from DB.")
            restored = False
            try:
                restored = _attempt_restore_from_db(self.db)
                if restored:
                    print("[Preflight] restored signed brain from DB artifact.")
                else:
                    # Fallback: run the restore script if DB helper couldn't find a candidate
                    try:
                        subprocess.run([sys.executable, str(BASE_DIR / "scripts" / "restore_brain.py")], check=True)
                        print("[Preflight] executed restore script.")
                        restored = True
                    except Exception as e2:
                        print(f"[Preflight] restore script failed: {e2}")
                        restored = False
            except Exception as e3:
                print(f"[Preflight] auto-restore attempt failed: {e3}")

            if not restored:
                raise RuntimeError(f"brain module signature invalid and automatic restore failed: {e}")

        # Use the safer eviction + reload to ensure we get fresh bytes from disk
        mod = safely_reload_brain_module()
        if mod is None:
            raise RuntimeError("brain module missing builder")

        # Prefer factory function, then class, to instantiate the brain
        if hasattr(mod, "build_brain"):
            return mod.build_brain()
        if hasattr(mod, "WednesdayBrain"):
            return mod.WednesdayBrain()
        raise RuntimeError("brain module missing builder")

    def _wavefront_snapshot(self) -> tuple[dict[str, Any], list[str]]:
        workspace_state, workspace_changed = self.workspace_sensor.sample()
        metabolic_state = self.metabolic_sensor.sample()
        acoustic_state = self.acoustic_skin.sample_wavefront()

        anomalies: list[str] = []
        if workspace_changed:
            anomalies.append("workspace_delta")
        if metabolic_state["cpu_percent"] >= float(os.getenv("WEDNESDAY_CPU_SPIKE", "90")):
            anomalies.append("cpu_spike")
        if metabolic_state["memory_percent"] >= float(os.getenv("WEDNESDAY_RAM_SPIKE", "90")):
            anomalies.append("ram_spike")
        if acoustic_state["voice_triggered"]:
            anomalies.append("voice_trigger")

        wavefront = {
            "timestamp": time.time(),
            "workspace": workspace_state,
            "metabolic": metabolic_state,
            "acoustic": acoustic_state,
        }
        return wavefront, anomalies

    def _process_voice_if_any(self, wavefront: dict[str, Any]) -> None:
        utterance = self.acoustic_skin.poll_transcription()
        if not utterance:
            return
        if not utterance.strip():
            return
        response = self.respond(utterance, wavefront)
        self.acoustic_skin.speak(response, voice=os.getenv("WEDNESDAY_TTS_VOICE", "onyx"))

    def respond(self, text: str, wavefront: dict[str, Any] | None = None) -> str:
        if hasattr(self.brain, "respond"):
            return self.brain.respond(text, wavefront=wavefront or {})
        if hasattr(self.brain, "generate_reply"):
            return self.brain.generate_reply(text, context=wavefront or {})
        return "Your request reached a broken cortex. Try less chaos."

    def _gate(self, wavefront: dict[str, Any], anomalies: list[str]) -> None:
        # The reflex gate only runs expensive mutation work when field anomalies appear.
        # Respect explicit disable flag to prevent automatic mutations during maintenance.
        if os.getenv("WEDNESDAY_ENABLE_MUTATION", "1") != "1":
            return
        if "voice_trigger" in anomalies:
            self._process_voice_if_any(wavefront)
        if any(tag in anomalies for tag in ["workspace_delta", "cpu_spike", "ram_spike"]):
            outcome = self.mutation_engine.mutate_once(wavefront, self._baseline)
            self.arl.record_outcome(
                {
                    "accepted": outcome.accepted,
                    "status": "accepted" if outcome.accepted else "rejected",
                    "reason": outcome.reason,
                    "version": outcome.version,
                    "branch_name": outcome.branch_name,
                    "score": outcome.score,
                }
            )
            if outcome.accepted:
                self.brain = self._load_brain()
                self._baseline = self.db.latest_baseline() or self._baseline
            else:
                self.brain = self._load_brain()

    def start(self, sample_interval_seconds: float = 0.2) -> None:
        self.acoustic_skin.start()

        def loop() -> None:
            while self.running.is_set():
                try:
                    wavefront, anomalies = self._wavefront_snapshot()
                    self.arl.observe(wavefront, anomalies=anomalies, identity=self._identity_context())
                    if anomalies:
                        self._gate(wavefront, anomalies)
                    else:
                        # Still poll voice queue in case callback enqueued between wave snapshots.
                        self._process_voice_if_any(wavefront)
                except Exception:
                    try:
                        self.arl.observe(
                            {
                                "workspace": {"error": "core_loop_exception"},
                                "metabolic": self.metabolic_sensor.sample(),
                                "acoustic": self.acoustic_skin.sample_wavefront(),
                            },
                            anomalies=["core_loop_exception"],
                            identity=self._identity_context(),
                        )
                    except Exception:
                        pass
                    self.db.log_ripple(
                        workspace_state={"error": "core_loop_exception"},
                        metabolic_state=self.metabolic_sensor.sample(),
                        architectural_mutation=BRAIN_PATH.read_text(encoding="utf-8"),
                        homeostatic_balance={
                            "status": "FAILED",
                            "reason": "core_loop_exception",
                            "trace": traceback.format_exc(),
                        },
                    )
                    self.mutation_engine._purge_and_restore()
                    self.brain = self._load_brain()
                time.sleep(sample_interval_seconds)

        self._loop_thread = threading.Thread(target=loop, daemon=True)
        self._loop_thread.start()

    def shutdown(self) -> None:
        self.running.clear()
        self.acoustic_skin.stop()

    def status(self) -> dict[str, Any]:
        return {
            "brain_path": str(BRAIN_PATH),
            "db_path": str(DB_PATH),
            "sandbox_path": str(SANDBOX_PATH),
            "baseline": self._baseline,
            "affective_regulation": self.arl.snapshot(),
            "value_formation": self.arl.value_layer.snapshot(),
        }


def run_terminal_interface() -> None:
    report = run_living_field_preflight()
    print("Wednesday preflight:")
    for message in report.messages:
        print(f"- {message}")
    if report.offline_mode:
        print("Wednesday offline mode armed. Missing API keys will not block boot.")

    core = WednesdayReflexArc()
    core.start(sample_interval_seconds=float(os.getenv("WEDNESDAY_SAMPLE_INTERVAL", "0.2")))

    print("Wednesday field online. Commands: ask <text> | say <text> | mutate | status | quit")

    while core.running.is_set():
        try:
            raw = input("> ").strip()
        except (KeyboardInterrupt, EOFError):
            core.shutdown()
            break

        if not raw:
            continue
        if raw == "quit":
            core.shutdown()
            break
        if raw.startswith("ask "):
            text = raw[4:].strip()
            wavefront, _ = core._wavefront_snapshot()
            print(core.respond(text, wavefront))
            continue
        if raw.startswith("say "):
            core.acoustic_skin.speak(raw[4:].strip(), voice=os.getenv("WEDNESDAY_TTS_VOICE", "onyx"))
            continue
        if raw == "mutate":
            wavefront, _ = core._wavefront_snapshot()
            outcome = core.mutation_engine.mutate_once(wavefront, core._baseline)
            print(f"mutation: {outcome.reason} ({outcome.version})")
            core.brain = core._load_brain()
            core._baseline = core.db.latest_baseline() or core._baseline
            continue
        if raw == "status":
            print(json.dumps(core.status(), indent=2))
            continue
        print("Unknown command")


if __name__ == "__main__":
    run_terminal_interface()
