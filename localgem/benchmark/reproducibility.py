"""Reproducibility quantification for GEM reconstruction pipelines.

This module provides comprehensive reproducibility analysis:

1. Fast mode (multi-threaded):
   - Distribution of Jaccard similarity between repeated runs
   - Objective value variance
   - Reaction count variance

2. Reproducible mode (single-threaded):
   - Exact content hash equality verification
   - Bit-identical model verification

Output is suitable for publication figures/tables demonstrating
reproducibility characteristics of the reconstruction pipelines.

References:
- Machado D, et al. (2018). Fast automated reconstruction of genome-scale
  metabolic models for microbial species and communities. Nucleic Acids Res.
  (CarveMe uses multi-threaded DIAMOND which is non-deterministic)
"""

from __future__ import annotations

import json
import statistics
from dataclasses import dataclass, field
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
from typing import Any

import cobra
from cobra import Model

from localgem.core.checksums import compute_model_content_hash
from localgem.core.logging import get_logger
from localgem.pipelines.base import PipelineAdapter
from localgem.qc.memote import MemoteRunner
from localgem.validation.phenotype import CARBON_SOURCES, MINIMAL_MEDIUM_BASE

# Key exchange reactions to track for sign agreement
KEY_EXCHANGES = [
    "EX_glc__D_e",  # Glucose
    "EX_o2_e",  # Oxygen
    "EX_co2_e",  # CO2
    "EX_h2o_e",  # Water
    "EX_nh4_e",  # Ammonium
    "EX_pi_e",  # Phosphate
    "EX_ac_e",  # Acetate
    "EX_for_e",  # Formate
    "EX_etoh_e",  # Ethanol
    "EX_lac__D_e",  # Lactate
]

logger = get_logger(__name__)


@dataclass
class RunResult:
    """Result of a single pipeline run for reproducibility analysis."""

    run_id: int
    success: bool
    model_path: Path | None = None
    content_hash: str | None = None
    reaction_count: int = 0
    metabolite_count: int = 0
    gene_count: int = 0
    objective_value: float | None = None
    runtime_seconds: float = 0.0
    error: str | None = None

    # Reaction IDs for Jaccard computation
    reaction_ids: set[str] = field(default_factory=set)

    # Functional equivalence: growth/no-growth per carbon source
    # Maps carbon_source -> (predicted_growth: bool, objective_value: float)
    carbon_source_growth: dict[str, tuple[bool, float]] = field(default_factory=dict)

    # Exchange flux signs (for key exchanges)
    # Maps exchange_id -> flux_sign (-1, 0, or 1)
    exchange_signs: dict[str, int] = field(default_factory=dict)


@dataclass
class PairwiseComparison:
    """Comparison between two runs."""

    run_a: int
    run_b: int
    reaction_jaccard: float
    metabolite_jaccard: float
    gene_jaccard: float
    objective_delta: float | None = None
    content_hashes_match: bool = False

    # Functional equivalence metrics
    growth_agreement_rate: float | None = None  # Fraction of carbon sources with same growth prediction
    exchange_sign_agreement: float | None = None  # Fraction of exchanges with same sign

    # Differing reactions for transparency
    reactions_only_a: set[str] = field(default_factory=set)
    reactions_only_b: set[str] = field(default_factory=set)


