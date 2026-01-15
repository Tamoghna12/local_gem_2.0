"""Benchmark command for systematic evaluation."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()

app = typer.Typer(help="Benchmarking commands")


@app.command()
def run(
    dataset: Annotated[
        Path,
        typer.Argument(
            help="Path to benchmark dataset YAML",
            exists=True,
            readable=True,
        ),
    ],
    output: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Output directory for results",
        ),
    ] = Path("benchmark_results"),
    pipelines: Annotated[
        str,
        typer.Option(
            "--pipelines",
            help="Comma-separated list of pipelines to benchmark",
        ),
    ] = "carveme",
    threads: Annotated[
        int,
        typer.Option(
            "--threads",
            "-t",
            help="Threads per build",
        ),
    ] = 4,
    skip_qc: Annotated[
        bool,
        typer.Option(
            "--skip-qc",
            help="Skip MEMOTE QC (faster)",
        ),
    ] = False,
) -> None:
    """Run benchmark on a dataset.

    [bold]Example dataset YAML:[/bold]

        name: my_benchmark
        description: Test organisms
        organisms:
          - name: E. coli K-12
            taxonomy: Escherichia coli
            protein_fasta: ecoli.faa
            gram: negative
            growth_conditions:
              M9_glucose: true
              M9_no_carbon: false

    [bold]Examples:[/bold]

        localgem benchmark run dataset.yml
        localgem benchmark run dataset.yml --pipelines carveme,gapseq
        localgem benchmark run dataset.yml --skip-qc
    """
    from localgem.benchmark.datasets import BenchmarkDataset
    from localgem.benchmark.runner import BenchmarkRunner

    # Load dataset
    console.print(f"[bold]Loading dataset:[/bold] {dataset}")
    try:
        benchmark_dataset = BenchmarkDataset.from_yaml(dataset)
    except Exception as e:
        console.print(f"[red]✗[/red] Failed to load dataset: {e}")
        raise typer.Exit(1)

    console.print(f"  Name: {benchmark_dataset.name}")
    console.print(f"  Organisms: {len(benchmark_dataset.organisms)}")
    console.print()

    # Parse pipelines
    pipeline_list = [p.strip().lower() for p in pipelines.split(",")]

    # Run benchmark
    runner = BenchmarkRunner(
        output_dir=output,
        pipelines=pipeline_list,
        threads=threads,
        skip_qc=skip_qc,
    )

    console.print(Panel(
        f"[bold]Dataset:[/bold] {benchmark_dataset.name}\n"
        f"[bold]Organisms:[/bold] {len(benchmark_dataset.organisms)}\n"
        f"[bold]Pipelines:[/bold] {', '.join(pipeline_list)}\n"
        f"[bold]Output:[/bold] {output}",
        title="Starting Benchmark",
        border_style="blue",
    ))

    results = runner.run(benchmark_dataset)

    # Display summary
    console.print()
    table = Table(title="Benchmark Results")
    table.add_column("Pipeline", style="cyan")
    table.add_column("Success", justify="right")
    table.add_column("Build Time", justify="right")
    table.add_column("GPR Coverage", justify="right")
    table.add_column("MEMOTE", justify="right")

    for pipeline, result in results.items():
        success = f"{result.successful_builds}/{result.total_organisms}"
        build_time = f"{result.mean_build_time:.1f}s" if result.mean_build_time else "N/A"
        gpr = f"{100 * result.mean_gpr_coverage:.1f}%" if result.mean_gpr_coverage else "N/A"
        memote = f"{result.mean_memote_score:.2f}" if result.mean_memote_score else "N/A"

        table.add_row(pipeline, success, build_time, gpr, memote)

    console.print(table)
    console.print()
    console.print(f"[green]✓[/green] Results saved to: {output}")
    console.print(f"  Report: {output}/benchmark_report.md")


@app.command()
def compare(
    results_a: Annotated[
        Path,
        typer.Argument(
            help="First results JSON",
            exists=True,
        ),
    ],
    results_b: Annotated[
        Path,
        typer.Argument(
            help="Second results JSON",
            exists=True,
        ),
    ],
) -> None:
    """Compare two benchmark results."""
    from localgem.benchmark.runner import BenchmarkResult

    result_a = BenchmarkResult.load(results_a)
    result_b = BenchmarkResult.load(results_b)

    console.print(f"[bold]Comparing:[/bold] {result_a.pipeline} vs {result_b.pipeline}")
    console.print()

    table = Table(title="Comparison")
    table.add_column("Metric")
    table.add_column(result_a.pipeline, justify="right")
    table.add_column(result_b.pipeline, justify="right")
    table.add_column("Δ", justify="right")

    # Success rate
    rate_a = result_a.successful_builds / result_a.total_organisms * 100
    rate_b = result_b.successful_builds / result_b.total_organisms * 100
    table.add_row(
        "Success Rate",
        f"{rate_a:.1f}%",
        f"{rate_b:.1f}%",
        f"{rate_b - rate_a:+.1f}%",
    )

    # Build time
    if result_a.mean_build_time and result_b.mean_build_time:
        table.add_row(
            "Mean Build Time",
            f"{result_a.mean_build_time:.1f}s",
            f"{result_b.mean_build_time:.1f}s",
            f"{result_b.mean_build_time - result_a.mean_build_time:+.1f}s",
        )

    # GPR coverage
    if result_a.mean_gpr_coverage and result_b.mean_gpr_coverage:
        table.add_row(
            "Mean GPR Coverage",
            f"{100 * result_a.mean_gpr_coverage:.1f}%",
            f"{100 * result_b.mean_gpr_coverage:.1f}%",
            f"{100 * (result_b.mean_gpr_coverage - result_a.mean_gpr_coverage):+.1f}%",
        )

    # MEMOTE
    if result_a.mean_memote_score and result_b.mean_memote_score:
        table.add_row(
            "Mean MEMOTE Score",
            f"{result_a.mean_memote_score:.2f}",
            f"{result_b.mean_memote_score:.2f}",
            f"{result_b.mean_memote_score - result_a.mean_memote_score:+.2f}",
        )

    console.print(table)


@app.command()
def create_dataset(
    name: Annotated[
        str,
        typer.Argument(help="Dataset name"),
    ],
    output: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Output YAML path",
        ),
    ] = Path("benchmark_dataset.yml"),
) -> None:
    """Create a template benchmark dataset YAML."""
    template = f"""# Benchmark Dataset: {name}
