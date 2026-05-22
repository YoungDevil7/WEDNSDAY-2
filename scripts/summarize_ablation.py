#!/usr/bin/env python3
import pathlib, re

files=[
    '.artifacts/ablation_full.csv',
    '.artifacts/ablation_no_db.csv',
    '.artifacts/ablation_no_ast.csv',
    '.artifacts/ablation_no_sandbox.csv',
    '.artifacts/ablation_no_hmac.csv',
]
lines=[]
for f in files:
    p=pathlib.Path(f)
    if not p.exists():
        lines.append(f"{f}: MISSING")
        continue
    t=p.read_text(encoding='utf8')
    acc=len(re.findall(r'(?i)accepted',t))
    rej=len(re.findall(r'(?i)rejected',t))
    total=sum(1 for l in t.splitlines() if l.strip() and not l.strip().startswith('#'))
    lines.append(f"{f}: total={total} accepted={acc} rejected={rej}")

summary='\n'.join(lines)
print(summary)
with open('result phase 3.md','a',encoding='utf8') as out:
    out.write('\n\n## Ablation full run summary\n')
    out.write(summary)
print('Appended summaries to result phase 3.md')
