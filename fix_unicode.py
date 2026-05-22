import os

with open("reevaluate_missing.py", "r", encoding="utf-8") as f:
    content = f.read()

# Fix 1: Use encoding="utf-8" in NamedTemporaryFile or manual write
old_tf = "tf = tempfile.NamedTemporaryFile('w', suffix=f'_candidate_{row_id}.py', delete=False)"
new_tf = "tf = tempfile.NamedTemporaryFile('w', suffix=f'_candidate_{row_id}.py', delete=False, encoding='utf-8')"

if old_tf in content:
    content = content.replace(old_tf, new_tf)
    print("Fixed tempfile encoding")

with open("reevaluate_missing.py", "w", encoding="utf-8") as f:
    f.write(content)