name: {name}
description: Custom benchmark dataset
version: "1.0"

organisms:
  - name: Organism 1
    taxonomy: Genus species strain
    protein_fasta: path/to/organism1.faa
    genome_fasta: path/to/organism1.fna  # Optional
    gram: negative  # positive, negative, or unknown
    growth_conditions:
      M9_glucose: true
      M9_no_carbon: false
    # reference_model: path/to/reference.xml  # Optional

  - name: Organism 2
    taxonomy: Genus species strain
    protein_fasta: path/to/organism2.faa
    gram: positive
    growth_conditions:
      LB: true
"""
    output.write_text(template)
    console.print(f"[green]✓[/green] Created template: {output}")
    console.print("[dim]Edit the file to add your organisms and paths.[/dim]")


@app.command()
def repro(
    fasta: Annotated[
        Path | None,
        typer.Argument(
            help="FASTA proteome file (or omit to download test proteomes)",
        ),
    ] = None,
    output: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Output directory for results",
        ),
    ] = Path("reproducibility_results"),
    num_runs: Annotated[
        int,
        typer.Option(
            "--runs",
            "-n",
            help="Number of runs per mode",
        ),
    ] = 5,
    threads: Annotated[
        int,
        typer.Option(
            "--threads",
            "-t",
            help="Threads for fast mode",
        ),
    ] = 4,
    pipelines: Annotated[
        str,
        typer.Option(
            "--pipelines",
            help="Comma-separated list of pipelines",
        ),
    ] = "carveme",
    download: Annotated[
        int,
        typer.Option(
            "--download",
            help="Download N test proteomes (0 to skip)",
        ),
    ] = 0,
) -> None:
    """Run reproducibility experiments.

    Quantifies run-to-run reproducibility of GEM reconstruction pipelines
    by running the same inputs multiple times and computing Jaccard similarity
    distributions, objective value CV, and functional equivalence metrics.

    [bold]Examples:[/bold]

        # Run on a single proteome
        localgem benchmark repro genome.faa --runs 5

        # Download and test on 5 diverse proteomes
        localgem benchmark repro --download 5 --runs 5

        # Quick test with 3 runs
        localgem benchmark repro genome.faa --runs 3

    [bold]Outputs:[/bold]

        reproducibility_results.csv - Paper-ready CSV with all metrics
        reproducibility_report.md - Detailed markdown report
    """
    from localgem.benchmark.experiment_runner import (
        download_test_proteomes,
        run_experiment_matrix,
        save_results_csv,
    )
    from localgem.benchmark.reproducibility import generate_reproducibility_report

    output.mkdir(parents=True, exist_ok=True)

    # Get genomes to test
    genomes = []
    if fasta:
        if not fasta.exists():
            console.print(f"[red]✗[/red] File not found: {fasta}")
            raise typer.Exit(1)
        genomes = [(fasta.stem, fasta)]
    elif download > 0:
        console.print(f"[bold]Downloading {download} test proteomes...[/bold]")
        proteomes_dir = output / "proteomes"
        genomes = download_test_proteomes(proteomes_dir, num_genomes=download)
        if not genomes:
            console.print("[red]✗[/red] Failed to download proteomes")
            raise typer.Exit(1)
    else:
        console.print("[red]✗[/red] Provide --fasta or --download")
        raise typer.Exit(1)

    console.print(f"[bold]Testing {len(genomes)} genomes[/bold]")
    for name, path in genomes:
        console.print(f"  - {name}: {path}")
    console.print()

    # Parse pipelines
    pipeline_list = [p.strip().lower() for p in pipelines.split(",")]

    # Run experiments
    console.print(Panel(
        f"[bold]Genomes:[/bold] {len(genomes)}\n"
        f"[bold]Pipelines:[/bold] {', '.join(pipeline_list)}\n"
        f"[bold]Modes:[/bold] fast, reproducible\n"
        f"[bold]Runs/mode:[/bold] {num_runs}\n"
        f"[bold]Total runs:[/bold] {len(genomes) * len(pipeline_list) * 2 * num_runs}",
        title="Reproducibility Experiment",
        border_style="blue",
    ))

    results = run_experiment_matrix(
        genomes=genomes,
        output_dir=output / "experiments",
        carveme_runs=num_runs,
        gapseq_runs=num_runs,
        threads=threads,
        pipelines=pipeline_list,
        modes=["fast", "reproducible"],
    )

    if not results:
        console.print("[red]✗[/red] No results generated")
        raise typer.Exit(1)

    # Display summary
    console.print()
    table = Table(title="Reproducibility Results")
    table.add_column("Genome", style="cyan")
    table.add_column("Pipeline")
    table.add_column("Mode")
    table.add_column("Jaccard Mean", justify="right")
    table.add_column("Jaccard Min", justify="right")
    table.add_column("Hash=", justify="center")
    table.add_column("Growth Agree", justify="right")

    for r in results:
        j_mean = f"{r.jaccard_mean:.4f}" if r.jaccard_mean else "N/A"
        j_min = f"{r.jaccard_min:.4f}" if r.jaccard_min else "N/A"
        hash_eq = "✓" if r.all_hashes_identical else "✗"
        growth = f"{r.growth_agreement_mean:.2%}" if r.growth_agreement_mean else "N/A"

        table.add_row(
            r.genome_id[:20],
            r.pipeline,
            r.mode,
            j_mean,
            j_min,
            hash_eq,
            growth,
        )

    console.print(table)

    # Save results
    csv_path = output / "reproducibility_results.csv"
    save_results_csv(results, csv_path)

    report_path = output / "reproducibility_report.md"
    generate_reproducibility_report(results, report_path)

    console.print()
    console.print("[green]✓[/green] Results saved:")
    console.print(f"  CSV:    {csv_path}")
    console.print(f"  Report: {report_path}")


@app.command()
def publication(
    output: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Output directory for results",
        ),
    ] = Path("publication_results"),
    num_runs: Annotated[
        int,
        typer.Option(
            "--runs",
            "-n",
            help="Number of runs for reproducibility",
        ),
    ] = 5,
    num_genomes: Annotated[
        int,
        typer.Option(
            "--num-genomes",
            "-g",
            help="Number of genomes to test",
        ),
    ] = 5,
) -> None:
    """Run full publication benchmark suite.

    Generates all data required for the LocalGEM paper, including
    reproducibility distributions and agent impact quantification.
    """
    from localgem.benchmark.experiment_runner import download_test_proteomes
    from localgem.benchmark.paper_generator import run_paper_benchmark

    output.mkdir(parents=True, exist_ok=True)

    # Use a standard set of diverse organisms for the paper
    console.print(f"[bold]Preparing {num_genomes} paper genomes...[/bold]")
    proteomes_dir = output / "proteomes"
    genomes = download_test_proteomes(proteomes_dir, num_genomes=num_genomes)

    if not genomes:
        console.print("[red]✗[/red] Failed to obtain genomes")
        raise typer.Exit(1)

    console.print(Panel(
        f"[bold]Genomes:[/bold] {', '.join(g[0] for g in genomes)}\n"
        f"[bold]Runs/mode:[/bold] {num_runs}\n"
        f"[bold]Output:[/bold] {output}",
        title="Starting Publication Benchmark",
        border_style="green",
    ))

    run_paper_benchmark(output, genomes, num_runs=num_runs)

    console.print()
    console.print(f"[green]✓[/green] Publication data generated in: {output}")
    console.print(f"  Summary: {output}/paper_summary.json")