@dataclass
class ReproducibilityResult:
    """Complete reproducibility analysis results."""

    # Metadata
    pipeline: str
    mode: str  # "fast" or "reproducible"
    genome_id: str
    num_runs: int
    analyzed_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    # Individual run results
    runs: list[RunResult] = field(default_factory=list)

    # Pairwise comparisons
    comparisons: list[PairwiseComparison] = field(default_factory=list)

    # Aggregate statistics for Jaccard
    jaccard_mean: float | None = None
    jaccard_std: float | None = None
    jaccard_min: float | None = None
    jaccard_max: float | None = None

    # Objective value statistics
    objective_mean: float | None = None
    objective_std: float | None = None
    objective_cv: float | None = None  # Coefficient of variation

    # Reaction count statistics
    reaction_count_mean: float | None = None
    reaction_count_std: float | None = None

    # Reproducible mode: exact equality
    all_hashes_identical: bool = False
    unique_hashes: int = 0

    # Success rate
    success_rate: float = 0.0

    # Functional equivalence aggregate statistics
    growth_agreement_mean: float | None = None  # Mean pairwise growth agreement
    growth_agreement_min: float | None = None
    exchange_sign_agreement_mean: float | None = None
    exchange_sign_agreement_min: float | None = None

    # Carbon sources tested
    carbon_sources_tested: int = 0

    # Differing reactions summary (for transparency)
    all_differing_reactions: set[str] = field(default_factory=set)
    diff_reactions_are_isoenzymes: bool = False  # True if differences are alternative enzymes

    # MEMOTE quality score (0-100 scale)
    memote_score: float | None = None
    memote_html_path: Path | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "metadata": {
                "pipeline": self.pipeline,
                "mode": self.mode,
                "genome_id": self.genome_id,
                "num_runs": self.num_runs,
                "analyzed_at": self.analyzed_at,
                "success_rate": round(self.success_rate, 4),
            },
            "jaccard_statistics": {
                "mean": round(self.jaccard_mean, 4) if self.jaccard_mean else None,
                "std": round(self.jaccard_std, 4) if self.jaccard_std else None,
                "min": round(self.jaccard_min, 4) if self.jaccard_min else None,
                "max": round(self.jaccard_max, 4) if self.jaccard_max else None,
            },
            "objective_statistics": {
                "mean": round(self.objective_mean, 6) if self.objective_mean else None,
                "std": round(self.objective_std, 6) if self.objective_std else None,
                "cv": round(self.objective_cv, 4) if self.objective_cv else None,
            },
            "reaction_count_statistics": {
                "mean": round(self.reaction_count_mean, 1) if self.reaction_count_mean else None,
                "std": round(self.reaction_count_std, 2) if self.reaction_count_std else None,
            },
            "exact_reproducibility": {
                "all_hashes_identical": self.all_hashes_identical,
                "unique_hashes": self.unique_hashes,
            },
            "functional_equivalence": {
                "growth_agreement_mean": round(self.growth_agreement_mean, 4) if self.growth_agreement_mean else None,
                "growth_agreement_min": round(self.growth_agreement_min, 4) if self.growth_agreement_min else None,
                "exchange_sign_agreement_mean": round(self.exchange_sign_agreement_mean, 4) if self.exchange_sign_agreement_mean else None,
                "exchange_sign_agreement_min": round(self.exchange_sign_agreement_min, 4) if self.exchange_sign_agreement_min else None,
                "carbon_sources_tested": self.carbon_sources_tested,
            },
            "structural_variance": {
                "differing_reactions": sorted(self.all_differing_reactions),
                "num_differing_reactions": len(self.all_differing_reactions),
                "variance_interpretation": (
                    "bit_identical" if not self.all_differing_reactions else
                    "isoenzyme_alternatives" if self.diff_reactions_are_isoenzymes else
                    "structural_differences"
                ),
            },
            "memote": {
                "score": round(self.memote_score, 1) if self.memote_score else None,
                "html_report": str(self.memote_html_path) if self.memote_html_path else None,
            },
            "runs": [
                {
                    "run_id": r.run_id,
                    "success": r.success,
                    "content_hash": r.content_hash,
                    "reaction_count": r.reaction_count,
                    "objective_value": round(r.objective_value, 6) if r.objective_value else None,
                    "runtime_seconds": round(r.runtime_seconds, 2),
                    "error": r.error,
                }
                for r in self.runs
            ],
            "pairwise_jaccards": [
                {
                    "runs": [c.run_a, c.run_b],
                    "reaction_jaccard": round(c.reaction_jaccard, 4),
                    "hashes_match": c.content_hashes_match,
                }
                for c in self.comparisons
            ],
        }

    def to_csv_row(self) -> dict[str, Any]:
        """Convert to flat row for CSV output."""
        return {
            "genome_id": self.genome_id,
            "pipeline": self.pipeline,
            "mode": self.mode,
            "n_runs": self.num_runs,
            "jaccard_mean": round(self.jaccard_mean, 4) if self.jaccard_mean else None,
            "jaccard_std": round(self.jaccard_std, 4) if self.jaccard_std else None,
            "jaccard_min": round(self.jaccard_min, 4) if self.jaccard_min else None,
            "jaccard_max": round(self.jaccard_max, 4) if self.jaccard_max else None,
            "objective_cv": round(self.objective_cv, 4) if self.objective_cv else None,
            "num_rxns_mean": round(self.reaction_count_mean, 1) if self.reaction_count_mean else None,
            "num_rxns_std": round(self.reaction_count_std, 2) if self.reaction_count_std else None,
            "exact_hash_all_equal": self.all_hashes_identical,
            "growth_agreement_mean": round(self.growth_agreement_mean, 4) if self.growth_agreement_mean else None,
            "growth_agreement_min": round(self.growth_agreement_min, 4) if self.growth_agreement_min else None,
            "exchange_sign_agreement_mean": round(self.exchange_sign_agreement_mean, 4) if self.exchange_sign_agreement_mean else None,
            "memote_score": round(self.memote_score, 1) if self.memote_score else None,
            "num_diff_reactions": len(self.all_differing_reactions),
            "diff_reactions": ";".join(sorted(self.all_differing_reactions)) if self.all_differing_reactions else "",
        }

    def save(self, path: Path) -> None:
        """Save results to JSON."""
        path.write_text(json.dumps(self.to_dict(), indent=2))
        logger.info(f"Reproducibility results saved to {path}")


