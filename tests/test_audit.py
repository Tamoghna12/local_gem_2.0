"""
Test suite for LocalGEM stochasticity audit framework.
"""

import pytest
from pathlib import Path
from localgem.audit.analysis import compute_jaccard, analyze_results
from localgem.audit.results import AuditResult, RunResult


class TestJaccardSimilarity:
    """Tests for Jaccard similarity computation."""

    def test_identical_sets(self):
        """Jaccard of identical sets should be 1.0."""
        set_a = {1, 2, 3, 4}
        set_b = {1, 2, 3, 4}
        assert compute_jaccard(set_a, set_b) == 1.0

    def test_no_overlap(self):
        """Jaccard of disjoint sets should be 0.0."""
        set_a = {1, 2, 3}
        set_b = {4, 5, 6}
        assert compute_jaccard(set_a, set_b) == 0.0

    def test_partial_overlap(self):
        """Test partial overlap."""
        set_a = {1, 2, 3, 4}
        set_b = {3, 4, 5, 6}
        # Intersection: {3, 4} = 2
        # Union: {1, 2, 3, 4, 5, 6} = 6
        # Jaccard = 2/6 = 0.333...
        assert abs(compute_jaccard(set_a, set_b) - 0.333333) < 1e-6

    def test_empty_sets(self):
        """Empty sets should have Jaccard of 1.0 (vacuously similar)."""
        assert compute_jaccard(set(), set()) == 1.0

    def test_one_empty_set(self):
        """One empty, one non-empty."""
        set_a = {1, 2, 3}
        set_b = set()
        assert compute_jaccard(set_a, set_b) == 0.0


class TestAuditResult:
    """Tests for AuditResult dataclass."""

    def test_is_deterministic(self):
        """Check determinism detection."""
        result = AuditResult(
            pipeline="test",
            input_file="test.fasta",
            num_runs=5,
            num_successful=5,
            started_at="2025-01-14",
        )
        result.unique_hashes = 1

        assert result.is_deterministic is True

        result.unique_hashes = 2
        assert result.is_deterministic is False

    def test_flickering_percentage(self):
        """Check flickering percentage calculation."""
        result = AuditResult(
            pipeline="test",
            input_file="test.fasta",
            num_runs=5,
            num_successful=5,
            started_at="2025-01-14",
        )

        # 1 flickering out of 100 total = 1%
        result.all_reactions = set(range(100))
        result.core_reactions = set(range(99))
        result.flickering_reactions = {99}

        assert abs(result.flickering_percentage - 1.0) < 1e-6

    def test_flickering_percentage_empty(self):
        """Empty reactions should return 0%."""
        result = AuditResult(
            pipeline="test",
            input_file="test.fasta",
            num_runs=5,
            num_successful=5,
            started_at="2025-01-14",
        )
        result.all_reactions = set()
        result.core_reactions = set()
        result.flickering_reactions = set()

        assert result.flickering_percentage == 0.0


class TestAnalyzeResults:
    """Tests for analyze_results function."""

    def test_basic_analysis(self):
        """Test basic analysis of run results."""
        result = AuditResult(
            pipeline="test",
            input_file="test.fasta",
            num_runs=3,
            num_successful=3,
            started_at="2025-01-14",
        )

        # Create 3 identical runs
        run1 = RunResult(
            run_id=1,
            success=True,
            reaction_ids={1, 2, 3, 4},
            reaction_count=4,
            content_hash="hash123",
        )
        run2 = RunResult(
            run_id=2,
            success=True,
            reaction_ids={1, 2, 3, 4},
            reaction_count=4,
            content_hash="hash123",
        )
        run3 = RunResult(
            run_id=3,
            success=True,
            reaction_ids={1, 2, 3, 4},
            reaction_count=4,
            content_hash="hash123",
        )

        result.runs = [run1, run2, run3]

        # Analyze
        analyze_results(result)

        # Check results
        assert result.unique_hashes == 1
        assert result.jaccard_mean == 1.0
        assert len(result.core_reactions) == 4
        assert len(result.flickering_reactions) == 0

    def test_different_reactions(self):
        """Test analysis with varying reactions."""
        result = AuditResult(
            pipeline="test",
            input_file="test.fasta",
            num_runs=3,
            num_successful=3,
            started_at="2025-01-14",
        )

        # Create runs with different reaction sets
        run1 = RunResult(
            run_id=1,
            success=True,
            reaction_ids={1, 2, 3, 4},
            reaction_count=4,
            content_hash="hash1",
        )
        run2 = RunResult(
            run_id=2,
            success=True,
            reaction_ids={1, 2, 3, 5},
            reaction_count=4,
            content_hash="hash2",
        )
        run3 = RunResult(
            run_id=3,
            success=True,
            reaction_ids={1, 2, 4, 5},
            reaction_count=4,
            content_hash="hash3",
        )

        result.runs = [run1, run2, run3]

        # Analyze
        analyze_results(result)

        # Check results
        assert result.unique_hashes == 3
        assert len(result.all_reactions) == 5  # {1, 2, 3, 4, 5}
        assert len(result.core_reactions) == 2  # {1, 2}
        assert len(result.flickering_reactions) == 3  # {3, 4, 5}

    def test_no_successful_runs(self):
        """Test analysis with no successful runs."""
        result = AuditResult(
            pipeline="test",
            input_file="test.fasta",
            num_runs=3,
            num_successful=0,
            started_at="2025-01-14",
        )

        # Create failed runs
        run1 = RunResult(run_id=1, success=False, error="Failed")
        run2 = RunResult(run_id=2, success=False, error="Failed")
        run3 = RunResult(run_id=3, success=False, error="Failed")

        result.runs = [run1, run2, run3]

        # Analyze (should not crash)
        analyze_results(result)

        # Check results (should be minimal)
        assert result.unique_hashes == 0
        assert result.jaccard_mean is None
