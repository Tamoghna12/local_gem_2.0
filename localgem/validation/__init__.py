"""Validation module for stochasticity and biological significance.

This module provides methods to:
1. Validate if detected stochasticity is random noise or structured (reference.py).
2. Validate if structural differences have biological significance (biological.py).
"""

from localgem.validation.reference import (
    generate_random_noise_baseline,
    compare_pipeline_to_baseline,
)
from localgem.validation.biological import (
    validate_biological_significance,
    check_isoenzyme_equivalence,
)

__all__ = [
    "generate_random_noise_baseline",
    "compare_pipeline_to_baseline",
    "validate_biological_significance",
    "check_isoenzyme_equivalence",
]