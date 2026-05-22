import os
with open("reevaluate_missing.py", "r", encoding="utf-8") as f:
    c = f.read()
c = c.replace("NamedTemporaryFile('w'", "NamedTemporaryFile('w', encoding='utf-8'")
with open("reevaluate_missing.py", "w", encoding="utf-8") as f:
    f.write(c)
