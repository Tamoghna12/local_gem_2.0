"""Statistical analysis functions for stochasticity audit.

This module provides functions for computing reproducibility metrics:
- Jaccard similarity between reaction sets
- Core vs flickering reaction classification
- Biological impact detection (phenotype variance)
"""

from __future__ import annotations

import math
import statistics
from collections import Counter
from itertools import combinations
from typing import TYPE_CHECKING

from localgem.core.logging import get_logger

if TYPE_CHECKING:
    from localgem.audit.results import AuditResult

logger = get_logger(__name__)


def compute_jaccard(set_a: set, set_b: set) -> float:
    """Compute Jaccard similarity coefficient between two sets.

    The Jaccard index is defined as |A ∩ B| / |A ∪ B|.

    Args:
        set_a: First set
        set_b: Second set

    Returns:
        Jaccard similarity in range [0, 1].
        Returns 1.0 if both sets are empty (vacuously similar).

    Examples:
        >>> compute_jaccard({1, 2, 3}, {2, 3, 4})
        0.5
        >>> compute_jaccard({1, 2}, {1, 2})
        1.0
        >>> compute_jaccard(set(), set())
        1.0
    """
    if not set_a and not set_b:
        return 1.0
    intersection = len(set_a & set_b)
    union = len(set_a | set_b)
    return intersection / union if union > 0 else 0.0


def analyze_results(result: AuditResult) -> None:
    """Compute statistics from audit results (mutates result in place).

    This function computes:
    1. Unique hash counts
    2. Core vs flickering reaction sets
    3. Pairwise Jaccard similarity statistics (Mean, Std, 95% CI)
    4. Reaction count statistics
    5. Biological impact detection (phenotype variance)

    Args:
        result: AuditResult to analyze. Modified in place.
    """
    successful_runs = [r for r in result.runs if r.success and r.content_hash]

    if not successful_runs:
        logger.warning("No successful runs to analyze")
        return

    # 1. Count unique hashes
    hash_counter = Counter(r.content_hash for r in successful_runs)
    result.unique_hashes = len(hash_counter)
    result.hash_counts = dict(hash_counter)

    # 2. Collect all reactions and find core/flickering sets
    for run in successful_runs:
        result.all_reactions.update(run.reaction_ids)

    # Core reactions: in ALL successful runs
    if successful_runs:
        result.core_reactions = set.intersection(
            *[r.reaction_ids for r in successful_runs]
        )

    # Flickering reactions: in SOME but not ALL runs
    result.flickering_reactions = result.all_reactions - result.core_reactions

    # 3. Compute pairwise Jaccard similarities
    for run_a, run_b in combinations(successful_runs, 2):
        jaccard = compute_jaccard(run_a.reaction_ids, run_b.reaction_ids)
        result.jaccard_values.append(jaccard)

    if result.jaccard_values:
        result.jaccard_mean = statistics.mean(result.jaccard_values)
        result.jaccard_min = min(result.jaccard_values)
        result.jaccard_max = max(result.jaccard_values)
        
        n = len(result.jaccard_values)
        if n > 1:
            from scipy import stats
            
            result.jaccard_std = statistics.stdev(result.jaccard_values)
            
            # Compute 95% Confidence Interval using exact t-distribution
            # df = n - 1
            # alpha = 0.05 (two-tailed) -> q = 0.975
            se = result.jaccard_std / math.sqrt(n)
            t_crit = stats.t.ppf(0.975, df=n-1)
            margin = t_crit * se
            
            result.jaccard_ci95 = (result.jaccard_mean - margin, result.jaccard_mean + margin)
        else:
            result.jaccard_std = 0.0
            result.jaccard_ci95 = (result.jaccard_mean, result.jaccard_mean)

    # 4. Reaction count statistics
    reaction_counts = [r.reaction_count for r in successful_runs]
    if reaction_counts:
        result.reaction_count_mean = statistics.mean(reaction_counts)
        if len(reaction_counts) > 1:
            result.reaction_count_std = statistics.stdev(reaction_counts)
        else:
            result.reaction_count_std = 0.0

    # 5. Biological Impact Analysis - detect phenotype flickering
    _detect_phenotype_flickering(result, successful_runs)


def _detect_phenotype_flickering(result: AuditResult, successful_runs: list) -> None:
    """Detect if phenotype predictions differ across runs.

    This is the critical "So What?" analysis - structural differences
    only matter if they change biological predictions.

    Args:
        result: AuditResult to update
        successful_runs: List of successful RunResult objects
    """
    if not successful_runs or not successful_runs[0].phenotypes:
        return

    # Get list of all tested media from first run
    media_list = list(successful_runs[0].phenotypes.keys())

    for media in media_list:
        # Get growth status for this media across all runs
        growth_statuses = [r.phenotypes.get(media) for r in successful_runs]

        # Check if all runs agree on growth/no-growth
        if growth_statuses and not all(s == growth_statuses[0] for s in growth_statuses):
            result.phenotype_impact = True
            result.flickering_phenotypes.add(media)
            logger.warning(
                f"BIOLOGICAL IMPACT DETECTED: Growth on {media} varies across runs!"
            )
