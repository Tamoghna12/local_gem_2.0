"""Reproducibility experiment runner for paper-ready results.

This module runs the full reproducibility experiment matrix:
- CarveMe fast mode (N=5 runs per genome)
- CarveMe reproducible mode (N=5 runs per genome)
- gapseq (N=3-5 runs per genome)

Outputs a single CSV suitable for publication methods section.

References:
- Machado D, et al. (2018). Fast automated reconstruction. Nucleic Acids Res.
- Zimmermann J, et al. (2021). gapseq. Genome Biol.
"""

from __future__ import annotations

import csv
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from localgem.benchmark.reproducibility import (
    ReproducibilityResult,
    analyze_reproducibility,
    generate_reproducibility_report,
)
from localgem.core.logging import get_logger
from localgem.pipelines.carveme import CarveMe
from localgem.pipelines.gapseq import Gapseq

logger = get_logger(__name__)


@dataclass
class ExperimentConfig:
    """Configuration for a reproducibility experiment."""

    genome_id: str
    fasta_path: Path
    pipeline: str  # "carveme" or "gapseq"
    mode: str  # "fast" or "reproducible"
    num_runs: int = 5
    threads: int = 4
    run_memote: bool = True


def get_pipeline_adapter(name: str):
    """Get pipeline adapter by name."""
    if name == "carveme":
        return CarveMe()
    elif name == "gapseq":
        return Gapseq()
    else:
        raise ValueError(f"Unknown pipeline: {name}")


def run_single_experiment(
    config: ExperimentConfig,
    output_dir: Path,
) -> ReproducibilityResult:
    """Run a single reproducibility experiment.

    Args:
        config: Experiment configuration.
        output_dir: Base directory for outputs.

    Returns:
        ReproducibilityResult with all metrics.
    """
    logger.info(
        f"Running experiment: {config.pipeline}/{config.mode} "
        f"on {config.genome_id} ({config.num_runs} runs)"
    )

    # Create output directory for this experiment
    exp_dir = output_dir / config.genome_id / f"{config.pipeline}_{config.mode}"
    exp_dir.mkdir(parents=True, exist_ok=True)

    # Get pipeline adapter
    pipeline = get_pipeline_adapter(config.pipeline)

    # Run the analysis
    result = analyze_reproducibility(
        pipeline=pipeline,
        fasta_path=config.fasta_path,
        output_base_dir=exp_dir,
        num_runs=config.num_runs,
        mode=config.mode,
        threads=config.threads,
        genome_id=config.genome_id,
        run_memote=config.run_memote,
    )

    # Save individual result
    result.save(exp_dir / "reproducibility.json")

    return result


def run_experiment_matrix(
    genomes: list[tuple[str, Path]],
    output_dir: Path,
    *,
    carveme_runs: int = 5,
    gapseq_runs: int = 3,
    threads: int = 4,
    pipelines: list[str] | None = None,
    modes: list[str] | None = None,
    parallel: bool = False,
    run_memote: bool = True,
) -> list[ReproducibilityResult]:
    """Run the full reproducibility experiment matrix.

    Args:
        genomes: List of (genome_id, fasta_path) tuples.
        output_dir: Base directory for all outputs.
        carveme_runs: Number of runs for CarveMe experiments.
        gapseq_runs: Number of runs for gapseq experiments.
        threads: Number of threads for fast mode.
        pipelines: Which pipelines to run (default: ["carveme", "gapseq"]).
        modes: Which modes to run (default: ["fast", "reproducible"]).
        parallel: Whether to run experiments in parallel.
        run_memote: Whether to run MEMOTE quality scoring (default: True).

    Returns:
        List of all ReproducibilityResult objects.
    """
    if pipelines is None:
        pipelines = ["carveme", "gapseq"]
    if modes is None:
        modes = ["fast", "reproducible"]

    output_dir.mkdir(parents=True, exist_ok=True)

    # Build experiment configurations
    configs = []
    for genome_id, fasta_path in genomes:
        for pipeline in pipelines:
            for mode in modes:
                num_runs = carveme_runs if pipeline == "carveme" else gapseq_runs
                configs.append(
                    ExperimentConfig(
                        genome_id=genome_id,
                        fasta_path=fasta_path,
                        pipeline=pipeline,
                        mode=mode,
                        num_runs=num_runs,
                        threads=threads,
                        run_memote=run_memote,
                    )
                )

    logger.info(f"Running {len(configs)} experiments across {len(genomes)} genomes")

    results = []

    if parallel:
        # Note: parallel execution may cause issues with subprocess-based pipelines
        with ProcessPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(run_single_experiment, config, output_dir)
                for config in configs
            ]
            for future in futures:
                try:
                    results.append(future.result())
                except Exception as e:
                    logger.exception(f"Experiment failed: {e}")
    else:
        for config in configs:
            try:
                result = run_single_experiment(config, output_dir)
                results.append(result)
            except Exception as e:
                logger.exception(f"Experiment failed: {e}")

    return results


