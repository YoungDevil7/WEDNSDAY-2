import os

with open("reevaluate_missing.py", "r", encoding="utf-8") as f:
    content = f.read()

# Fix the PROBE_TEMPLATE formatting by escaping double braces for the dict
old_line = "print(json.dumps({'import_ms': import_time_ms, 'behavioral_ms': behavioral_ms, 'beh_ok': beh_ok, 'err': err}))"
new_line = "print(json.dumps({{'import_ms': import_time_ms, 'behavioral_ms': behavioral_ms, 'beh_ok': beh_ok, 'err': err}}))"

if old_line in content:
    content = content.replace(old_line, new_line)
    with open("reevaluate_missing.py", "w", encoding="utf-8") as f:
        f.write(content)
    print("Successfully updated reevaluate_missing.py")
else:
    print("Target line not found.")
