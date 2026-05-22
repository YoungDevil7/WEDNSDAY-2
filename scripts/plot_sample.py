from pathlib import Path
import random
import time
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from utils.plotting import plot_sandbox_performance

OUT = Path('outputs/figures') / 'sandbox_performance'

# generate synthetic mutation records
records = []
base_idx = 100
for i in range(20):
    idx = base_idx + i
    latency = max(20.0, random.gauss(200.0 - i * 2.5, 20.0))
    score = max(0.0, min(100.0, random.gauss(60.0 + i * 0.8, 8.0)))
    accepted = score > 55 and random.random() > 0.2
    records.append({
        'mutation_idx': idx,
        'timestamp': time.time() - (20 - i) * 60,
        'latency_ms': latency,
        'score': score,
        'accepted': accepted,
        'branch_name': 'primary' if i % 3 == 0 else 'behavior_guarded' if i % 3 == 1 else 'density_guarded'
    })

OUT.parent.mkdir(parents=True, exist_ok=True)
png = plot_sandbox_performance(records, OUT)
print('wrote', png)
