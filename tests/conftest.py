"""
Test configuration for pytest.
"""

import pytest
import sys
from pathlib import Path

# Add localgem to path for testing
localgem_path = Path(__file__).parent.parent
sys.path.insert(0, str(localgem_path))


@pytest.fixture
def sample_run_results():
    """Fixture providing sample RunResult objects for testing."""
    from localgem.audit.results import RunResult

    return [
        RunResult(
            run_id=1,
            success=True,
            reaction_ids={1, 2, 3, 4, 5},
            reaction_count=5,
            content_hash="hash123",
        ),
        RunResult(
            run_id=2,
            success=True,
            reaction_ids={1, 2, 3, 4, 6},
            reaction_count=5,
            content_hash="hash456",
        ),
        RunResult(
            run_id=3,
            success=True,
            reaction_ids={1, 2, 3, 5, 6},
            reaction_count=5,
            content_hash="hash789",
        ),
    ]


@pytest.fixture
def sample_fasta():
    """Fixture providing path to sample FASTA (for integration tests)."""
    # Return None for unit tests that don't need real files
    return None
