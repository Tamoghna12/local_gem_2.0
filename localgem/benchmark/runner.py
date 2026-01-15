"""Benchmark runner for systematic evaluation.

Provides:
- Standard benchmark runner for pipeline evaluation
- Baseline vs Agent experiment runner for publication
- Integration with EvaluationRecords for agent contribution quantification

References:
- MEMOTE (Lieven et al., 2020): standardized model quality assessment
- gapseq (Zimmermann et al., 2021): phenotype-based validation approach
"""

from __future__ import annotations

import copy
import csv
import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from localgem.benchmark.datasets import BenchmarkDataset, BenchmarkOrganism
from localgem.core.checksums import compute_sha256
from localgem.core.manifest import ModelMetrics
from localgem.pipelines import CarveMe, Gapseq


@dataclass
class OrganismResult:
    """Results for a single organism."""

    organism_name: str
    pipeline: str
    success: bool
    error: str | None = None

    # Timing and resources
    build_time_seconds: float = 0.0
    qc_time_seconds: float = 0.0
    peak_memory_mb: float | None = None

    # Model metrics
    metrics: ModelMetrics | None = None

    # MEMOTE scores (multiple categories)
    memote_score: float | None = None
    memote_consistency: float | None = None
    memote_annotation: float | None = None

    # Growth predictions vs expectations
    growth_predictions: dict[str, bool] = field(default_factory=dict)
    growth_accuracy: float | None = None

    # Reproducibility info
    reproducible_mode: bool = False
    model_checksum: str | None = None

    # Paths
    model_path: Path | None = None
    memote_path: Path | None = None

    def to_csv_row(self) -> dict[str, Any]:
        """Convert to flat dictionary for CSV export."""
        row = {
            "organism": self.organism_name,
            "pipeline": self.pipeline,
            "success": self.success,
            "error": self.error or "",
            "build_time_sec": round(self.build_time_seconds, 2),
            "qc_time_sec": round(self.qc_time_seconds, 2),
            "peak_memory_mb": round(self.peak_memory_mb, 1) if self.peak_memory_mb else "",
            "memote_total": round(self.memote_score, 3) if self.memote_score else "",
            "memote_consistency": round(self.memote_consistency, 3) if self.memote_consistency else "",
            "memote_annotation": round(self.memote_annotation, 3) if self.memote_annotation else "",
            "growth_accuracy": round(self.growth_accuracy, 3) if self.growth_accuracy else "",
            "reproducible_mode": self.reproducible_mode,
            "model_checksum": self.model_checksum or "",
        }

        # Add metrics if available
        if self.metrics:
            row.update({
                "num_reactions": self.metrics.num_reactions,
                "num_metabolites": self.metrics.num_metabolites,
                "num_genes": self.metrics.num_genes,
                "num_reactions_with_gpr": self.metrics.num_reactions_with_gpr,
                "gpr_coverage": round(self.metrics.gpr_coverage, 4),
                "num_exchange_reactions": self.metrics.num_exchange_reactions,
                "fba_objective": round(self.metrics.fba_objective, 4) if self.metrics.fba_objective else "",
                "fba_status": self.metrics.fba_status or "",
            })
        else:
            row.update({
                "num_reactions": "",
                "num_metabolites": "",
                "num_genes": "",
                "num_reactions_with_gpr": "",
                "gpr_coverage": "",
                "num_exchange_reactions": "",
                "fba_objective": "",
                "fba_status": "",
            })

        return row