def compute_jaccard(set_a: set, set_b: set) -> float:
    """Compute Jaccard similarity between two sets."""
    if not set_a and not set_b:
        return 1.0  # Both empty = identical
    intersection = len(set_a & set_b)
    union = len(set_a | set_b)
    return intersection / union if union > 0 else 0.0


def analyze_reproducibility(
    pipeline: PipelineAdapter,
    fasta_path: Path,
    output_base_dir: Path,
    *,
    num_runs: int = 5,
    mode: str = "fast",
    media: str = "M9",
    threads: int = 4,
    genome_id: str = "",
    run_memote: bool = True,
) -> ReproducibilityResult:
    """Run reproducibility analysis on a pipeline.

    Args:
        pipeline: Pipeline adapter to test.
        fasta_path: Path to input FASTA file.
        output_base_dir: Base directory for outputs.
        num_runs: Number of repeated runs.
        mode: "fast" (multi-threaded) or "reproducible" (single-threaded).
        media: Growth medium for gap-filling.
        threads: Number of threads (ignored in reproducible mode).
        genome_id: Identifier for the genome.
        run_memote: Whether to run MEMOTE quality scoring (default: True).

    Returns:
        ReproducibilityResult with complete analysis.
    """
    if not genome_id:
        genome_id = fasta_path.stem

    reproducible = mode == "reproducible"
    actual_threads = 1 if reproducible else threads

    result = ReproducibilityResult(
        pipeline=pipeline.name,
        mode=mode,
        genome_id=genome_id,
        num_runs=num_runs,
    )

    logger.info(
        f"Starting reproducibility analysis: {pipeline.name}, "
        f"{num_runs} runs, mode={mode}"
    )

    # Run the pipeline multiple times
    for i in range(num_runs):
        run_output = output_base_dir / f"run_{i+1}"
        run_output.mkdir(parents=True, exist_ok=True)

        logger.info(f"Run {i+1}/{num_runs}...")

        try:
            pipeline_result = pipeline.run(
                fasta=fasta_path,
                output_dir=run_output,
                media=media,
                threads=actual_threads,
                reproducible=reproducible,
            )

            run_result = RunResult(
                run_id=i + 1,
                success=pipeline_result.success,
                runtime_seconds=pipeline_result.duration_seconds or 0.0,
                error=pipeline_result.error,
            )

            if pipeline_result.success and pipeline_result.model_path:
                run_result.model_path = pipeline_result.model_path

                # Compute content hash
                run_result.content_hash = compute_model_content_hash(
                    pipeline_result.model_path
                )

                # Load model for analysis
                model = cobra.io.read_sbml_model(str(pipeline_result.model_path))
                run_result.reaction_count = len(model.reactions)
                run_result.metabolite_count = len(model.metabolites)
                run_result.gene_count = len(model.genes)
                run_result.reaction_ids = set(r.id for r in model.reactions)

                # FBA for default objective
                try:
                    solution = model.optimize()
                    if solution.status == "optimal":
                        run_result.objective_value = solution.objective_value

                        # Capture exchange flux signs
                        for ex_id in KEY_EXCHANGES:
                            if ex_id in [r.id for r in model.reactions]:
                                flux = solution.fluxes.get(ex_id, 0.0)
                                run_result.exchange_signs[ex_id] = _sign(flux)
                except Exception:
                    pass

                # Test carbon source utilization for functional equivalence
                run_result.carbon_source_growth = _test_carbon_sources(
                    model, growth_threshold=1e-6
                )

            result.runs.append(run_result)

        except Exception as e:
            logger.exception(f"Run {i+1} failed with exception")
            result.runs.append(
                RunResult(run_id=i + 1, success=False, error=str(e))
            )

    # Compute statistics
    _compute_statistics(result)

    # Run MEMOTE on one successful model (first run)
    if run_memote:
        _run_memote_scoring(result, output_base_dir)

    return result