def save_results_csv(
    results: list[ReproducibilityResult],
    output_path: Path,
) -> None:
    """Save results to CSV in paper-ready format.

    CSV columns:
    genome_id, pipeline, mode, n_runs, jaccard_mean, jaccard_std, jaccard_min,
    objective_cv, exact_hash_all_equal, growth_agreement_mean, growth_agreement_min,
    exchange_sign_agreement_mean

    Args:
        results: List of ReproducibilityResult objects.
        output_path: Path to save CSV.
    """
    if not results:
        logger.warning("No results to save")
        return

    rows = [r.to_csv_row() for r in results]

    # Get column order
    columns = list(rows[0].keys())

    with open(output_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    logger.info(f"Results CSV saved to {output_path}")


def save_results_json(
    results: list[ReproducibilityResult],
    output_path: Path,
) -> None:
    """Save all results to a single JSON file.

    Args:
        results: List of ReproducibilityResult objects.
        output_path: Path to save JSON.
    """
    data = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "num_experiments": len(results),
        "experiments": [r.to_dict() for r in results],
    }

    output_path.write_text(json.dumps(data, indent=2))
    logger.info(f"Full results JSON saved to {output_path}")


def download_test_proteomes(
    output_dir: Path,
    num_genomes: int = 10,
) -> list[tuple[str, Path]]:
    """Download test proteomes from NCBI/UniProt for experiments.

    This downloads a diverse set of bacterial proteomes commonly used
    in benchmarking studies.

    Args:
        output_dir: Directory to save proteomes.
        num_genomes: Number of genomes to download.

    Returns:
        List of (genome_id, fasta_path) tuples.
    """
    import urllib.request

    output_dir.mkdir(parents=True, exist_ok=True)

    # Well-characterized reference organisms for reproducibility testing
    # Using UniProt proteome IDs
    REFERENCE_PROTEOMES = [
        # Gram-negative
        ("ecoli_k12", "UP000000625"),  # E. coli K-12 MG1655
        ("pseudomonas_aeruginosa", "UP000002438"),  # P. aeruginosa PAO1
        ("salmonella_typhimurium", "UP000001014"),  # S. Typhimurium LT2
        ("klebsiella_pneumoniae", "UP000000265"),  # K. pneumoniae
        ("vibrio_cholerae", "UP000000584"),  # V. cholerae O1
        # Gram-positive
        ("bacillus_subtilis", "UP000001570"),  # B. subtilis 168
        ("staphylococcus_aureus", "UP000008816"),  # S. aureus NCTC 8325
        ("streptococcus_pneumoniae", "UP000000585"),  # S. pneumoniae TIGR4
        ("lactococcus_lactis", "UP000002196"),  # L. lactis IL1403
        ("clostridium_acetobutylicum", "UP000000814"),  # C. acetobutylicum
        # Actinobacteria
        ("mycobacterium_tuberculosis", "UP000001584"),  # M. tuberculosis H37Rv
        ("corynebacterium_glutamicum", "UP000000582"),  # C. glutamicum ATCC 13032
        # Cyanobacteria
        ("synechocystis_pcc6803", "UP000001425"),  # Synechocystis sp. PCC 6803
    ]

    genomes = []

    for i, (name, proteome_id) in enumerate(REFERENCE_PROTEOMES[:num_genomes]):
        fasta_path = output_dir / f"{name}.fasta"

        if fasta_path.exists():
            logger.info(f"Proteome already exists: {name}")
            genomes.append((name, fasta_path))
            continue

        # Download from UniProt
        url = f"https://rest.uniprot.org/uniprotkb/stream?format=fasta&query=proteome:{proteome_id}"

        logger.info(f"Downloading proteome {i+1}/{num_genomes}: {name}")

        try:
            with urllib.request.urlopen(url, timeout=120) as response:
                content = response.read().decode("utf-8")

            if content.startswith(">"):
                fasta_path.write_text(content)
                genomes.append((name, fasta_path))
                logger.info(f"Downloaded: {name} ({len(content)} bytes)")
            else:
                logger.warning(f"Invalid response for {name}")

        except Exception as e:
            logger.exception(f"Failed to download {name}: {e}")

    return genomes


