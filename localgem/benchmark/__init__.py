"""Benchmarking harness for LocalGEM evaluation.

Provides:
- Reproducibility quantification with Jaccard distributions
- Reproducibility bundles capturing all inputs/outputs/versions
- Standard benchmark runner for pipeline evaluation
- Baseline vs Agent experiment runner for publication
- Integration with EvaluationRecords for agent contribution quantification
- Figure generation from evaluation records

References:
- MEMOTE (Lieven et al., 2020): standardized model quality assessment
- gapseq (Zimmermann et al., 2021): phenotype-based validation approach
"""

from localgem.benchmark.bundle import (
    BenchmarkBundle,
    ExperimentConfig,
    create_bundle,
    load_bundle,
)
from localgem.benchmark.datasets import BenchmarkDataset, download_benchmark_set
from localgem.benchmark.experiment_runner import (
    ExperimentConfig,
    download_test_proteomes,
    run_experiment_matrix,
    run_full_reproducibility_study,
    run_single_experiment,
    save_results_csv,
)
from localgem.benchmark.figures import (
    FigureData,
    PublicationFigures,
    export_for_r,
    generate_figures_from_experiments,
    generate_figures_from_records,
)
from localgem.benchmark.reproducibility import (
    PairwiseComparison,
    ReproducibilityResult,
    RunResult,
    analyze_reproducibility,
    compute_jaccard,
    generate_reproducibility_report,
    quick_reproducibility_check,
)
from localgem.benchmark.runner import (
    BenchmarkResult,
    BenchmarkRunner,
    ExperimentResult,
    run_baseline_vs_agent,
)

__all__ = [
    # Standard benchmark
    "BenchmarkRunner",
    "BenchmarkResult",
    "BenchmarkDataset",
    "download_benchmark_set",
    # Baseline vs Agent experiments
    "ExperimentResult",
    "run_baseline_vs_agent",
    # Reproducibility quantification
    "ReproducibilityResult",
    "RunResult",
    "PairwiseComparison",
    "analyze_reproducibility",
    "generate_reproducibility_report",
    "quick_reproducibility_check",
    "compute_jaccard",
    # Reproducibility bundles
    "BenchmarkBundle",
    "ExperimentConfig",
    "create_bundle",
    "load_bundle",
    # Figure generation
    "PublicationFigures",
    "FigureData",
    "generate_figures_from_experiments",
    "generate_figures_from_records",
    "export_for_r",
    # Experiment runner
    "ExperimentConfig",
    "run_single_experiment",
    "run_experiment_matrix",
    "run_full_reproducibility_study",
    "save_results_csv",
    "download_test_proteomes",
]