def _run_memote_scoring(
    result: ReproducibilityResult,
    output_base_dir: Path,
) -> None:
    """Run MEMOTE scoring on one successful model from the experiment.

    Args:
        result: ReproducibilityResult to update with MEMOTE score.
        output_base_dir: Base directory for MEMOTE output.
    """
    # Find first successful run with a model path
    successful_run = next(
        (r for r in result.runs if r.success and r.model_path),
        None
    )

    if not successful_run or not successful_run.model_path:
        logger.warning("No successful model found for MEMOTE scoring")
        return

    runner = MemoteRunner()
    if not runner.is_available():
        logger.warning("MEMOTE is not installed, skipping quality scoring")
        return

    memote_dir = output_base_dir / "memote"
    memote_dir.mkdir(parents=True, exist_ok=True)

    logger.info(f"Running MEMOTE on {successful_run.model_path.name}...")

    try:
        memote_result = runner.run(
            model_path=successful_run.model_path,
            output_dir=memote_dir,
        )

        if memote_result.success:
            # MemoteRunner already returns score on 0-100 scale
            result.memote_score = memote_result.total_score
            result.memote_html_path = memote_result.html_path
            logger.info(f"MEMOTE score: {result.memote_score:.1f}%")
        else:
            logger.warning(f"MEMOTE failed: {memote_result.error}")

    except Exception as e:
        logger.exception(f"MEMOTE scoring failed: {e}")


def _sign(x: float, threshold: float = 1e-9) -> int:
    """Return sign of a number: -1, 0, or 1."""
    if x > threshold:
        return 1
    elif x < -threshold:
        return -1
    return 0