def run_full_reproducibility_study(
    output_dir: Path,
    *,
    num_genomes: int = 10,
    carveme_runs: int = 5,
    gapseq_runs: int = 3,
    threads: int = 4,
    download_proteomes: bool = True,
    pipelines: list[str] | None = None,
    run_memote: bool = True,
) -> Path:
    """Run the complete reproducibility study and generate outputs.

    This is the main entry point for paper-ready reproducibility analysis.

    Args:
        output_dir: Base directory for all outputs.
        num_genomes: Number of test genomes (10-20 recommended).
        carveme_runs: Number of runs per genome for CarveMe.
        gapseq_runs: Number of runs per genome for gapseq.
        threads: Number of threads for fast mode.
        download_proteomes: Whether to download test proteomes.
        pipelines: Which pipelines to run (default: all).
        run_memote: Whether to run MEMOTE quality scoring (default: True).

    Returns:
        Path to the results CSV file.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    study_dir = output_dir / f"reproducibility_study_{timestamp}"
    study_dir.mkdir(parents=True, exist_ok=True)

    logger.info(f"Starting reproducibility study in {study_dir}")

    # Get test genomes
    if download_proteomes:
        proteomes_dir = study_dir / "proteomes"
        genomes = download_test_proteomes(proteomes_dir, num_genomes)
    else:
        # Look for existing FASTAs in the directory
        genomes = [
            (f.stem, f)
            for f in output_dir.glob("*.fasta")
        ]

    if not genomes:
        raise ValueError("No genomes available for testing")

    logger.info(f"Running experiments on {len(genomes)} genomes")

    # Run all experiments
    results = run_experiment_matrix(
        genomes=genomes,
        output_dir=study_dir / "experiments",
        carveme_runs=carveme_runs,
        gapseq_runs=gapseq_runs,
        threads=threads,
        pipelines=pipelines,
        run_memote=run_memote,
    )

    # Save results
    csv_path = study_dir / "reproducibility_results.csv"
    save_results_csv(results, csv_path)

    json_path = study_dir / "reproducibility_results.json"
    save_results_json(results, json_path)

    # Generate report
    report_path = study_dir / "reproducibility_report.md"
    generate_reproducibility_report(results, report_path)

    logger.info(f"Study complete. Results: {csv_path}")

    return csv_path


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Run reproducibility experiments for GEM pipelines"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("./reproducibility_study"),
        help="Output directory for results",
    )
    parser.add_argument(
        "--num-genomes",
        type=int,
        default=5,
        help="Number of genomes to test",
    )
    parser.add_argument(
        "--carveme-runs",
        type=int,
        default=5,
        help="Number of CarveMe runs per genome",
    )
    parser.add_argument(
        "--gapseq-runs",
        type=int,
        default=3,
        help="Number of gapseq runs per genome",
    )
    parser.add_argument(
        "--threads",
        type=int,
        default=4,
        help="Threads for fast mode",
    )
    parser.add_argument(
        "--pipelines",
        nargs="+",
        choices=["carveme", "gapseq"],
        default=None,
        help="Pipelines to run (default: both)",
    )
    parser.add_argument(
        "--no-download",
        action="store_true",
        help="Don't download proteomes, use existing FASTAs",
    )
    parser.add_argument(
        "--no-memote",
        action="store_true",
        help="Skip MEMOTE quality scoring (faster)",
    )

    args = parser.parse_args()

    run_full_reproducibility_study(
        output_dir=args.output_dir,
        num_genomes=args.num_genomes,
        carveme_runs=args.carveme_runs,
        gapseq_runs=args.gapseq_runs,
        threads=args.threads,
        download_proteomes=not args.no_download,
        pipelines=args.pipelines,
        run_memote=not args.no_memote,
    )
