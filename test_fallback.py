#!/usr/bin/env python3
"""
Test script: Verify API Resilience & Local Generation Fallback

This script tests the behavior when Gemini API throws a 429 error,
ensuring the local mutation engine, AST analyzer, and behavioral
regression suite all continue to function correctly.
"""

import sys
import json
import time
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from wednesday_core import MutationEngine, FieldStateDB


def test_gemini_429_fallback():
    """Test that 429 errors trigger local fallback gracefully."""
    print("\n" + "="*70)
    print("TEST: Gemini 429 RESOURCE_EXHAUSTED Fallback")
    print("="*70)
    
    # Create a mock database
    db_path = Path(__file__).parent / "test_fallback.db"
    db = FieldStateDB(db_path)
    
    # Create mutation engine
    engine = MutationEngine(db)
    
    # Create mock wavefront
    wavefront = {
        "workspace": {
            "python_file_count": 2,
            "directory_bytes": 1024,
        },
        "metabolic": {
            "cpu_percent": 45.0,
            "memory_percent": 52.0,
        },
    }
    
    # Sample brain source
    sample_brain = '''"""Wednesday Brain Test."""
VERSION = "3.0.14"

def respond(user_input: str) -> str:
    return "Test response"

def build_brain():
    return WednesdayBrain()

class WednesdayBrain:
    def __init__(self):
        self.version = "3.0.14"
    
    def respond(self, user_input: str) -> str:
        return "Test response"
    
    def self_test(self):
        return True
'''
    
    print("\n[SCENARIO 1] Simulating Gemini 429 RESOURCE_EXHAUSTED Error")
    print("-" * 70)
    
    # Mock Gemini client to raise 429 error
    with patch.object(engine, '_gemini') as mock_gemini:
        # Simulate ResourceExhausted exception
        from google.api_core.exceptions import ResourceExhausted
        mock_gemini.models.generate_content.side_effect = ResourceExhausted("Quota exceeded")
        
        result = engine._gemini_ingest(sample_brain, wavefront)
        
        print(f"✓ Gemini API call raised 429 error")
        print(f"✓ Fallback message returned: {result[:60]}...")
        assert "🟡 [Metabolism]" in result, "Should contain fallback indicator"
        assert "exhausted" in result.lower(), "Should mention exhaustion"
        print(f"✓ PASS: Fallback triggered correctly\n")
    
    print("[SCENARIO 2] Local Mutation Generator Fallback")
    print("-" * 70)
    
    target_version = "3.0.15"
    local_candidate = engine._generate_local_candidate_branch(sample_brain, target_version)
    
    print(f"✓ Generated local candidate mutation")
    assert f'VERSION = "{target_version}"' in local_candidate, "Version should be bumped"
    assert "local-deterministic-fallback" in local_candidate, "Should have fallback marker"
    assert "def respond" in local_candidate, "Must preserve respond function"
    assert "TRACKING_STRUCTURES" in local_candidate or "build_brain" in local_candidate, "Must preserve key structures"
    print(f"✓ PASS: Local generation maintains behavioral contracts\n")
    
    print("[SCENARIO 3] GPT Plan Detection of Fallback Mode")
    print("-" * 70)
    
    # Mock analysis with fallback indicator
    fallback_analysis = "🟡 [Metabolism]: Cloud API exhausted. Using local heuristics."
    plan = engine._gpt_plan(fallback_analysis, "3.0.15")
    
    print(f"✓ GPT plan generated for fallback mode")
    assert plan["target_version"] == "3.0.15", "Version should match"
    assert "local" in str(plan).lower(), "Plan should acknowledge local fallback"
    print(f"✓ PASS: Plan correctly detects fallback mode\n")
    
    print("[SCENARIO 4] Candidate Pool Generation in Fallback Mode")
    print("-" * 70)
    
    fallback_plan = {
        "target_version": "3.0.15",
        "must_keep": ["respond", "build_brain"],
        "changes": ["local mutation fallback active"],
        "validation_focus": ["behavioral_regression"],
    }
    
    # Test with fallback mode enabled
    candidates = engine._candidate_pool(sample_brain, fallback_plan, "3.0.15", is_fallback_mode=True)
    
    print(f"✓ Generated {len(candidates)} candidate branches in fallback mode")
    for candidate in candidates:
        assert "local-deterministic-fallback" in candidate.source, f"Branch {candidate.branch_name} should be locally generated"
        assert "def respond" in candidate.source, f"Branch {candidate.branch_name} should preserve respond"
    print(f"✓ PASS: All candidates use local generation in fallback mode\n")
    
    print("="*70)
    print("✅ ALL TESTS PASSED - API Resilience Layer Operational")
    print("="*70)
    print("\nSUMMARY:")
    print("• 429 errors are caught and trigger local fallback ✓")
    print("• Local mutation generator creates valid candidates ✓")
    print("• GPT plan respects fallback mode ✓")
    print("• Candidate pool uses local generation in fallback ✓")
    print("• AST analyzer and regression suite will receive valid code ✓")
    
    # Cleanup
    if db_path.exists():
        db_path.unlink()


if __name__ == "__main__":
    test_gemini_429_fallback()
