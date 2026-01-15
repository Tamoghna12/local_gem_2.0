"""Stochasticity audit module for GEM reconstruction pipelines.

This module provides tools for quantifying non-determinism in metabolic
model reconstruction. It runs a pipeline multiple times on the same input
and measures variation in outputs.

Classes:
    AuditRunner: Main class for running stochasticity audits
    AuditResult: Complete audit results with statistics
    RunResult: Single pipeline run result
    PhenotypeResult: Phenotype prediction result

Functions:
    compute_jaccard: Compute Jaccard similarity between sets
    check_phenotypes: Run FBA on a media panel

Example:
    >>> from localgem.audit import AuditRunner
    >>> runner = AuditRunner(pipeline="carveme", num_runs=5)
    >>> result = runner.run(input_file="genome.faa", output_dir="results/")
    >>> print(f"Deterministic: {result.is_deterministic}")
    >>> print(f"Unique models: {result.unique_hashes}")

CLI Usage:
    $ localgem audit run --input genome.faa --pipeline carveme --runs 5
    $ localgem audit analyze --runs-dir existing_runs/ --pipeline gapseq
"""

from localgem.audit.analysis import compute_jaccard
from localgem.audit.reporters import CSVReporter, JSONReporter, MarkdownReporter
from localgem.audit.results import AuditResult, PhenotypeResult, RunResult
from localgem.audit.runner import DEFAULT_MEDIA_PANEL, AuditRunner, check_phenotypes

__all__ = [
    # Main classes
    "AuditRunner",
    "AuditResult",
    "RunResult",
    "PhenotypeResult",
    # Functions
    "compute_jaccard",
    "check_phenotypes",
    # Reporters
    "MarkdownReporter",
    "CSVReporter",
    "JSONReporter",
    # Constants
    "DEFAULT_MEDIA_PANEL",
]