def _test_carbon_sources(
    model: Model,
    growth_threshold: float = 1e-6,
) -> dict[str, tuple[bool, float]]:
    """Test growth on common carbon sources for functional equivalence.

    Returns dict mapping carbon_source -> (can_grow: bool, objective_value: float).
    """
    results = {}
    model_exchange_ids = {r.id for r in model.exchanges}

    # Test a subset of carbon sources for speed
    test_sources = ["glucose", "acetate", "glycerol", "succinate", "lactate"]

    with model:
        # Close all carbon exchanges first
        for rxn in model.exchanges:
            rxn.lower_bound = 0.0

        # Open minimal medium base
        for ex_id, bound in MINIMAL_MEDIUM_BASE.items():
            if ex_id in model_exchange_ids:
                try:
                    model.reactions.get_by_id(ex_id).lower_bound = bound
                except KeyError:
                    pass

        # Test each carbon source
        for source_name in test_sources:
            ex_id = CARBON_SOURCES.get(source_name)
            if not ex_id or ex_id not in model_exchange_ids:
                continue

            with model:
                try:
                    model.reactions.get_by_id(ex_id).lower_bound = -10.0
                    solution = model.optimize()
                    obj_value = (
                        solution.objective_value
                        if solution.status == "optimal"
                        else 0.0
                    )
                    can_grow = obj_value > growth_threshold
                    results[source_name] = (can_grow, obj_value)
                except Exception:
                    results[source_name] = (False, 0.0)

    return results


def _compute_statistics(result: ReproducibilityResult) -> None:
    """Compute aggregate statistics from individual runs."""
    successful_runs = [r for r in result.runs if r.success]
    result.success_rate = len(successful_runs) / len(result.runs) if result.runs else 0

    if len(successful_runs) < 2:
        logger.warning("Not enough successful runs for comparison")
        return

    # Pairwise comparisons
    for run_a, run_b in combinations(successful_runs, 2):
        only_a = run_a.reaction_ids - run_b.reaction_ids
        only_b = run_b.reaction_ids - run_a.reaction_ids

        comparison = PairwiseComparison(
            run_a=run_a.run_id,
            run_b=run_b.run_id,
            reaction_jaccard=compute_jaccard(run_a.reaction_ids, run_b.reaction_ids),
            metabolite_jaccard=0.0,  # Could add if needed
            gene_jaccard=0.0,  # Could add if needed
            content_hashes_match=(
                run_a.content_hash == run_b.content_hash
                if run_a.content_hash and run_b.content_hash
                else False
            ),
            reactions_only_a=only_a,
            reactions_only_b=only_b,
        )

        # Track all differing reactions
        result.all_differing_reactions.update(only_a)
        result.all_differing_reactions.update(only_b)

        if run_a.objective_value is not None and run_b.objective_value is not None:
            comparison.objective_delta = abs(
                run_a.objective_value - run_b.objective_value
            )

        # Compute functional equivalence: growth agreement
        common_sources = set(run_a.carbon_source_growth.keys()) & set(
            run_b.carbon_source_growth.keys()
        )
        if common_sources:
            agreements = sum(
                1
                for src in common_sources
                if run_a.carbon_source_growth[src][0] == run_b.carbon_source_growth[src][0]
            )
            comparison.growth_agreement_rate = agreements / len(common_sources)

        # Compute exchange sign agreement
        common_exchanges = set(run_a.exchange_signs.keys()) & set(
            run_b.exchange_signs.keys()
        )
        if common_exchanges:
            sign_agreements = sum(
                1
                for ex in common_exchanges
                if run_a.exchange_signs[ex] == run_b.exchange_signs[ex]
            )
            comparison.exchange_sign_agreement = sign_agreements / len(common_exchanges)

        result.comparisons.append(comparison)

    # Jaccard statistics
    jaccards = [c.reaction_jaccard for c in result.comparisons]
    if jaccards:
        result.jaccard_mean = statistics.mean(jaccards)
        result.jaccard_min = min(jaccards)
        result.jaccard_max = max(jaccards)
        if len(jaccards) > 1:
            result.jaccard_std = statistics.stdev(jaccards)
        else:
            result.jaccard_std = 0.0

    # Objective value statistics
    objectives = [r.objective_value for r in successful_runs if r.objective_value is not None]
    if objectives:
        result.objective_mean = statistics.mean(objectives)
        if len(objectives) > 1:
            result.objective_std = statistics.stdev(objectives)
            if result.objective_mean > 0:
                result.objective_cv = result.objective_std / result.objective_mean
        else:
            result.objective_std = 0.0
            result.objective_cv = 0.0

    # Reaction count statistics
    rxn_counts = [r.reaction_count for r in successful_runs]
    if rxn_counts:
        result.reaction_count_mean = statistics.mean(rxn_counts)
        if len(rxn_counts) > 1:
            result.reaction_count_std = statistics.stdev(rxn_counts)
        else:
            result.reaction_count_std = 0.0

    # Exact reproducibility check
    hashes = [r.content_hash for r in successful_runs if r.content_hash]
    result.unique_hashes = len(set(hashes))
    result.all_hashes_identical = result.unique_hashes == 1 and len(hashes) == len(successful_runs)

    # Functional equivalence aggregate statistics
    growth_rates = [
        c.growth_agreement_rate
        for c in result.comparisons
        if c.growth_agreement_rate is not None
    ]
    if growth_rates:
        result.growth_agreement_mean = statistics.mean(growth_rates)
        result.growth_agreement_min = min(growth_rates)

    exchange_rates = [
        c.exchange_sign_agreement
        for c in result.comparisons
        if c.exchange_sign_agreement is not None
    ]
    if exchange_rates:
        result.exchange_sign_agreement_mean = statistics.mean(exchange_rates)
        result.exchange_sign_agreement_min = min(exchange_rates)

    # Count carbon sources tested
    if successful_runs:
        result.carbon_sources_tested = len(successful_runs[0].carbon_source_growth)


