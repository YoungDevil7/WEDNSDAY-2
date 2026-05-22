#!/usr/bin/env python3
"""
Run full mutation scenario: seed DB with last verified brain, induce Gemini 429,
invoke mutate_once, and verify restoration.
"""
import json
from pathlib import Path
from google.api_core.exceptions import ResourceExhausted
from unittest.mock import patch

from wednesday_core import MutationEngine, FieldStateDB, BRAIN_PATH

GOOD_SOURCE = '''"""Restored Wednesday Brain"""

VERSION = "3.0.0"

TRACKING_STRUCTURES = {"identity_anchor": {"name": "Wednesday"}}

def respond(user_input: str) -> str:
    return "restored response"


def build_brain():
    return WednesdayBrain()

class WednesdayBrain:
    def __init__(self):
        self.version = VERSION
    def respond(self, user_input: str) -> str:
        return "restored response"
    def self_test(self):
        return True
'''


def main():
    db_path = Path('living_field_state.db')
    db = FieldStateDB(db_path)

    # Seed last verified brain
    db.log_ripple(
        {"python_file_count": 2},
        {"cpu_percent": 1.0},
        GOOD_SOURCE,
        {"status": "SUCCESS"},
    )

    engine = MutationEngine(db)

    wavefront = {
        "workspace": {"python_file_count": 2, "directory_bytes": 1024},
        "metabolic": {"cpu_percent": 10.0, "memory_percent": 20.0},
    }

    # Ensure BRAIN_PATH currently has the broken version (we changed it earlier)
    print("Current BRAIN_PATH content (start):\n", BRAIN_PATH.read_text()[:200])

    import traceback
    with patch.object(engine, '_gemini') as mock_gemini:
        mock_gemini.models.generate_content.side_effect = ResourceExhausted('429 RESOURCE_EXHAUSTED: Quota exceeded')
        try:
            outcome = engine.mutate_once(wavefront, None)
            print('\nMutation outcome:', outcome)
        except Exception:
            print('\nException during mutate_once:')
            traceback.print_exc()

    print('\nCurrent BRAIN_PATH content (end):\n', BRAIN_PATH.read_text()[:200])


if __name__ == '__main__':
    main()
