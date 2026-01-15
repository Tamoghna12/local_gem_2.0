"""Core audit runner for stochasticity testing.

This module provides the AuditRunner class which executes reconstruction
pipelines multiple times and measures reproducibility.

Example:
    >>> from localgem.audit import AuditRunner
    >>> runner = AuditRunner(pipeline="carveme", num_runs=5)
    >>> result = runner.run(input_file="genome.faa", output_dir="results/")
    >>> print(f"Unique models: {result.unique_hashes}")
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

import cobra

from localgem.audit.analysis import analyze_results
from localgem.audit.results import AuditResult, RunResult
from localgem.core.checksums import compute_model_content_hash
from localgem.core.logging import get_logger
from localgem.pipelines import CarveMe, Gapseq

if TYPE_CHECKING:
    from localgem.pipelines.base import PipelineAdapter

logger = get_logger(__name__)


# Standard media panel for phenotype auditing
DEFAULT_MEDIA_PANEL: dict[str, dict[str, float]] = {
    "Glucose": {"EX_glc__D_e": -10.0},
    "Acetate": {"EX_ac_e": -10.0, "EX_glc__D_e": 0.0},
    "Succinate": {"EX_succ_e": -10.0, "EX_glc__D_e": 0.0},
    "Glycerol": {"EX_glyc_e": -10.0, "EX_glc__D_e": 0.0},
    "Lactate": {"EX_lac__D_e": -10.0, "EX_glc__D_e": 0.0},
}


def check_phenotypes(
    model: cobra.Model,
    media_panel: dict[str, dict[str, float]] | None = None,
) -> dict[str, bool]:
    """Run FBA on a media panel to check growth phenotypes.

    Args:
        model: COBRApy model to test
        media_panel: Mapping of media name to exchange bounds.
            Defaults to DEFAULT_MEDIA_PANEL.

    Returns:
        Dictionary mapping media name to growth boolean (True/False).
    """
    from localgem.compare.biological_impact import find_exchange_for_metabolite

    if media_panel is None:
        media_panel = DEFAULT_MEDIA_PANEL

    results = {}

    # Store original bounds
    original_bounds = {}
    for ex in model.exchanges:
        original_bounds[ex.id] = (ex.lower_bound, ex.upper_bound)

    # Pre-calculate essential exchanges (O2, H2O, NH4, Pi, SO4)
    # This ensures base medium is correct regardless of namespace
    essentials = {
        "o2_e": "oxygen",
        "h2o_e": "water",
        "nh4_e": "ammonium",
        "pi_e": "phosphate",
        "so4_e": "sulfate"
    }
    essential_ids = {}
    for meta_id, name in essentials.items():
        found = find_exchange_for_metabolite(model, meta_id, name)
        if found:
            essential_ids[meta_id] = found

    try:
        for media_name, exchange_updates in media_panel.items():
            # Reset all exchanges to original state
            for ex_id, (lb, ub) in original_bounds.items():
                if ex_id in model.reactions:
                    model.reactions.get_by_id(ex_id).bounds = (lb, ub)

            # Apply specific carbon source changes using robust lookup
            # The media_panel keys are assumed to be BiGG IDs (e.g. 'EX_glc__D_e')
            
            # Robust mapping of BiGG patterns to common names for name-based lookup
            # This is critical because "glc" does not match "Glucose" in string searches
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
            }

            for req_rxn_id, lb in exchange_updates.items():
                # Extract metabolite ID pattern from requested exchange
                if req_rxn_id.startswith("EX_"):
                    met_pattern = req_rxn_id[3:]
                    
                    # Use explicit mapping if available, otherwise fall back to pattern
                    common_name = bigg_to_name.get(met_pattern, met_pattern.split("_")[0])
                    
                    target_id = find_exchange_for_metabolite(model, met_pattern, common_name)
                    if target_id:
                        model.reactions.get_by_id(target_id).lower_bound = lb
                elif req_rxn_id in model.reactions:
                    # Direct ID match fallback
                    model.reactions.get_by_id(req_rxn_id).lower_bound = lb

            # Solve
            sol = model.optimize()
            growth = sol.status == "optimal" and sol.objective_value > 1e-6
            results[media_name] = growth

    finally:
        # Always restore original model state
        for ex_id, (lb, ub) in original_bounds.items():
            if ex_id in model.reactions:
                model.reactions.get_by_id(ex_id).bounds = (lb, ub)

    return results


class AuditRunner:
    """Runner for stochasticity audit experiments.

    This class orchestrates running a reconstruction pipeline multiple
    times and collecting reproducibility statistics.

    Attributes:
        pipeline_name: Name of pipeline ("carveme" or "gapseq")
        num_runs: Number of pipeline executions
        threads: Threads per run
        media: Growth medium for gap-filling
        reproducible: If True, force single-threaded mode
        media_panel: Custom media panel for phenotype testing
    """

    SUPPORTED_PIPELINES = {"carveme", "gapseq"}

    def __init__(
        self,
        pipeline: str = "gapseq",
        num_runs: int = 10,
        threads: int = 4,
        media: str = "M9",
        reproducible: bool = False,
        media_panel: dict[str, dict[str, float]] | None = None,
    ):
        """Initialize the audit runner.

        Args:
            pipeline: Pipeline name ("carveme" or "gapseq")
            num_runs: Number of runs to perform
            threads: Threads per run (ignored if reproducible=True)
            media: Growth medium for gap-filling
            reproducible: Force single-threaded reproducible mode
            media_panel: Custom media panel for phenotype testing
        """
        if pipeline.lower() not in self.SUPPORTED_PIPELINES:
            raise ValueError(
                f"Unsupported pipeline: {pipeline}. "
                f"Supported: {self.SUPPORTED_PIPELINES}"
            )

        self.pipeline_name = pipeline.lower()
        self.num_runs = num_runs
        self.threads = threads
        self.media = media
        self.reproducible = reproducible
        self.media_panel = media_panel or DEFAULT_MEDIA_PANEL

    def _get_pipeline(self) -> PipelineAdapter:
        """Get the pipeline adapter instance."""
        if self.pipeline_name == "carveme":
            return CarveMe()
        elif self.pipeline_name == "gapseq":
            return Gapseq()
        else:
            raise ValueError(f"Unknown pipeline: {self.pipeline_name}")

    async def run_async(
        self,
        input_file: Path | str,
        output_dir: Path | str,
        skip_phenotypes: bool = False,
        max_concurrent: int = 2,
    ) -> AuditResult:
        """Run the stochasticity audit experiment concurrently.

        Args:
            input_file: Path to input FASTA file
            output_dir: Directory for outputs
            skip_phenotypes: If True, skip phenotype analysis
            max_concurrent: Maximum number of concurrent runs

        Returns:
            AuditResult with complete analysis
        """
        import asyncio
        import concurrent.futures

        input_file = Path(input_file)
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        pipeline = self._get_pipeline()
        result = AuditResult(
            pipeline=self.pipeline_name,
            input_file=str(input_file),
            num_runs=self.num_runs,
            num_successful=0,
            started_at=datetime.now(timezone.utc).isoformat(),
        )

        semaphore = asyncio.Semaphore(max_concurrent)
        loop = asyncio.get_event_loop()

        async def run_single(i: int):
            async with semaphore:
                run_output = output_dir / f"run_{i+1:03d}"
                run_output.mkdir(parents=True, exist_ok=True)
                
                start_time = time.time()
                # Run in executor to avoid blocking event loop
                with concurrent.futures.ThreadPoolExecutor() as pool:
                    pipeline_result = await loop.run_in_executor(
                        pool,
                        lambda: pipeline.run(
                            fasta=input_file,
                            output_dir=run_output,
                            media=self.media,
                            threads=self.threads,
                            reproducible=self.reproducible,
                        )
                    )
                
                runtime = time.time() - start_time
                run_result = RunResult(
                    run_id=i + 1,
                    success=pipeline_result.success,
                    runtime_seconds=runtime,
                    error=pipeline_result.error,
                )

                if pipeline_result.success and pipeline_result.model_path:
                    run_result.model_path = pipeline_result.model_path
                    run_result.content_hash = compute_model_content_hash(pipeline_result.model_path)
                    
                    # Load model
                    model = cobra.io.read_sbml_model(str(pipeline_result.model_path))
                    run_result.reaction_ids = set(r.id for r in model.reactions)
                    run_result.reaction_count = len(model.reactions)
                    
                    if not skip_phenotypes:
                        run_result.phenotypes = check_phenotypes(model, self.media_panel)
                    
                    return run_result
                return run_result

        tasks = [run_single(i) for i in range(self.num_runs)]
        run_results = await asyncio.gather(*tasks)
        
        result.runs = run_results
        result.num_successful = sum(1 for r in run_results if r.success)
        result.completed_at = datetime.now(timezone.utc).isoformat()
        
        analyze_results(result)
        return result

    def run(
        self,
        input_file: Path | str,
        output_dir: Path | str,
        skip_phenotypes: bool = False,
    ) -> AuditResult:
        """Run the stochasticity audit experiment.

        Args:
            input_file: Path to input FASTA file
            output_dir: Directory for outputs
            skip_phenotypes: If True, skip phenotype analysis (faster)

        Returns:
            AuditResult with complete analysis

        Raises:
            RuntimeError: If pipeline is not installed
            FileNotFoundError: If input file does not exist
        """
        input_file = Path(input_file)
        output_dir = Path(output_dir)

        if not input_file.exists():
            raise FileNotFoundError(f"Input file not found: {input_file}")

        output_dir.mkdir(parents=True, exist_ok=True)

        pipeline = self._get_pipeline()
        if not pipeline.is_available():
            raise RuntimeError(f"Pipeline {self.pipeline_name} is not installed")

        result = AuditResult(
            pipeline=self.pipeline_name,
            input_file=str(input_file),
            num_runs=self.num_runs,
            num_successful=0,
            started_at=datetime.now(timezone.utc).isoformat(),
        )

        effective_threads = 1 if self.reproducible else self.threads
        mode = "reproducible (single-threaded)" if self.reproducible else f"fast ({effective_threads} threads)"

        logger.info(f"Starting stochasticity audit: {self.num_runs} runs of {self.pipeline_name}")
        logger.info(f"Input: {input_file}")
        logger.info(f"Mode: {mode}")

        # Run the pipeline multiple times
        for i in range(self.num_runs):
            run_output = output_dir / f"run_{i+1:03d}"
            run_output.mkdir(parents=True, exist_ok=True)

            logger.info(f"Run {i+1}/{self.num_runs}...")
            
            # Check for existing run (Checkpointing)
            existing_model = self._find_model_file(run_output)
            if existing_model:
                try:
                    # Validate existing run
                    model = cobra.io.read_sbml_model(str(existing_model))
                    content_hash = compute_model_content_hash(existing_model)
                    
                    logger.info(f"  Found existing valid run (skipping computation)")
                    
                    run_result = RunResult(
                        run_id=i + 1,
                        success=True,
                        runtime_seconds=0.0,
                        model_path=existing_model,
                        content_hash=content_hash,
                        reaction_ids=set(r.id for r in model.reactions),
                        reaction_count=len(model.reactions),
                        metabolite_count=len(model.metabolites),
                        gene_count=len(model.genes),
                    )
                    
                    if not skip_phenotypes:
                        run_result.phenotypes = check_phenotypes(model, self.media_panel)
                        
                    result.num_successful += 1
                    result.runs.append(run_result)
                    continue
                except Exception as e:
                    logger.warning(f"  Existing run corrupted, re-running: {e}")
            
            start_time = time.time()

            try:
                pipeline_result = pipeline.run(
                    fasta=input_file,
                    output_dir=run_output,
                    media=self.media,
                    threads=effective_threads,
                    reproducible=self.reproducible,
                )

                runtime = time.time() - start_time

                run_result = RunResult(
                    run_id=i + 1,
                    success=pipeline_result.success,
                    runtime_seconds=runtime,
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
                    run_result.reaction_ids = set(r.id for r in model.reactions)
                    run_result.reaction_count = len(model.reactions)
                    run_result.metabolite_count = len(model.metabolites)
                    run_result.gene_count = len(model.genes)

                    # Check phenotypes (Biological Impact)
                    if not skip_phenotypes:
                        logger.debug(f"  Checking phenotypes for Run {i+1}...")
                        run_result.phenotypes = check_phenotypes(model, self.media_panel)

                    result.num_successful += 1
                    logger.info(
                        f"  Run {i+1} complete: {run_result.reaction_count} reactions, "
                        f"hash={run_result.content_hash[:16]}..."
                    )
                else:
                    logger.warning(f"  Run {i+1} failed: {pipeline_result.error}")

                result.runs.append(run_result)

            except Exception as e:
                logger.exception(f"Run {i+1} failed with exception")
                result.runs.append(
                    RunResult(
                        run_id=i + 1,
                        success=False,
                        error=str(e),
                        runtime_seconds=time.time() - start_time,
                    )
                )

        result.completed_at = datetime.now(timezone.utc).isoformat()

        # Analyze results
        analyze_results(result)

        return result

    def analyze_existing(
        self,
        runs_dir: Path | str,
        output_dir: Path | str | None = None,
        skip_phenotypes: bool = False,
    ) -> AuditResult:
        """Analyze existing run directories instead of running pipeline.

        Args:
            runs_dir: Directory containing run_*/ subdirectories
            output_dir: Optional output directory for results
            skip_phenotypes: If True, skip phenotype analysis

        Returns:
            AuditResult with analysis of existing runs

        Raises:
            ValueError: If no run directories found
        """
        runs_dir = Path(runs_dir)

        if output_dir:
            output_dir = Path(output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)

        # Find run directories
        run_dirs = sorted(runs_dir.glob("run_*"))
        if not run_dirs:
            raise ValueError(f"No run directories found in {runs_dir}")

        logger.info(f"Found {len(run_dirs)} existing run directories")

        result = AuditResult(
            pipeline=self.pipeline_name,
            input_file=str(runs_dir),
            num_runs=len(run_dirs),
            num_successful=0,
            started_at=datetime.now(timezone.utc).isoformat(),
        )

        for run_dir in run_dirs:
            run_id = int(run_dir.name.split("_")[-1])

            # Find model file (try different naming patterns)
            model_file = self._find_model_file(run_dir)

            if not model_file:
                logger.warning(f"No model file found in {run_dir}")
                result.runs.append(RunResult(run_id=run_id, success=False, error="No model file"))
                continue

            logger.info(f"Analyzing run {run_id}: {model_file.name}")

            try:
                # Compute content hash
                content_hash = compute_model_content_hash(model_file)

                # Load model for analysis
                model = cobra.io.read_sbml_model(str(model_file))

                run_result = RunResult(
                    run_id=run_id,
                    success=True,
                    content_hash=content_hash,
                    reaction_ids=set(r.id for r in model.reactions),
                    reaction_count=len(model.reactions),
                    metabolite_count=len(model.metabolites),
                    gene_count=len(model.genes),
                    model_path=model_file,
                )

                # Check phenotypes
                if not skip_phenotypes:
                    run_result.phenotypes = check_phenotypes(model, self.media_panel)

                result.runs.append(run_result)
                result.num_successful += 1

                logger.info(
                    f"  {run_result.reaction_count} reactions, "
                    f"hash={content_hash[:16]}..."
                )

            except Exception as e:
                logger.exception(f"Failed to analyze {model_file}")
                result.runs.append(RunResult(run_id=run_id, success=False, error=str(e)))

        result.completed_at = datetime.now(timezone.utc).isoformat()

        # Analyze results
        analyze_results(result)

        return result

    @staticmethod
    def _find_model_file(run_dir: Path) -> Path | None:
        """Find the model file in a run directory.

        Prefers non-draft models over draft models.
        """
        model_patterns = ["*.xml", "*-draft.xml"]

        for pattern in model_patterns:
            matches = list(run_dir.glob(pattern))
            # Prefer non-draft models
            non_draft = [m for m in matches if "-draft" not in m.name]
            if non_draft:
                return non_draft[0]
            elif matches:
                return matches[0]

        return None