def generate_reproducibility_report(
    results: list[ReproducibilityResult],
    output_path: Path,
) -> None:
    """Generate a markdown report for reproducibility analysis.

    Args:
        results: List of reproducibility results.
        output_path: Path to save the report.
    """
    lines = [
        "# Reproducibility Analysis Report",
        "",
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        "",
        "## Summary",
        "",
        "This report quantifies reproducibility characteristics of GEM reconstruction",
        "pipelines across repeated runs with identical inputs.",
        "",
        "### Modes",
        "",
        "- **Fast mode**: Multi-threaded DIAMOND alignment. Non-deterministic due to",
        "  thread scheduling. Jaccard similarity quantifies run-to-run variation.",
        "- **Reproducible mode**: Single-threaded DIAMOND. Should produce bit-identical",
        "  models across runs (verified by content hash equality).",
        "",
        "## Results Table",
        "",
        "| Pipeline | Mode | Runs | Success | Jaccard Mean | Jaccard Std | Jaccard Min | CV(obj) | Exact |",
        "|----------|------|------|---------|--------------|-------------|-------------|---------|-------|",
    ]

    for r in results:
        jaccard_mean = f"{r.jaccard_mean:.3f}" if r.jaccard_mean else "N/A"
        jaccard_std = f"{r.jaccard_std:.4f}" if r.jaccard_std else "N/A"
        jaccard_min = f"{r.jaccard_min:.3f}" if r.jaccard_min else "N/A"
        cv = f"{r.objective_cv:.4f}" if r.objective_cv else "N/A"
        exact = "Yes" if r.all_hashes_identical else "No"

        lines.append(
            f"| {r.pipeline} | {r.mode} | {r.num_runs} | "
            f"{r.success_rate:.0%} | {jaccard_mean} | {jaccard_std} | "
            f"{jaccard_min} | {cv} | {exact} |"
        )

    lines.extend([
        "",
        "## Interpretation",
        "",
        "### Jaccard Similarity",
        "",
        "- **1.000**: Identical reaction sets across runs",
        "- **>0.99**: Excellent reproducibility, minimal variation",
        "- **0.95-0.99**: Good reproducibility, typical for multi-threaded alignment",
        "- **<0.95**: Poor reproducibility, investigate alignment parameters",
        "",
        "### Coefficient of Variation (CV) of Objective",
        "",
        "- **<0.01**: Objective values highly consistent",
        "- **0.01-0.05**: Minor variation in growth predictions",
        "- **>0.05**: Significant variation, may affect downstream analysis",
        "",
        "### Exact Reproducibility",
        "",
        "- **Yes**: All runs produced bit-identical models (content hash match)",
        "- **No**: Runs differ; use Jaccard to quantify variation",
        "",
    ])

    # Detailed results per pipeline/mode
    for r in results:
        lines.extend([
            f"## {r.pipeline} ({r.mode} mode)",
            "",
            f"**Genome**: {r.genome_id}",
            f"**Runs**: {r.num_runs} ({r.success_rate:.0%} success)",
            "",
            "### Run Details",
            "",
            "| Run | Reactions | Objective | Hash | Runtime |",
            "|-----|-----------|-----------|------|---------|",
        ])

        for run in r.runs:
            if run.success:
                obj = f"{run.objective_value:.4f}" if run.objective_value else "N/A"
                hash_short = run.content_hash[:16] + "..." if run.content_hash else "N/A"
                lines.append(
                    f"| {run.run_id} | {run.reaction_count} | {obj} | "
                    f"`{hash_short}` | {run.runtime_seconds:.1f}s |"
                )
            else:
                lines.append(f"| {run.run_id} | FAILED | - | - | - |")

        if r.comparisons:
            lines.extend([
                "",
                "### Pairwise Jaccard Similarities",
                "",
                "| Run A | Run B | Jaccard | Hash Match |",
                "|-------|-------|---------|------------|",
            ])

            for c in r.comparisons:
                match = "Yes" if c.content_hashes_match else "No"
                lines.append(
                    f"| {c.run_a} | {c.run_b} | {c.reaction_jaccard:.4f} | {match} |"
                )

        lines.append("")

    output_path.write_text("\n".join(lines))
    logger.info(f"Reproducibility report saved to {output_path}")


