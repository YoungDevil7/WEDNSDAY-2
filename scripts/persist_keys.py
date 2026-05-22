import os
import subprocess

for name in ("OPENAI_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
    v = os.environ.get(name)
    if v:
        try:
            # use setx to persist for current user
            subprocess.run(["setx", name, v], check=True)
        except Exception:
            pass
print('done')