@dataclass
class BenchmarkResult:
    """Complete benchmark run results."""

    dataset_name: str
    pipeline: str
    started_at: str
    completed_at: str | None = None

    # Aggregate metrics
    total_organisms: int = 0
    successful_builds: int = 0
    failed_builds: int = 0

    # Per-organism results
    organism_results: list[OrganismResult] = field(default_factory=list)

    # Summary statistics
    mean_build_time: float = 0.0
    mean_memote_score: float | None = None
    mean_gpr_coverage: float | None = None
    mean_growth_accuracy: float | None = None

    # Environment info for reproducibility
    tool_versions: dict[str, str] = field(default_factory=dict)
    media_preset: str = "M9"
    reproducible_mode: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization (paper-grade JSON)."""
        return {
            "benchmark_metadata": {
                "dataset_name": self.dataset_name,
                "pipeline": self.pipeline,
                "started_at": self.started_at,
                "completed_at": self.completed_at,
                "media_preset": self.media_preset,
                "reproducible_mode": self.reproducible_mode,
            },
            "environment": {
                "tool_versions": self.tool_versions,
            },
            "summary": {
                "total_organisms": self.total_organisms,
                "successful_builds": self.successful_builds,
                "failed_builds": self.failed_builds,
                "success_rate": self.successful_builds / self.total_organisms if self.total_organisms > 0 else 0,
                "mean_build_time_sec": round(self.mean_build_time, 2),
                "mean_memote_score": round(self.mean_memote_score, 3) if self.mean_memote_score else None,
                "mean_gpr_coverage": round(self.mean_gpr_coverage, 4) if self.mean_gpr_coverage else None,
                "mean_growth_accuracy": round(self.mean_growth_accuracy, 3) if self.mean_growth_accuracy else None,
            },
            "organisms": [
                {
                    "name": r.organism_name,
                    "success": r.success,
                    "error": r.error,
                    "build_time_sec": round(r.build_time_seconds, 2),
                    "peak_memory_mb": round(r.peak_memory_mb, 1) if r.peak_memory_mb else None,
                    "memote_total": round(r.memote_score, 3) if r.memote_score else None,
                    "memote_consistency": round(r.memote_consistency, 3) if r.memote_consistency else None,
                    "memote_annotation": round(r.memote_annotation, 3) if r.memote_annotation else None,
                    "metrics": r.metrics.model_dump() if r.metrics else None,
                    "growth_accuracy": round(r.growth_accuracy, 3) if r.growth_accuracy else None,
                    "model_checksum": r.model_checksum,
                }
                for r in self.organism_results
            ],
        }

    def save(self, path: Path) -> None:
        """Save results to JSON."""
        path.write_text(json.dumps(self.to_dict(), indent=2))

    def save_csv(self, path: Path) -> None:
        """Save results to CSV (flat table for easy analysis)."""
        if not self.organism_results:
            return

        # Get all field names from first result
        rows = [r.to_csv_row() for r in self.organism_results]

        # Add benchmark-level metadata to each row
        for row in rows:
            row["dataset"] = self.dataset_name
            row["media_preset"] = self.media_preset

        fieldnames = list(rows[0].keys())

        with open(path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)

    @classmethod
    def load(cls, path: Path) -> BenchmarkResult:
        """Load results from JSON."""
        data = json.loads(path.read_text())

        # Handle both old and new format
        if "benchmark_metadata" in data:
            meta = data["benchmark_metadata"]
            result = cls(
                dataset_name=meta["dataset_name"],
                pipeline=meta["pipeline"],
                started_at=meta["started_at"],
                completed_at=meta.get("completed_at"),
                media_preset=meta.get("media_preset", "M9"),
                reproducible_mode=meta.get("reproducible_mode", False),
                tool_versions=data.get("environment", {}).get("tool_versions", {}),
            )
        else:
            # Old format
            result = cls(
                dataset_name=data["dataset_name"],
                pipeline=data["pipeline"],
                started_at=data["started_at"],
                completed_at=data.get("completed_at"),
            )

        summary = data["summary"]
        result.total_organisms = summary["total_organisms"]
        result.successful_builds = summary["successful_builds"]
        result.failed_builds = summary["failed_builds"]
        result.mean_build_time = summary.get("mean_build_time_sec", summary.get("mean_build_time", 0))
        result.mean_memote_score = summary.get("mean_memote_score")
        result.mean_gpr_coverage = summary.get("mean_gpr_coverage")
        result.mean_growth_accuracy = summary.get("mean_growth_accuracy")

        return result


class BenchmarkRunner:
    """Run benchmarks on a dataset."""

    def __init__(
        self,
        output_dir: Path,
        pipelines: list[str] | None = None,
        threads: int = 4,
        skip_qc: bool = False,
        media: str = "M9",
        reproducible: bool = False,
    ):
        """Initialize benchmark runner.

        Args:
            output_dir: Directory for benchmark outputs
            pipelines: Pipelines to benchmark (default: ["carveme"])
            threads: Number of threads per build
            skip_qc: Skip MEMOTE QC (faster but less informative)
            media: Media preset for gap-filling
            reproducible: Use reproducible mode (single-thread, slower)
        """
        self.output_dir = output_dir
        self.pipelines = pipelines or ["carveme"]
        self.threads = threads
        self.skip_qc = skip_qc
        self.media = media
        self.reproducible = reproducible

        self.output_dir.mkdir(parents=True, exist_ok=True)

    def run(self, dataset: BenchmarkDataset) -> dict[str, BenchmarkResult]:
        """Run benchmark on all organisms in dataset.

        Args:
            dataset: Benchmark dataset to evaluate

        Returns:
            Dictionary mapping pipeline names to results
        """
        results: dict[str, BenchmarkResult] = {}

        for pipeline in self.pipelines:
            result = self._run_pipeline(dataset, pipeline)
            results[pipeline] = result

            # Save results in multiple formats
            result_path = self.output_dir / f"results_{pipeline}.json"
            result.save(result_path)

            csv_path = self.output_dir / f"results_{pipeline}.csv"
            result.save_csv(csv_path)

        # Generate comparison report
        self._generate_report(results)

        return results

    def _get_tool_versions(self) -> dict[str, str]:
        """Capture tool versions for reproducibility."""
        import sys

        from localgem import __version__

        versions = {
            "localgem": __version__,
            "python": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        }

        try:
            import cobra
            versions["cobrapy"] = cobra.__version__
        except ImportError:
            pass

        try:
            import memote
            versions["memote"] = memote.__version__
        except ImportError:
            pass

        # Get CarveMe version
        carveme = CarveMe()
        if carveme.is_available():
            versions["carveme"] = carveme.get_version()

        # Get gapseq version
        gapseq = Gapseq()
        if gapseq.is_available():
            versions["gapseq"] = gapseq.get_version()

        return versions

    def _run_pipeline(
        self,
        dataset: BenchmarkDataset,
        pipeline_name: str,
    ) -> BenchmarkResult:
        """Run a single pipeline on all organisms."""
        result = BenchmarkResult(
            dataset_name=dataset.name,
            pipeline=pipeline_name,
            started_at=datetime.now(timezone.utc).isoformat(),
            total_organisms=len(dataset.organisms),
            tool_versions=self._get_tool_versions(),
            media_preset=self.media,
            reproducible_mode=self.reproducible,
        )

        # Get pipeline adapter
        if pipeline_name == "carveme":
            adapter = CarveMe()
        elif pipeline_name == "gapseq":
            adapter = Gapseq()
        else:
            raise ValueError(f"Unknown pipeline: {pipeline_name}")

        build_times = []
        memote_scores = []
        gpr_coverages = []

        for organism in dataset.organisms:
            org_result = self._run_organism(organism, adapter, pipeline_name)
            result.organism_results.append(org_result)

            if org_result.success:
                result.successful_builds += 1
                build_times.append(org_result.build_time_seconds)

                if org_result.memote_score is not None:
                    memote_scores.append(org_result.memote_score)

                if org_result.metrics and org_result.metrics.gpr_coverage:
                    gpr_coverages.append(org_result.metrics.gpr_coverage)
            else:
                result.failed_builds += 1

        # Calculate summary statistics
        result.completed_at = datetime.now(timezone.utc).isoformat()

        if build_times:
            result.mean_build_time = sum(build_times) / len(build_times)
        if memote_scores:
            result.mean_memote_score = sum(memote_scores) / len(memote_scores)
        if gpr_coverages:
            result.mean_gpr_coverage = sum(gpr_coverages) / len(gpr_coverages)

        return result

    def _run_organism(
        self,
        organism: BenchmarkOrganism,
        adapter: CarveMe | Gapseq,
        pipeline_name: str,
    ) -> OrganismResult:
        """Run benchmark on a single organism."""
        org_dir = self.output_dir / pipeline_name / organism.name.replace(" ", "_")
        org_dir.mkdir(parents=True, exist_ok=True)

        result = OrganismResult(
            organism_name=organism.name,
            pipeline=pipeline_name,
            success=False,
        )

        try:
            # Run build
            start_time = time.time()

            pipeline_result = adapter.run(
                fasta=organism.protein_fasta,
                output_dir=org_dir,
                media=self.media,
                threads=self.threads,
                gram=organism.gram,
                reproducible=self.reproducible,
            )

            result.build_time_seconds = time.time() - start_time

            if not pipeline_result.success:
                result.error = pipeline_result.error
                return result

            result.model_path = pipeline_result.model_path
            result.success = True

            # Calculate metrics
            if pipeline_result.model_path:
                import cobra

                model = cobra.io.read_sbml_model(str(pipeline_result.model_path))

                reactions_with_gpr = sum(
                    1 for r in model.reactions
                    if r.gene_reaction_rule and r.gene_reaction_rule.strip()
                )
                total_rxns = len(model.reactions)

                result.metrics = ModelMetrics(
                    num_reactions=total_rxns,
                    num_metabolites=len(model.metabolites),
                    num_genes=len(model.genes),
                    num_reactions_with_gpr=reactions_with_gpr,
                    gpr_coverage=reactions_with_gpr / total_rxns if total_rxns > 0 else 0.0,
                    num_exchange_reactions=len([r for r in model.reactions if r.id.startswith("EX_")]),
                )

                # Run FBA
                try:
                    solution = model.optimize()
                    if solution is not None and solution.status == "optimal":
                        result.metrics.fba_objective = solution.objective_value
                        result.metrics.fba_status = solution.status
                    else:
                        result.metrics.fba_status = getattr(solution, "status", "failed")
                        result.metrics.fba_objective = 0.0
                except Exception:
                    result.metrics.fba_status = "error"
                    result.metrics.fba_objective = 0.0

                # Validate growth predictions if available
                if organism.growth_conditions:
                    result.growth_predictions = self._validate_growth(
                        model, organism.growth_conditions
                    )
                    correct = sum(
                        1 for condition, expected in organism.growth_conditions.items()
                        if result.growth_predictions.get(condition) == expected
                    )
                    result.growth_accuracy = correct / len(organism.growth_conditions)

            # Run MEMOTE if not skipped
            if not self.skip_qc and result.model_path:
                qc_start = time.time()
                try:
                    from localgem.qc.memote import MemoteRunner

                    qc_dir = org_dir / "qc"
                    qc_dir.mkdir(exist_ok=True)

                    runner = MemoteRunner()
                    memote_result = runner.run(result.model_path, qc_dir)

                    if memote_result.success:
                        result.memote_score = memote_result.total_score
                        result.memote_path = memote_result.html_path
                except Exception:
                    pass  # MEMOTE failure is non-fatal

                result.qc_time_seconds = time.time() - qc_start

        except Exception as e:
            result.error = str(e)

        return result

    def _validate_growth(
        self,
        model: Any,  # cobra.Model
        conditions: dict[str, bool],
    ) -> dict[str, bool]:
        """Validate growth predictions against expected phenotypes."""
        from localgem.core.constants import FBA
        from localgem.pipelines.normalize import MEDIA_COMPOSITIONS
        from localgem.compare.biological_impact import find_exchange_for_metabolite

        predictions: dict[str, bool] = {}

        # Cache exchange mappings to avoid repeated searches
        # Map common keys (glc__D_e, o2_e, etc.) to model-specific IDs
        exchange_map = {}
        
        # Robust mapping of BiGG patterns to common names for name-based lookup
        # This matches the logic in AuditRunner to ensure consistency
        bigg_to_name = {
            "glc__D_e": "glucose",
            "fru_e": "fructose",
            "sucr_e": "sucrose",
            "ac_e": "acetate",
            "lac__D_e": "lactate",
            "lac__L_e": "lactate",
            "pyr_e": "pyruvate",
            "glyc_e": "glycerol",
            "xyl__D_e": "xylose",
            "arab__L_e": "arabinose",
            "man_e": "mannose",
            "gal_e": "galactose",
            "malt_e": "maltose",
            "tre_e": "trehalose",
            "rib__D_e": "ribose",
            "succ_e": "succinate",
            "fum_e": "fumarate",
            "mal__L_e": "malate",
            "cit_e": "citrate",
            "etoh_e": "ethanol",
            "for_e": "formate",
            "o2_e": "oxygen",
            "nh4_e": "ammonium",
            "pi_e": "phosphate",
            "so4_e": "sulfate",
            "h2o_e": "water",
        }
        
        for key, name in bigg_to_name.items():
            found = find_exchange_for_metabolite(model, key, name)
            if found:
                exchange_map[key] = found
                exchange_map[f"EX_{key}"] = found # Handle EX_ prefix too

        for condition_name, _expected in conditions.items():
            try:
                # Parse condition name
                parts = condition_name.split("_")
                base_medium = parts[0].upper() if parts else "M9"

                # Get base medium composition (as dictionary of abstract IDs)
                if base_medium in MEDIA_COMPOSITIONS:
                    raw_medium = MEDIA_COMPOSITIONS[base_medium].copy()
                else:
                    raw_medium = MEDIA_COMPOSITIONS["M9"].copy()

                # Map raw medium to model-specific IDs
                medium_comp = {}
                for abstract_id, val in raw_medium.items():
                    # Strip EX_ prefix for lookup
                    clean_id = abstract_id.replace("EX_", "")
                    if clean_id in exchange_map:
                        medium_comp[exchange_map[clean_id]] = val
                    elif abstract_id in exchange_map:
                         medium_comp[exchange_map[abstract_id]] = val

                # Apply modifications
                if "no_carbon" in condition_name.lower():
                    # Block all carbon sources
                    carbon_keys = ["glc__D_e", "fru_e", "ac_e", "lac__D_e", "lac__L_e", "pyr_e"]
                    for key in carbon_keys:
                        if key in exchange_map:
                            medium_comp[exchange_map[key]] = 0.0

                if "anaerobic" in condition_name.lower():
                    if "o2_e" in exchange_map:
                        medium_comp[exchange_map["o2_e"]] = 0.0

                # Generic carbon source application based on name matching
                # This works for "glucose", "xylose", "arabinose", etc.
                applied_specific = False
                
                # Split condition into tokens for exact matching (avoids substring issues)
                # e.g., "M9_isomaltose" -> ["m9", "isomaltose"]. "maltose" will NOT match.
                condition_tokens = set(condition_name.lower().split("_"))
                
                for key, name in bigg_to_name.items():
                    # Skip common components like oxygen/water in this check
                    if key in ["o2_e", "h2o_e", "nh4_e", "pi_e", "so4_e"]:
                        continue
                        
                    # Improved token matching: Check if any token matches the name
                    # handle cases like "D-Glucose" matching "glucose"
                    target_name = name.lower()
                    match_found = False
                    for token in condition_tokens:
                        if target_name in token or token in target_name:
                            # Avoid false positives like "maltose" in "isomaltose"
                            # by requiring the token to be reasonably specific
                            if len(token) >= len(target_name) - 2:
                                match_found = True
                                break
                    
                    if match_found and "no" not in condition_tokens:
                        if key in exchange_map:
                            medium_comp[exchange_map[key]] = -10.0
                            applied_specific = True

                # If no specific carbon source was applied and it's not "no_carbon",
                # default M9 contains glucose, so we ensure it's open if available
                # UNLESS the condition implies a specific source that we missed
                if not applied_specific and "no" not in condition_tokens:
                    if "glc__D_e" in exchange_map:
                         medium_comp[exchange_map["glc__D_e"]] = -10.0

                # Apply constraints to a copy
                test_model = copy.deepcopy(model)

                # Reset all exchanges to 0 first (minimal medium assumption)
                for rxn in test_model.exchanges:
                    rxn.lower_bound = 0.0
                
                # Apply computed medium
                for rxn_id, lb in medium_comp.items():
                    try:
                        test_model.reactions.get_by_id(rxn_id).lower_bound = lb
                    except KeyError:
                        pass

                # Run FBA
                solution = test_model.optimize()

                # Check if growth is above threshold
                if solution.status == "optimal":
                    predictions[condition_name] = solution.objective_value > FBA.MIN_GROWTH
                else:
                    predictions[condition_name] = False

            except Exception:
                # If anything fails, predict no growth
                predictions[condition_name] = False

        return predictions

    def _generate_report(self, results: dict[str, BenchmarkResult]) -> None:
        """Generate markdown comparison report."""
        report_path = self.output_dir / "benchmark_report.md"

        lines = [
            "# LocalGEM Benchmark Report",
            "",
            f"Generated: {datetime.now(timezone.utc).isoformat()}",
            "",
            "## Summary",
            "",
            "| Pipeline | Success Rate | Mean Build Time | Mean MEMOTE | Mean GPR Coverage |",
            "|----------|-------------|-----------------|-------------|-------------------|",
        ]

        for pipeline, result in results.items():
            success_rate = (
                f"{result.successful_builds}/{result.total_organisms} "
                f"({100 * result.successful_builds / result.total_organisms:.1f}%)"
            )
            build_time = f"{result.mean_build_time:.1f}s" if result.mean_build_time else "N/A"
            memote = f"{result.mean_memote_score:.2f}" if result.mean_memote_score else "N/A"
            gpr = f"{100 * result.mean_gpr_coverage:.1f}%" if result.mean_gpr_coverage else "N/A"

            lines.append(f"| {pipeline} | {success_rate} | {build_time} | {memote} | {gpr} |")

        lines.extend([
            "",
            "## Per-Organism Results",
            "",
        ])

        for pipeline, result in results.items():
            lines.extend([
                f"### {pipeline.upper()}",
                "",
                "| Organism | Status | Build Time | Reactions | Genes | GPR Coverage | MEMOTE |",
                "|----------|--------|------------|-----------|-------|--------------|--------|",
            ])

            for org in result.organism_results:
                status = "✓" if org.success else f"✗ {org.error or ''}"[:20]
                build_time = f"{org.build_time_seconds:.1f}s"
                rxns = str(org.metrics.num_reactions) if org.metrics else "N/A"
                genes = str(org.metrics.num_genes) if org.metrics else "N/A"
                gpr = f"{100 * org.metrics.gpr_coverage:.1f}%" if org.metrics else "N/A"
                memote = f"{org.memote_score:.2f}" if org.memote_score else "N/A"

                lines.append(
                    f"| {org.organism_name[:30]} | {status} | {build_time} | "
                    f"{rxns} | {genes} | {gpr} | {memote} |"
                )

            lines.append("")

        report_path.write_text("\n".join(lines))


# =============================================================================
# Baseline vs Agent Experiment Runner
# =============================================================================


@dataclass
class ExperimentResult:
    """Result of a baseline vs agent experiment.

    This captures all data needed for publication figures:
    - Pre/post metrics for quantifying agent contribution
    - Checksums for reproducibility
    - Evaluation records for detailed analysis
    """

    # Identification
    experiment_id: str
    organism_name: str
    pipeline: str
    medium: str
    created_at: str

    # Baseline metrics (no patches)
    baseline_fba_objective: float | None = None
    baseline_fba_status: str | None = None
    baseline_memote_total: float | None = None
    baseline_memote_consistency: float | None = None
    baseline_memote_annotation: float | None = None
    baseline_gpr_coverage: float | None = None
    baseline_formula_coverage: float | None = None
    baseline_charge_coverage: float | None = None
    baseline_model_checksum: str | None = None

    # Agent metrics (after patches)
    agent_fba_objective: float | None = None
    agent_fba_status: str | None = None
    agent_memote_total: float | None = None
    agent_memote_consistency: float | None = None
    agent_memote_annotation: float | None = None
    agent_gpr_coverage: float | None = None
    agent_formula_coverage: float | None = None
    agent_charge_coverage: float | None = None
    agent_model_checksum: str | None = None

    # Patch summary
    families_applied: list[str] = field(default_factory=list)
    total_operations: int = 0
    operations_by_family: dict[str, int] = field(default_factory=dict)
    accepted_families: list[str] = field(default_factory=list)
    rejected_families: list[str] = field(default_factory=list)

    # Evaluation records (paths)
    evaluation_record_paths: list[str] = field(default_factory=list)

    # Runtime
    build_time_seconds: float = 0.0
    baseline_qc_time_seconds: float = 0.0
    agent_time_seconds: float = 0.0
    agent_qc_time_seconds: float = 0.0
    total_runtime_seconds: float = 0.0

    # Error tracking
    success: bool = True
    error: str | None = None

    def compute_deltas(self) -> dict[str, float | None]:
        """Compute all deltas between baseline and agent."""
        return {
            "delta_fba_objective": (
                self.agent_fba_objective - self.baseline_fba_objective
                if self.agent_fba_objective is not None and self.baseline_fba_objective is not None
                else None
            ),
            "delta_memote_total": (
                self.agent_memote_total - self.baseline_memote_total
                if self.agent_memote_total is not None and self.baseline_memote_total is not None
                else None
            ),
            "delta_memote_consistency": (
                self.agent_memote_consistency - self.baseline_memote_consistency
                if self.agent_memote_consistency is not None and self.baseline_memote_consistency is not None
                else None
            ),
            "delta_gpr_coverage": (
                self.agent_gpr_coverage - self.baseline_gpr_coverage
                if self.agent_gpr_coverage is not None and self.baseline_gpr_coverage is not None
                else None
            ),
            "delta_formula_coverage": (
                self.agent_formula_coverage - self.baseline_formula_coverage
                if self.agent_formula_coverage is not None and self.baseline_formula_coverage is not None
                else None
            ),
            "growth_restored": (
                self.baseline_fba_objective is not None
                and self.agent_fba_objective is not None
                and self.baseline_fba_objective < 1e-6
                and self.agent_fba_objective > 1e-6
            ),
        }

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        deltas = self.compute_deltas()
        return {
            "experiment_id": self.experiment_id,
            "organism_name": self.organism_name,
            "pipeline": self.pipeline,
            "medium": self.medium,
            "created_at": self.created_at,
            "baseline": {
                "fba_objective": self.baseline_fba_objective,
                "fba_status": self.baseline_fba_status,
                "memote_total": self.baseline_memote_total,
                "memote_consistency": self.baseline_memote_consistency,
                "memote_annotation": self.baseline_memote_annotation,
                "gpr_coverage": self.baseline_gpr_coverage,
                "formula_coverage": self.baseline_formula_coverage,
                "charge_coverage": self.baseline_charge_coverage,
                "model_checksum": self.baseline_model_checksum,
            },
            "agent": {
                "fba_objective": self.agent_fba_objective,
                "fba_status": self.agent_fba_status,
                "memote_total": self.agent_memote_total,
                "memote_consistency": self.agent_memote_consistency,
                "memote_annotation": self.agent_memote_annotation,
                "gpr_coverage": self.agent_gpr_coverage,
                "formula_coverage": self.agent_formula_coverage,
                "charge_coverage": self.agent_charge_coverage,
                "model_checksum": self.agent_model_checksum,
            },
            "deltas": deltas,
            "patches": {
                "families_applied": self.families_applied,
                "total_operations": self.total_operations,
                "operations_by_family": self.operations_by_family,
                "accepted_families": self.accepted_families,
                "rejected_families": self.rejected_families,
            },
            "evaluation_records": self.evaluation_record_paths,
            "runtime": {
                "build_seconds": self.build_time_seconds,
                "baseline_qc_seconds": self.baseline_qc_time_seconds,
                "agent_seconds": self.agent_time_seconds,
                "agent_qc_seconds": self.agent_qc_time_seconds,
                "total_seconds": self.total_runtime_seconds,
            },
            "success": self.success,
            "error": self.error,
        }

    def to_csv_row(self) -> dict[str, Any]:
        """Convert to flat dictionary for CSV export."""
        deltas = self.compute_deltas()
        return {
            "experiment_id": self.experiment_id,
            "organism": self.organism_name,
            "pipeline": self.pipeline,
            "medium": self.medium,
            # Baseline
            "baseline_fba": self.baseline_fba_objective,
            "baseline_memote": self.baseline_memote_total,
            "baseline_gpr_cov": self.baseline_gpr_coverage,
            "baseline_formula_cov": self.baseline_formula_coverage,
            # Agent
            "agent_fba": self.agent_fba_objective,
            "agent_memote": self.agent_memote_total,
            "agent_gpr_cov": self.agent_gpr_coverage,
            "agent_formula_cov": self.agent_formula_coverage,
            # Deltas
            "delta_fba": deltas["delta_fba_objective"],
            "delta_memote": deltas["delta_memote_total"],
            "delta_gpr_cov": deltas["delta_gpr_coverage"],
            "delta_formula_cov": deltas["delta_formula_coverage"],
            "growth_restored": deltas["growth_restored"],
            # Patches
            "total_operations": self.total_operations,
            "accepted_families": ",".join(self.accepted_families),
            "rejected_families": ",".join(self.rejected_families),
            # Runtime
            "total_runtime_sec": self.total_runtime_seconds,
            "success": self.success,
            "error": self.error or "",
        }

    def save(self, path: Path) -> None:
        """Save experiment result to JSON."""
        path.write_text(json.dumps(self.to_dict(), indent=2))

    @classmethod
    def load(cls, path: Path) -> ExperimentResult:
        """Load experiment result from JSON."""
        data = json.loads(path.read_text())

        result = cls(
            experiment_id=data["experiment_id"],
            organism_name=data["organism_name"],
            pipeline=data["pipeline"],
            medium=data["medium"],
            created_at=data["created_at"],
        )

        # Baseline
        baseline = data.get("baseline", {})
        result.baseline_fba_objective = baseline.get("fba_objective")
        result.baseline_fba_status = baseline.get("fba_status")
        result.baseline_memote_total = baseline.get("memote_total")
        result.baseline_memote_consistency = baseline.get("memote_consistency")
        result.baseline_memote_annotation = baseline.get("memote_annotation")
        result.baseline_gpr_coverage = baseline.get("gpr_coverage")
        result.baseline_formula_coverage = baseline.get("formula_coverage")
        result.baseline_charge_coverage = baseline.get("charge_coverage")
        result.baseline_model_checksum = baseline.get("model_checksum")

        # Agent
        agent = data.get("agent", {})
        result.agent_fba_objective = agent.get("fba_objective")
        result.agent_fba_status = agent.get("fba_status")
        result.agent_memote_total = agent.get("memote_total")
        result.agent_memote_consistency = agent.get("memote_consistency")
        result.agent_memote_annotation = agent.get("memote_annotation")
        result.agent_gpr_coverage = agent.get("gpr_coverage")
        result.agent_formula_coverage = agent.get("formula_coverage")
        result.agent_charge_coverage = agent.get("charge_coverage")
        result.agent_model_checksum = agent.get("model_checksum")

        # Patches
        patches = data.get("patches", {})
        result.families_applied = patches.get("families_applied", [])
        result.total_operations = patches.get("total_operations", 0)
        result.operations_by_family = patches.get("operations_by_family", {})
        result.accepted_families = patches.get("accepted_families", [])
        result.rejected_families = patches.get("rejected_families", [])

        result.evaluation_record_paths = data.get("evaluation_records", [])

        # Runtime
        runtime = data.get("runtime", {})
        result.build_time_seconds = runtime.get("build_seconds", 0)
        result.baseline_qc_time_seconds = runtime.get("baseline_qc_seconds", 0)
        result.agent_time_seconds = runtime.get("agent_seconds", 0)
        result.agent_qc_time_seconds = runtime.get("agent_qc_seconds", 0)
        result.total_runtime_seconds = runtime.get("total_seconds", 0)

        result.success = data.get("success", True)
        result.error = data.get("error")

        return result


def run_baseline_vs_agent(
    proteome_path: Path,
    output_dir: Path,
    pipeline: Literal["carveme", "gapseq"] = "carveme",
    medium: str = "M9",
    organism_name: str | None = None,
    families: list[str] | None = None,
    run_memote: bool = True,
    threads: int = 4,
    gram: Literal["positive", "negative", "unknown"] = "unknown",
) -> ExperimentResult:
    """Run baseline vs agent experiment for publication.

    This function:
    1. Builds a model using the specified pipeline (baseline)
    2. Runs QC on the baseline model
    3. Applies agent patches (from specified families)
    4. Runs QC on the patched model
    5. Returns comprehensive ExperimentResult with all metrics

    Args:
        proteome_path: Path to input proteome FASTA
        output_dir: Directory for all outputs
        pipeline: Pipeline to use (carveme or gapseq)
        medium: Growth medium for gap-filling
        organism_name: Name of organism (defaults to filename)
        families: Agent families to apply (defaults to exchange_bounds, formula_charge)
        run_memote: Whether to run MEMOTE QC
        threads: Number of threads for model building
        gram: Gram staining status

    Returns:
        ExperimentResult with all baseline vs agent metrics
    """
    import cobra

    from localgem.agent.patch_families import PatchFamily
    from localgem.agent.proposer import ConstrainedProposer

    start_time = time.time()

    # Setup
    if organism_name is None:
        organism_name = proteome_path.stem

    if families is None:
        families = ["exchange_bounds", "formula_charge"]

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    experiment_id = f"{organism_name}_{pipeline}_{timestamp}"

    output_dir.mkdir(parents=True, exist_ok=True)
    baseline_dir = output_dir / "baseline"
    agent_dir = output_dir / "agent"
    records_dir = output_dir / "evaluation_records"
    baseline_dir.mkdir(exist_ok=True)
    agent_dir.mkdir(exist_ok=True)
    records_dir.mkdir(exist_ok=True)

    result = ExperimentResult(
        experiment_id=experiment_id,
        organism_name=organism_name,
        pipeline=pipeline,
        medium=medium,
        created_at=datetime.now(timezone.utc).isoformat(),
        families_applied=families,
    )

    try:
        # =====================================================================
        # Step 1: Build baseline model
        # =====================================================================
        build_start = time.time()

        if pipeline == "carveme":
            adapter = CarveMe()
        else:
            adapter = Gapseq()

        if not adapter.is_available():
            raise RuntimeError(f"Pipeline {pipeline} is not available")

        pipeline_result = adapter.run(
            fasta=proteome_path,
            output_dir=baseline_dir,
            media=medium,
            threads=threads,
            gram=gram,
        )

        result.build_time_seconds = time.time() - build_start

        if not pipeline_result.success or not pipeline_result.model_path:
            result.success = False
            result.error = f"Model build failed: {pipeline_result.error}"
            return result

        baseline_model_path = pipeline_result.model_path
        result.baseline_model_checksum = compute_sha256(baseline_model_path)

        # =====================================================================
        # Step 2: Compute baseline metrics
        # =====================================================================
        model = cobra.io.read_sbml_model(str(baseline_model_path))

        # FBA
        try:
            solution = model.optimize()
            result.baseline_fba_objective = solution.objective_value
            result.baseline_fba_status = solution.status
        except Exception:
            result.baseline_fba_status = "error"

        # Coverage metrics
        total_rxns = len(model.reactions)
        total_mets = len(model.metabolites)
        rxns_with_gpr = sum(1 for r in model.reactions if r.gene_reaction_rule and r.gene_reaction_rule.strip())
        mets_with_formula = sum(1 for m in model.metabolites if m.formula)
        mets_with_charge = sum(1 for m in model.metabolites if m.charge is not None)

        result.baseline_gpr_coverage = rxns_with_gpr / total_rxns if total_rxns > 0 else 0.0
        result.baseline_formula_coverage = mets_with_formula / total_mets if total_mets > 0 else 0.0
        result.baseline_charge_coverage = mets_with_charge / total_mets if total_mets > 0 else 0.0

        # MEMOTE (baseline)
        if run_memote:
            qc_start = time.time()
            try:
                from localgem.qc.memote import MemoteRunner

                runner = MemoteRunner()
                memote_result = runner.run(baseline_model_path, baseline_dir)

                if memote_result.success:
                    result.baseline_memote_total = memote_result.total_score
                    # Parse subscores if available
                    if memote_result.json_path:
                        try:
                            memote_data = json.loads(memote_result.json_path.read_text())
                            scores = memote_data.get("scored", {}).get("total_score", {})
                            result.baseline_memote_consistency = scores.get("consistency", {}).get("score")
                            result.baseline_memote_annotation = scores.get("annotation", {}).get("score")
                        except Exception:
                            pass
            except Exception:
                pass
            result.baseline_qc_time_seconds = time.time() - qc_start

        # =====================================================================
        # Step 3: Apply agent patches
        # =====================================================================
        agent_start = time.time()

        # Copy baseline model for patching
        agent_model_path = agent_dir / f"{organism_name}_patched.xml"

        proposer = ConstrainedProposer(run_memote=False)

        # Generate and save evaluation records
        for family_name in families:
            try:
                family_enum = PatchFamily(family_name)
                record = proposer.propose_with_record(
                    baseline_model_path,
                    family_enum,
                    medium=medium,
                )

                # Save evaluation record
                record_path = records_dir / f"{family_name}_record.json"
                record.save_json(record_path)
                result.evaluation_record_paths.append(str(record_path))

                # Track results
                if record.accepted:
                    result.accepted_families.append(family_name)
                    result.operations_by_family[family_name] = record.operation_count
                    result.total_operations += record.operation_count
                else:
                    result.rejected_families.append(family_name)

            except Exception as e:
                result.rejected_families.append(f"{family_name}:error:{str(e)[:50]}")

        result.agent_time_seconds = time.time() - agent_start

        # Apply accepted patches to create final model
        if result.total_operations > 0:
            # Reload model and apply patches
            patched_model = cobra.io.read_sbml_model(str(baseline_model_path))

            for family_name in result.accepted_families:
                try:
                    family_enum = PatchFamily(family_name)
                    proposal_result = proposer.propose(
                        baseline_model_path,
                        family_enum,
                        medium=medium,
                    )

                    if proposal_result.accepted and proposal_result.patch.changes:
                        for change in proposal_result.patch.changes:
                            from localgem.patch.applier import _apply_change
                            _apply_change(patched_model, change)

                except Exception:
                    pass

            # Save patched model
            cobra.io.write_sbml_model(patched_model, str(agent_model_path))
        else:
            # No patches - copy baseline
            import shutil
            shutil.copy2(baseline_model_path, agent_model_path)

        result.agent_model_checksum = compute_sha256(agent_model_path)

        # =====================================================================
        # Step 4: Compute agent metrics
        # =====================================================================
        agent_model = cobra.io.read_sbml_model(str(agent_model_path))

        # FBA
        try:
            solution = agent_model.optimize()
            result.agent_fba_objective = solution.objective_value
            result.agent_fba_status = solution.status
        except Exception:
            result.agent_fba_status = "error"

        # Coverage metrics
        total_rxns = len(agent_model.reactions)
        total_mets = len(agent_model.metabolites)
        rxns_with_gpr = sum(1 for r in agent_model.reactions if r.gene_reaction_rule and r.gene_reaction_rule.strip())
        mets_with_formula = sum(1 for m in agent_model.metabolites if m.formula)
        mets_with_charge = sum(1 for m in agent_model.metabolites if m.charge is not None)

        result.agent_gpr_coverage = rxns_with_gpr / total_rxns if total_rxns > 0 else 0.0
        result.agent_formula_coverage = mets_with_formula / total_mets if total_mets > 0 else 0.0
        result.agent_charge_coverage = mets_with_charge / total_mets if total_mets > 0 else 0.0

        # MEMOTE (agent)
        if run_memote:
            qc_start = time.time()
            try:
                from localgem.qc.memote import MemoteRunner

                runner = MemoteRunner()
                memote_result = runner.run(agent_model_path, agent_dir)

                if memote_result.success:
                    result.agent_memote_total = memote_result.total_score
                    if memote_result.json_path:
                        try:
                            memote_data = json.loads(memote_result.json_path.read_text())
                            scores = memote_data.get("scored", {}).get("total_score", {})
                            result.agent_memote_consistency = scores.get("consistency", {}).get("score")
                            result.agent_memote_annotation = scores.get("annotation", {}).get("score")
                        except Exception:
                            pass
            except Exception:
                pass
            result.agent_qc_time_seconds = time.time() - qc_start

    except Exception as e:
        result.success = False
        result.error = str(e)

    result.total_runtime_seconds = time.time() - start_time

    # Save result
    result.save(output_dir / "experiment_result.json")

    return result
