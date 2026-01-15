"""Domain constants for LocalGEM.

This module centralizes magic numbers and threshold values used throughout
the codebase. Each constant includes documentation explaining its purpose
and source (if applicable).

References:
    - MEMOTE: https://memote.io/
    - COBRApy: https://cobrapy.readthedocs.io/
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

# =============================================================================
# FBA Thresholds
# =============================================================================

@dataclass(frozen=True)
class FBAThresholds:
    """Thresholds for Flux Balance Analysis interpretation.

    These thresholds determine when a flux value is considered significant,
    zero, or optimal. Values based on COBRApy defaults and numerical
    stability considerations.

    References:
        - COBRApy uses 1e-6 as default feasibility tolerance
        - CPLEX/Gurobi default tolerances are typically 1e-6 to 1e-9
    """

    # Threshold below which a flux is considered zero (no growth)
    # Used to distinguish blocked reactions from active ones
    ZERO_FLUX: Final[float] = 1e-6

    # Minimum objective value to consider FBA feasible/growing
    # If objective < this value, model is considered non-growing
    MIN_GROWTH: Final[float] = 1e-6

    # Minimum improvement in objective to consider significant
    # Used for delta calculations in patch evaluation
    SIGNIFICANT_IMPROVEMENT: Final[float] = 1e-6

    # Threshold for flux variability (FVA)
    # Reactions with |min| < this AND |max| < this are blocked
    BLOCKED_REACTION: Final[float] = 1e-9


FBA = FBAThresholds()


# =============================================================================
# Safety Check Thresholds
# =============================================================================

@dataclass(frozen=True)
class SafetyThresholds:
    """Thresholds for safety checks in patch evaluation.

    These values determine when a change is considered safe or potentially
    harmful. Based on metabolic engineering best practices and empirical
    testing.
    """

    # Maximum allowed growth reduction (fraction of original)
    # If patched_growth / original_growth < this, growth is "destroyed"
    MAX_GROWTH_REDUCTION: Final[float] = 0.1  # 90% loss

    # Maximum number of orphan metabolites to report in detail
    MAX_ORPHANS_TO_REPORT: Final[int] = 10

    # Maximum number of unbalanced reactions to report in detail
    MAX_UNBALANCED_TO_REPORT: Final[int] = 10

    # Maximum number of invalid GPRs to report in detail
    MAX_INVALID_GPRS_TO_REPORT: Final[int] = 10


SAFETY = SafetyThresholds()


# =============================================================================
# MEMOTE Quality Thresholds
# =============================================================================

@dataclass(frozen=True)
class MEMOTEThresholds:
    """Thresholds for MEMOTE quality score interpretation.

    Based on MEMOTE scoring system (0-100 scale) and publication
    standards for genome-scale metabolic models.

    References:
        Lieven et al. (2020). MEMOTE for standardized genome-scale
        metabolic model testing. Nature Biotechnology.
        https://doi.org/10.1038/s41587-020-0446-y
    """

    # Score thresholds for quality assessment
    EXCELLENT: Final[float] = 80.0  # Publication-ready
    GOOD: Final[float] = 70.0  # Usable with minor issues
    ACCEPTABLE: Final[float] = 50.0  # Needs improvement
    POOR: Final[float] = 30.0  # Significant issues

    # Category-specific thresholds
    CONSISTENCY_MIN: Final[float] = 60.0  # Mass/charge balance
    ANNOTATION_MIN: Final[float] = 40.0  # Identifiers coverage

    # Improvement thresholds
    SIGNIFICANT_IMPROVEMENT: Final[float] = 5.0  # Points gained


MEMOTE = MEMOTEThresholds()


# =============================================================================
# Pipeline Timeouts
# =============================================================================

@dataclass(frozen=True)
class PipelineTimeouts:
    """Timeout values for external tool execution (in seconds).

    These values are based on empirical testing with typical genome sizes.
    Larger genomes may require increased timeouts.

    Empirical Basis:
        Values derived from benchmarking on the LocalGEM minimal benchmark set:
        - E. coli K-12 MG1655 (~4.6 Mbp): ~10-30 min per step
        - B. subtilis 168 (~4.2 Mbp): ~8-25 min per step
        - Larger genomes (10+ Mbp): May approach timeout limits

        Timeouts set to 2-3x typical completion times to allow for:
        - System load variation
        - Large genome processing
        - Database access delays

    Configuration:
        For very large genomes or slow systems, these can be overridden
        via environment variables (not yet implemented) or by subclassing
        PipelineAdapter with custom timeout values.
    """

    # CarveMe reconstruction
    # Typical: 5-30 min for standard genomes, up to 60 min for large genomes
    # Bottleneck: DIAMOND alignment against BiGG database
    CARVEME: Final[int] = 3600  # 1 hour

    # gapseq individual steps
    # Find: Most time-intensive due to pathway prediction
    # Typical: 30-90 min for standard genomes
    GAPSEQ_FIND: Final[int] = 7200  # 2 hours

    # Transport: Faster as it only searches transport proteins
    # Typical: 10-30 min
    GAPSEQ_TRANSPORT: Final[int] = 3600  # 1 hour

    # Draft: Model assembly from predicted reactions
    # Typical: 5-20 min
    GAPSEQ_DRAFT: Final[int] = 3600  # 1 hour

    # Fill: Gap-filling with media constraints
    # Typical: 10-40 min, depends on gap count
    GAPSEQ_FILL: Final[int] = 3600  # 1 hour

    # MEMOTE analysis
    # Typical: 1-10 min depending on model size
    MEMOTE: Final[int] = 600  # 10 minutes

    # Version detection (quick commands)
    VERSION_CHECK: Final[int] = 10

    # Database operations
    GIT_CLONE: Final[int] = 300  # 5 minutes
    DATABASE_SETUP: Final[int] = 1800  # 30 minutes

    # Default for subprocess calls
    DEFAULT: Final[int] = 120  # 2 minutes


TIMEOUTS = PipelineTimeouts()


# =============================================================================
# Model Structure Constants
# =============================================================================

@dataclass(frozen=True)
class ModelStructure:
    """Constants related to model structure and conventions.

    Based on BiGG/SBML conventions and common metabolic modeling practices.
    """

    # Exchange reaction prefixes (boundary reactions)
    EXCHANGE_PREFIXES: Final[tuple[str, ...]] = ("EX_", "DM_", "SK_", "sink_")

    # Common compartment identifiers
    CYTOSOL: Final[str] = "c"
    EXTRACELLULAR: Final[str] = "e"
    PERIPLASM: Final[str] = "p"
    MITOCHONDRIA: Final[str] = "m"

    # Valid FASTA extensions
    NUCLEOTIDE_EXTENSIONS: Final[tuple[str, ...]] = (".fna", ".fasta", ".fa", ".ffn", ".frn")
    PROTEIN_EXTENSIONS: Final[tuple[str, ...]] = (".faa",)
    ALL_FASTA_EXTENSIONS: Final[tuple[str, ...]] = NUCLEOTIDE_EXTENSIONS + PROTEIN_EXTENSIONS

    # Model file extensions
    SBML_EXTENSIONS: Final[tuple[str, ...]] = (".xml", ".sbml")
    JSON_EXTENSION: Final[str] = ".json"


MODEL = ModelStructure()


# =============================================================================
# Reporting Limits
# =============================================================================

@dataclass(frozen=True)
class ReportingLimits:
    """Limits for report generation and output formatting."""

    # Maximum items to show in detailed lists
    MAX_ISSUES_DETAILED: Final[int] = 20
    MAX_REACTIONS_TO_LIST: Final[int] = 50
    MAX_METABOLITES_TO_LIST: Final[int] = 50

    # String truncation limits
    VERSION_STRING_MAX: Final[int] = 60
    ERROR_MESSAGE_MAX: Final[int] = 500

    # File name limits
    FILENAME_MAX_LENGTH: Final[int] = 255
    IDENTIFIER_MAX_LENGTH: Final[int] = 128


REPORTING = ReportingLimits()


# =============================================================================
# Reproducibility Constants
# =============================================================================

@dataclass(frozen=True)
class ReproducibilitySettings:
    """Constants for reproducible execution modes.

    These settings ensure deterministic model reconstruction by controlling
    sources of non-determinism in upstream tools (DIAMOND, BLAST, etc.).

    References:
        - Buchfink B, et al. (2015). DIAMOND uses randomized seeding for
          k-mer hashing. Multi-threaded execution introduces additional
          non-determinism from thread scheduling.
        - Machado D, et al. (2018). CarveMe paper notes DIAMOND non-determinism.
    """

    # Number of threads for deterministic DIAMOND alignment
    REPRODUCIBLE_THREADS: Final[int] = 1

    # BLAST bit score threshold (gapseq default)
    BLAST_BIT_SCORE: Final[int] = 50

    # Whether to canonicalize GPR rules (sort gene IDs in OR clauses)
    # This resolves ordering non-determinism from set iteration
    CANONICALIZE_GPRS: Final[bool] = True


REPRODUCIBILITY = ReproducibilitySettings()
