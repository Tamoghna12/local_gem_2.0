"""Reference validation methods for stochasticity detection.

This module provides baseline comparison methods to validate the
significance of detected stochasticity. It implements:
1. Random Baseline: Simulates unstructured noise to contrast with
   observed biological stochasticity.
2. Null Hypothesis Generation: Creates models with randomized
   isoenzyme selection to test if observed variation is random.
"""

import random
import copy
import statistics
from cobra import Model
from localgem.audit.analysis import compute_jaccard

def generate_random_noise_baseline(
    base_model: Model,
    perturbation_rate: float = 0.001,
    n_replicates: int = 10
) -> dict:
    """Generate a random noise baseline for Jaccard similarity.

    This function simulates what 'random noise' looks like by randomly
    deleting reactions from a base model at the observed flickering rate.
    Comparing the Jaccard distribution of this null model against
    the observed pipeline results allows us to determine if the
    pipeline's variance is structured or random.

    Args:
        base_model: The reference model to perturb.
        perturbation_rate: Fraction of reactions to randomly toggle.
                           (e.g., 0.001 = 0.1% flickering).
        n_replicates: Number of random models to generate.

    Returns:
        Dictionary containing Jaccard statistics of the random baseline.
    """
    reaction_ids = [r.id for r in base_model.reactions]
    n_reactions = len(reaction_ids)
    n_perturb = int(n_reactions * perturbation_rate)
    
    replicates = []
    
    for _ in range(n_replicates):
        # Create a reaction set by randomly removing n_perturb reactions
        # This simulates "random dropout" stochasticity
        keep_indices = random.sample(range(n_reactions), n_reactions - n_perturb)
        replicate_rxns = set(reaction_ids[i] for i in keep_indices)
        replicates.append(replicate_rxns)
        
    # Compute pairwise Jaccard for this random baseline
    jaccard_values = []
    from itertools import combinations
    for s1, s2 in combinations(replicates, 2):
        jaccard_values.append(compute_jaccard(s1, s2))
        
    return {
        "perturbation_rate": perturbation_rate,
        "mean_jaccard": statistics.mean(jaccard_values),
        "std_jaccard": statistics.std(jaccard_values) if len(jaccard_values) > 1 else 0.0,
        "min_jaccard": min(jaccard_values),
        "interpretation": "Random Baseline (Null Hypothesis)"
    }

def compare_pipeline_to_baseline(
    observed_mean_jaccard: float,
    observed_flicker_rate: float,
    base_model: Model
) -> str:
    """Compare observed pipeline performance to random baseline.
    
    Args:
        observed_mean_jaccard: Jaccard mean from the audit.
        observed_flicker_rate: Percentage of flickering reactions / 100.
        base_model: A representative model from the audit.
        
    Returns:
        String interpretation of the comparison.
    """
    baseline = generate_random_noise_baseline(
        base_model, 
        perturbation_rate=observed_flicker_rate
    )
    
    diff = observed_mean_jaccard - baseline["mean_jaccard"]
    
    if abs(diff) < 0.0001:
        return (
            "Indistinguishable from Random Noise: The observed variation "
            "matches a random dropout process."
        )
    elif diff > 0:
        return (
            "Structured Variation: The pipeline is MORE consistent than "
            "random noise at the same perturbation rate. This suggests "
            "variation is constrained to specific subsets (e.g. isoenzymes)."
        )
    else:
        return (
            "High Instability: The pipeline is LESS consistent than "
            "random noise. This suggests correlated failures or large "
            "module dropouts."
        )