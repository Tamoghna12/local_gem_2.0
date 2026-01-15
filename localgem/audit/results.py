"""Data classes for stochasticity audit results.

This module defines the core data structures used throughout the audit system:
- PhenotypeResult: Growth prediction on a single medium
- RunResult: Single pipeline run outcome
- AuditResult: Complete audit with statistics
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class PhenotypeResult:
    """Result of phenotype prediction on a single medium.

    Attributes:
        media: Name of the growth medium tested
        growth: Whether growth was predicted (objective > threshold)
        objective_value: FBA objective value
    """

    media: str
    growth: bool
    objective_value: float

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "media": self.media,
            "growth": self.growth,
            "objective_value": self.objective_value,
        }


@dataclass
class RunResult:
    """Result of a single pipeline run.

    Attributes:
        run_id: Sequential run identifier
        success: Whether the pipeline completed successfully
        content_hash: SHA256 hash of model content (None if failed)
        reaction_ids: Set of reaction IDs in the model
        reaction_count: Number of reactions
        metabolite_count: Number of metabolites
        gene_count: Number of genes
        phenotypes: Mapping of media name to growth boolean
        runtime_seconds: Wall clock time for the run
        error: Error message if failed
        model_path: Path to generated model file
    """

    run_id: int
    success: bool
    content_hash: str | None = None
    reaction_ids: set[str] = field(default_factory=set)
    reaction_count: int = 0
    metabolite_count: int = 0
    gene_count: int = 0
    phenotypes: dict[str, bool] = field(default_factory=dict)
    runtime_seconds: float = 0.0
    error: str | None = None
    model_path: Path | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "run_id": self.run_id,
            "success": self.success,
            "content_hash": self.content_hash,
            "reaction_count": self.reaction_count,
            "metabolite_count": self.metabolite_count,
            "gene_count": self.gene_count,
            "phenotypes": self.phenotypes,
            "runtime_seconds": round(self.runtime_seconds, 2),
            "error": self.error,
        }


@dataclass
class AuditResult:
    """Complete stochasticity audit results.

    This class aggregates all runs and computes reproducibility statistics
    including Jaccard similarity, flickering reactions, and biological impact.

    Attributes:
        pipeline: Name of the reconstruction pipeline
        input_file: Path to input file
        num_runs: Total number of runs attempted
        num_successful: Number of successful runs
        started_at: ISO timestamp of audit start
        completed_at: ISO timestamp of audit completion
        runs: List of individual RunResult objects
        unique_hashes: Number of unique model content hashes
        hash_counts: Mapping of hash to occurrence count
        all_reactions: Union of all reactions across runs
        core_reactions: Intersection of reactions (in ALL runs)
        flickering_reactions: Reactions in SOME but not ALL runs
        phenotype_impact: Whether phenotype predictions differ
        flickering_phenotypes: Media where predictions differ
        jaccard_values: List of pairwise Jaccard similarities
        jaccard_mean/std/min/max: Jaccard statistics
        reaction_count_mean/std: Reaction count statistics
    """

    # Metadata
    pipeline: str
    input_file: str
    num_runs: int
    num_successful: int
    started_at: str
    completed_at: str | None = None

    # Individual runs
    runs: list[RunResult] = field(default_factory=list)

    # Unique outputs
    unique_hashes: int = 0
    hash_counts: dict[str, int] = field(default_factory=dict)

    # Reaction statistics
    all_reactions: set[str] = field(default_factory=set)
    core_reactions: set[str] = field(default_factory=set)
    flickering_reactions: set[str] = field(default_factory=set)

    # Biological Impact
    phenotype_impact: bool = False
    flickering_phenotypes: set[str] = field(default_factory=set)

    # Pairwise Jaccard statistics
    jaccard_values: list[float] = field(default_factory=list)
    jaccard_mean: float | None = None
    jaccard_std: float | None = None
    jaccard_min: float | None = None
    jaccard_max: float | None = None
    jaccard_ci95: tuple[float, float] | None = None

    # Reaction count statistics
    reaction_count_mean: float | None = None
    reaction_count_std: float | None = None

    @property
    def is_deterministic(self) -> bool:
        """Whether all runs produced identical models."""
        return self.unique_hashes == 1

    @property
    def flickering_percentage(self) -> float:
        """Percentage of reactions that flicker."""
        if not self.all_reactions:
            return 0.0
        return len(self.flickering_reactions) / len(self.all_reactions) * 100

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "metadata": {
                "pipeline": self.pipeline,
                "input_file": self.input_file,
                "num_runs": self.num_runs,
                "num_successful": self.num_successful,
                "started_at": self.started_at,
                "completed_at": self.completed_at,
            },
            "reproducibility": {
                "unique_hashes": self.unique_hashes,
                "hash_distribution": self.hash_counts,
                "is_deterministic": self.is_deterministic,
            },
            "biological_impact": {
                "has_impact": self.phenotype_impact,
                "flickering_media": sorted(self.flickering_phenotypes),
            },
            "reaction_analysis": {
                "total_unique_reactions": len(self.all_reactions),
                "core_reactions": len(self.core_reactions),
                "flickering_reactions": len(self.flickering_reactions),
                "flickering_reaction_ids": sorted(self.flickering_reactions),
                "flickering_percentage": round(self.flickering_percentage, 2),
            },
            "jaccard_statistics": {
                "mean": round(self.jaccard_mean, 6) if self.jaccard_mean is not None else None,
                "std": round(self.jaccard_std, 6) if self.jaccard_std is not None else None,
                "min": round(self.jaccard_min, 6) if self.jaccard_min is not None else None,
                "max": round(self.jaccard_max, 6) if self.jaccard_max is not None else None,
                "ci95": self.jaccard_ci95,
            },
            "reaction_count_statistics": {
                "mean": round(self.reaction_count_mean, 1) if self.reaction_count_mean is not None else None,
                "std": round(self.reaction_count_std, 2) if self.reaction_count_std is not None else None,
            },
            "runs": [r.to_dict() for r in self.runs],
        }