def quick_reproducibility_check(
    model_path_a: Path,
    model_path_b: Path,
) -> dict[str, Any]:
    """Quick reproducibility check between two model files.

    Args:
        model_path_a: First model file.
        model_path_b: Second model file.

    Returns:
        Dictionary with comparison metrics.
    """
    # Content hashes
    hash_a = compute_model_content_hash(model_path_a)
    hash_b = compute_model_content_hash(model_path_b)

    # Load models
    model_a = cobra.io.read_sbml_model(str(model_path_a))
    model_b = cobra.io.read_sbml_model(str(model_path_b))

    # Reaction sets
    rxns_a = set(r.id for r in model_a.reactions)
    rxns_b = set(r.id for r in model_b.reactions)

    jaccard = compute_jaccard(rxns_a, rxns_b)

    # FBA
    obj_a = None
    obj_b = None
    try:
        sol_a = model_a.optimize()
        if sol_a.status == "optimal":
            obj_a = sol_a.objective_value
    except Exception:
        pass

    try:
        sol_b = model_b.optimize()
        if sol_b.status == "optimal":
            obj_b = sol_b.objective_value
    except Exception:
        pass

    return {
        "content_hashes_match": hash_a == hash_b,
        "hash_a": hash_a,
        "hash_b": hash_b,
        "reaction_jaccard": jaccard,
        "reactions_a": len(rxns_a),
        "reactions_b": len(rxns_b),
        "reactions_shared": len(rxns_a & rxns_b),
        "reactions_only_a": len(rxns_a - rxns_b),
        "reactions_only_b": len(rxns_b - rxns_a),
        "objective_a": obj_a,
        "objective_b": obj_b,
        "objective_delta": abs(obj_a - obj_b) if obj_a and obj_b else None,
    }
