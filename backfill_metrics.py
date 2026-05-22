#!/usr/bin/env python3
"""
backfill_metrics.py
Conservative backfill of `mutation_metrics` and `mutation_id` values for historical `evolution_branches` rows.

Behavior:
- For `evolution_branches` rows missing `mutation_id`, generate a deterministic `BR-YYYYMMDD-XXXXXXXX` id and update the row.
- For branches missing a corresponding `mutation_metrics` row, attempt to extract timings from `behavioral_summary` or `semantic_summary` and insert a metrics row.
- Skip rows that already have metrics present for the same mutation_id.
- Writes `backfill_report.json` with counts and samples.

Use: python backfill_metrics.py
"""
import json
import sqlite3
import hashlib
import time
from datetime import datetime
from pathlib import Path

DB = Path(__file__).resolve().parent / "living_field_state.db"
REPORT = Path(__file__).resolve().parent / "backfill_report.json"


def _connect():
    return sqlite3.connect(DB)


def gen_mutation_id(branch_row):
    # BR-YYYYMMDD-8HEX deriving from id+timestamp
    ts = branch_row.get("timestamp") or ""
    try:
        d = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        datepart = d.strftime("%Y%m%d")
    except Exception:
        datepart = datetime.utcnow().strftime("%Y%m%d")
    seed = f"{branch_row.get('id')}-{ts}-{branch_row.get('branch_name')}"
    h = hashlib.sha1(seed.encode("utf-8")).hexdigest().upper()[:8]
    return f"BR-{datepart}-{h}"


def extract_timings(behavioral_json, semantic_json):
    semantic_ms = 0.0
    behavioral_ms = 0.0
    rollback_ms = 0.0
    regression_type = None
    try:
        if behavioral_json:
            if isinstance(behavioral_json, str):
                b = json.loads(behavioral_json)
            else:
                b = behavioral_json
            t = b.get("timings") or {}
            semantic_ms = float(t.get("semantic_ms", 0.0))
            behavioral_ms = float(t.get("behavioral_ms", 0.0))
            rollback_ms = float(t.get("rollback_ms", 0.0))
            regression_type = b.get("regression_type") or b.get("error") or None
    except Exception:
        pass
    try:
        if (not semantic_ms or not behavioral_ms) and semantic_json:
            if isinstance(semantic_json, str):
                s = json.loads(semantic_json)
            else:
                s = semantic_json
            # semantic summary may have an estimated timing field
            t = s.get("estimated_ms") if isinstance(s, dict) else None
            if t:
                semantic_ms = float(t)
    except Exception:
        pass
    return semantic_ms, behavioral_ms, rollback_ms, regression_type


def run_backfill():
    if not DB.exists():
        print("DB not found:", DB)
        return
    conn = _connect()
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    rows = cur.execute("SELECT * FROM evolution_branches ORDER BY id DESC").fetchall()

    created_metrics = 0
    updated_mutation_id = 0
    skipped = 0
    samples_created = []
    samples_updated = []

    for r in rows:
        row = dict(r)
        mid = row.get("mutation_id")
        # if mutation_id missing, generate and update
        if not mid:
            new_mid = gen_mutation_id(row)
            cur.execute("UPDATE evolution_branches SET mutation_id = ? WHERE id = ?", (new_mid, row["id"]))
            conn.commit()
            mid = new_mid
            updated_mutation_id += 1
            samples_updated.append({"id": row["id"], "new_mutation_id": new_mid})

        # Check if metric exists for this mutation_id
        if mid:
            m = cur.execute("SELECT COUNT(*) FROM mutation_metrics WHERE mutation_id = ?", (mid,)).fetchone()[0]
            if m > 0:
                skipped += 1
                continue
            # Extract timings from behavioral_summary/semantic_summary
            behavioral_json = row.get("behavioral_summary")
            semantic_json = row.get("semantic_summary")
            semantic_ms, behavioral_ms, rollback_ms, regression_type = extract_timings(behavioral_json, semantic_json)
            if semantic_ms == 0.0 and behavioral_ms == 0.0 and rollback_ms == 0.0:
                # Nothing to record; skip conservative backfill
                skipped += 1
                continue
            total_latency = semantic_ms + behavioral_ms + rollback_ms
            accepted = int(row.get("accepted") or 0)
            parent = row.get("parent_version")
            candidate = row.get("candidate_version")
            timestamp = time.time()
            cur.execute(
                "INSERT INTO mutation_metrics (mutation_id, timestamp, semantic_ms, behavioral_ms, rollback_ms, total_latency_ms, accepted, regression_type, parent_version, candidate_version) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (mid, timestamp, semantic_ms, behavioral_ms, rollback_ms, total_latency, accepted, regression_type, parent, candidate),
            )
            conn.commit()
            created_metrics += 1
            samples_created.append({"mutation_id": mid, "semantic_ms": semantic_ms, "behavioral_ms": behavioral_ms, "rollback_ms": rollback_ms})
        else:
            skipped += 1

    report = {
        "created_metrics": created_metrics,
        "updated_mutation_id": updated_mutation_id,
        "skipped": skipped,
        "samples_created": samples_created[:20],
        "samples_updated": samples_updated[:20],
    }

    with open(REPORT, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)

    conn.close()
    return report


if __name__ == "__main__":
    rep = run_backfill()
    print("Backfill completed:", rep)
    print("Report written to:", REPORT)
