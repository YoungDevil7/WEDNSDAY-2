import csv, pathlib, json
files = [
    '.artifacts/ablation_full.csv',
    '.artifacts/ablation_no_db.csv',
    '.artifacts/ablation_no_ast.csv',
    '.artifacts/ablation_no_sandbox.csv',
    '.artifacts/ablation_no_hmac.csv',
]
results = {}
for f in files:
    p = pathlib.Path(f)
    if not p.exists():
        continue
    with p.open(newline='', encoding='utf-8') as fh:
        rows = list(csv.DictReader(fh))
    accepted = sum(int(r['accepted']) for r in rows)
    rejected = len(rows) - accepted
    by_label = {}
    for r in rows:
        label = r['fault_label']
        by_label.setdefault(label, {'accepted': 0, 'rejected': 0})
        if int(r['accepted']):
            by_label[label]['accepted'] += 1
        else:
            by_label[label]['rejected'] += 1
    results[f] = {
        'rows': len(rows),
        'accepted': accepted,
        'rejected': rejected,
        'by_label': by_label,
    }
print(json.dumps(results, indent=2, sort_keys=True))
