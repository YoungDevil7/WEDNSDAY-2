#!/usr/bin/env python3
"""
export_all_mutations.py
Export all mutations and logs from the database to comprehensive CSV and JSON files.
"""
import csv
import json
import sqlite3
from pathlib import Path
from datetime import datetime

DB = Path(__file__).resolve().parent / "living_field_state.db"
OUT_DIR = Path(__file__).resolve().parent

def export_all_mutations_csv():
    """Export complete mutation_metrics table to CSV."""
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    
    # Get all mutation metrics
    cur.execute("""
        SELECT id, mutation_id, timestamp, semantic_ms, behavioral_ms, 
               rollback_ms, total_latency_ms, accepted, regression_type, 
               parent_version, candidate_version
        FROM mutation_metrics
        ORDER BY id ASC
    """)
    rows = cur.fetchall()
    conn.close()
    
    outfile = OUT_DIR / "all_mutations_export.csv"
    with open(outfile, "w", newline='', encoding='utf-8') as fh:
        writer = csv.DictWriter(fh, fieldnames=rows[0].keys() if rows else [])
        writer.writeheader()
        for row in rows:
            writer.writerow(dict(row))
    
    print(f"✓ Exported {len(rows)} mutation records to {outfile.name}")
    return len(rows)

def export_all_mutations_json():
    """Export complete mutation metrics to JSON with metadata."""
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    
    # Get all mutation metrics with stats
    cur.execute("""
        SELECT id, mutation_id, timestamp, semantic_ms, behavioral_ms, 
               rollback_ms, total_latency_ms, accepted, regression_type, 
               parent_version, candidate_version
        FROM mutation_metrics
        ORDER BY id ASC
    """)
    rows = [dict(r) for r in cur.fetchall()]
    
    # Calculate stats
    total = len(rows)
    accepted = sum(1 for r in rows if r['accepted'])
    rejected = total - accepted
    avg_latency = sum(r['total_latency_ms'] for r in rows) / total if total > 0 else 0
    
    # Collect regression types
    regression_stats = {}
    for row in rows:
        reg_type = row['regression_type'] or 'none'
        regression_stats[reg_type] = regression_stats.get(reg_type, 0) + 1
    
    output = {
        "export_timestamp": datetime.now().isoformat(),
        "summary": {
            "total_mutations": total,
            "accepted": accepted,
            "rejected": rejected,
            "acceptance_rate": (accepted / total * 100) if total > 0 else 0,
            "average_latency_ms": round(avg_latency, 2),
            "regression_types": regression_stats,
        },
        "mutations": rows,
    }
    
    conn.close()
    
    outfile = OUT_DIR / "all_mutations_export.json"
    with open(outfile, "w", encoding='utf-8') as fh:
        json.dump(output, fh, indent=2)
    
    print(f"✓ Exported {total} mutations to {outfile.name}")
    print(f"  - Accepted: {accepted}, Rejected: {rejected}")
    print(f"  - Average latency: {avg_latency:.1f} ms")
    return total

def export_evolution_branches():
    """Export evolution_branches table for context."""
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    
    try:
        cur.execute("SELECT * FROM evolution_branches ORDER BY id ASC")
        rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        
        outfile = OUT_DIR / "evolution_branches_export.json"
        with open(outfile, "w", encoding='utf-8') as fh:
            json.dump(rows, fh, indent=2)
        
        print(f"✓ Exported {len(rows)} evolution branches to {outfile.name}")
        return len(rows)
    except Exception as e:
        print(f"✗ Could not export evolution_branches: {e}")
        conn.close()
        return 0

def create_mutations_summary():
    """Create a human-readable markdown summary."""
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    
    cur.execute("""
        SELECT id, mutation_id, timestamp, semantic_ms, behavioral_ms, 
               rollback_ms, total_latency_ms, accepted, regression_type, 
               parent_version, candidate_version
        FROM mutation_metrics
        ORDER BY id ASC
    """)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    
    total = len(rows)
    accepted = sum(1 for r in rows if r['accepted'])
    
    md = f"""# All Mutations Export

## Summary
- **Total mutations**: {total}
- **Accepted**: {accepted}
- **Rejected**: {total - accepted}
- **Acceptance rate**: {(accepted/total*100):.1f}%
- **Export date**: {datetime.now().isoformat()}

## Statistics by Version
"""
    
    # Group by parent version
    by_version = {}
    for row in rows:
        ver = row['parent_version']
        if ver not in by_version:
            by_version[ver] = {'total': 0, 'accepted': 0}
        by_version[ver]['total'] += 1
        if row['accepted']:
            by_version[ver]['accepted'] += 1
    
    for ver in sorted(by_version.keys()):
        stats = by_version[ver]
        md += f"\n- {ver}: {stats['accepted']}/{stats['total']} accepted"
    
    # Regression type breakdown
    md += "\n\n## Regression Types\n"
    reg_types = {}
    for row in rows:
        rt = row['regression_type'] or 'none'
        reg_types[rt] = reg_types.get(rt, 0) + 1
    
    for rt in sorted(reg_types.keys()):
        md += f"- {rt}: {reg_types[rt]}\n"
    
    md += f"\n## All Mutations\n\n"
    md += "| ID | Mutation ID | Latency (ms) | Accepted | Regression | From | To |\n"
    md += "|---|---|---|---|---|---|---|\n"
    
    for row in rows[:500]:  # First 500 to keep file manageable
        md += f"| {row['id']} | {row['mutation_id']} | {row['total_latency_ms']:.1f} | {'✓' if row['accepted'] else '✗'} | {row['regression_type'] or 'none'} | {row['parent_version']} | {row['candidate_version']} |\n"
    
    if len(rows) > 500:
        md += f"\n... and {len(rows) - 500} more mutations (see CSV for complete list)\n"
    
    outfile = OUT_DIR / "MUTATIONS_SUMMARY.md"
    with open(outfile, "w", encoding='utf-8') as fh:
        fh.write(md)
    
    print(f"✓ Created {outfile.name}")

def main():
    print("Exporting all mutations...\n")
    
    n_csv = export_all_mutations_csv()
    n_json = export_all_mutations_json()
    n_branches = export_evolution_branches()
    create_mutations_summary()
    
    print(f"\n✓ All exports complete")
    print(f"  - {n_csv} mutation metrics (CSV + JSON)")
    print(f"  - {n_branches} evolution branches")
    print(f"  - Human-readable summary in MUTATIONS_SUMMARY.md")

if __name__ == '__main__':
    main()
