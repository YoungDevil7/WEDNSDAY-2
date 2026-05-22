#!/usr/bin/env python3
"""
plot_metrics.py
Reads `metrics.csv` and generates quick PNG plots for semantic_ms, behavioral_ms, rollback_ms, total_latency_ms,
and a bar chart for accepted vs rejected and top regression causes.
"""
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path

CSV = Path(__file__).resolve().parent / 'metrics.csv'
OUT_DIR = Path(__file__).resolve().parent / 'plots'
OUT_DIR.mkdir(exist_ok=True)

if not CSV.exists():
    print('metrics.csv not found; run metrics_export.py --csv first')
    raise SystemExit(1)

df = pd.read_csv(CSV)
# Ensure numeric
for c in ['semantic_ms','behavioral_ms','rollback_ms','total_latency_ms']:
    df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0.0)

# Histograms
plt.figure(figsize=(6,4))
df['semantic_ms'].plot.hist(bins=30)
plt.title('Semantic (import) latency ms')
plt.xlabel('ms')
plt.tight_layout(); plt.savefig(OUT_DIR/'semantic_ms.png'); plt.close()

plt.figure(figsize=(6,4))
df['behavioral_ms'].plot.hist(bins=30)
plt.title('Behavioral latency ms')
plt.xlabel('ms')
plt.tight_layout(); plt.savefig(OUT_DIR/'behavioral_ms.png'); plt.close()

plt.figure(figsize=(6,4))
df['rollback_ms'].plot.hist(bins=20)
plt.title('Rollback latency ms')
plt.xlabel('ms')
plt.tight_layout(); plt.savefig(OUT_DIR/'rollback_ms.png'); plt.close()

plt.figure(figsize=(6,4))
df['total_latency_ms'].plot.hist(bins=30)
plt.title('Total latency ms')
plt.xlabel('ms')
plt.tight_layout(); plt.savefig(OUT_DIR/'total_latency_ms.png'); plt.close()

# Acceptance bar
plt.figure(figsize=(4,3))
acc = df['accepted'].value_counts().sort_index()
acc.index = acc.index.map({0:'rejected',1:'accepted'})
acc.plot.bar(color=['red','green'])
plt.title('Accepted vs Rejected')
plt.tight_layout(); plt.savefig(OUT_DIR/'accepted_vs_rejected.png'); plt.close()

# Top regression causes
plt.figure(figsize=(6,4))
causes = df['regression_type'].fillna('NONE').value_counts().head(10)
causes.plot.barh()
plt.title('Top regression causes')
plt.tight_layout(); plt.savefig(OUT_DIR/'regression_causes.png'); plt.close()

print('Plots written to', OUT_DIR)
