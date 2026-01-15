"""CLI commands for stochasticity audit.

This module provides CLI commands for running and analyzing
reproducibility audits of GEM reconstruction pipelines.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from localgem.core.logging import setup_logging

console = Console()

app = typer.Typer(
    name="audit",
    help="Stochasticity audit for reproducibility testing",
    no_args_is_help=True,
)


@app.command("run")
def run_audit(
    input_file: Annotated[
        Path,
        typer.Option(
            "--input",
            "-i",
            help="Input FASTA file (protein .faa or genome .fna)",
            exists=True,
        ),
    ],
    pipeline: Annotated[
        str,
        typer.Option(
            "--pipeline",
            "-p",
            help="Pipeline to audit: carveme or gapseq",
        ),
    ] = "gapseq",
    runs: Annotated[
        int,
        typer.Option(
            "--runs",
            "-n",
            help="Number of runs to perform",
        ),
    ] = 10,
    output: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Output directory for results",
        ),
    ] = Path("audit_results"),
    threads: Annotated[
        int,
        typer.Option(
            "--threads",
            "-t",
            help="Threads per run",
        ),
    ] = 4,
    media: Annotated[
        str,
        typer.Option(
            "--media",
            "-m",
            help="Growth medium for gap-filling",
        ),
    ] = "M9",
    reproducible: Annotated[
        bool,
        typer.Option(
            "--reproducible",
            help="Use reproducible mode (single-threaded, should be deterministic)",
        ),
    ] = False,
    fast: Annotated[
        bool,
        typer.Option(
            "--fast",
            help="Skip phenotype analysis for faster runs",
        ),
    ] = False,
    media_panel: Annotated[
        Path | None,
        typer.Option(
            "--media-panel",
            help="JSON file with custom media panel for phenotype testing",
        ),
    ] = None,
    verbose: Annotated[
        bool,
        typer.Option(
            "--verbose",
            "-v",
            help="Enable verbose logging",
        ),
    ] = False,
) -> None:
    """Run stochasticity audit on a reconstruction pipeline.

    Executes the pipeline multiple times on the same input and measures
    variation in outputs. This is the core experiment for demonstrating
    hidden non-determinism in GEM reconstruction.

    Example:
        localgem audit run --input genome.faa --pipeline carveme --runs 5
        localgem audit run -i proteome.faa -p gapseq -n 10 --reproducible
        localgem audit run -i genome.faa -p gapseq --media-panel custom_media.json
    """
    # Setup logging
    setup_logging(level="DEBUG" if verbose else "INFO")

    # Import here to avoid slow imports at CLI startup
    import json

    from localgem.audit import AuditRunner, CSVReporter, JSONReporter, MarkdownReporter

    # Load custom media panel if provided
    custom_media = None
    if media_panel:
        if not media_panel.exists():
            console.print(f"[red]Error:[/red] Media panel file not found: {media_panel}")
            raise typer.Exit(1)
        try:
            custom_media = json.loads(media_panel.read_text())
            console.print(f"[dim]Loaded custom media panel with {len(custom_media)} conditions[/dim]")
        except json.JSONDecodeError as e:
            console.print(f"[red]Error:[/red] Invalid JSON in media panel: {e}")
            raise typer.Exit(1)

    # Validate pipeline
    if pipeline.lower() not in {"carveme", "gapseq"}:
        console.print(f"[red]Error:[/red] Unknown pipeline: {pipeline}")
        console.print("Supported pipelines: carveme, gapseq")
        raise typer.Exit(1)

    console.print()
    console.print(Panel.fit(
        "[bold]LocalGEM Stochasticity Audit[/bold]",
        border_style="blue",
    ))
    console.print()
    console.print(f"Pipeline:   [cyan]{pipeline}[/cyan]")
    console.print(f"Input:      [cyan]{input_file}[/cyan]")
    console.print(f"Runs:       [cyan]{runs}[/cyan]")
    console.print(f"Mode:       [cyan]{'reproducible' if reproducible else f'fast ({threads} threads)'}[/cyan]")
    console.print()

    try:
        runner = AuditRunner(
            pipeline=pipeline,
            num_runs=runs,
            threads=threads,
            media=media,
            reproducible=reproducible,
            media_panel=custom_media,
        )

        result = runner.run(
            input_file=input_file,
            output_dir=output,
            skip_phenotypes=fast,
        )

        # Save results
        json_path = output / "audit_results.json"
        JSONReporter.save(result, json_path)

        md_path = output / "audit_report.md"
        MarkdownReporter.save(result, md_path)

        csv_path = output / "audit_summary.csv"
        CSVReporter.save(result, csv_path)

        # Display summary
        _display_summary(result, output)

    except FileNotFoundError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    except RuntimeError as e:
        console.print(f"[red]Error:[/red] {e}")
        console.print("[dim]Ensure the pipeline is installed and available in PATH[/dim]")
        raise typer.Exit(1)
    except Exception as e:
        console.print(f"[red]Error:[/red] Audit failed: {e}")
        raise typer.Exit(1)


@app.command("analyze")
def analyze_existing(
    runs_dir: Annotated[
        Path,
        typer.Option(
            "--runs-dir",
            "-d",
            help="Directory containing existing run_*/ subdirectories",
            exists=True,
        ),
    ],
    pipeline: Annotated[
        str,
        typer.Option(
            "--pipeline",
            "-p",
            help="Pipeline name for metadata",
        ),
    ] = "gapseq",
    output: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Output directory for results",
        ),
    ] = Path("audit_analysis"),
    fast: Annotated[
        bool,
        typer.Option(
            "--fast",
            help="Skip phenotype analysis for faster runs",
        ),
    ] = False,
    media_panel: Annotated[
        Path | None,
        typer.Option(
            "--media-panel",
            help="JSON file with custom media panel for phenotype testing",
        ),
    ] = None,
    verbose: Annotated[
        bool,
        typer.Option(
            "--verbose",
            "-v",
            help="Enable verbose logging",
        ),
    ] = False,
) -> None:
    """Analyze existing run directories for reproducibility.

    Instead of running the pipeline, this command analyzes models
    from existing run directories (run_1/, run_2/, etc.).

    Example:
        localgem audit analyze --runs-dir gapseq_results/ecoli/
        localgem audit analyze -d experiments/run_* -p carveme -o analysis/
        localgem audit analyze -d runs/ --media-panel custom_media.json
    """
    # Setup logging
    setup_logging(level="DEBUG" if verbose else "INFO")

    # Import here to avoid slow imports at CLI startup
    import json

    from localgem.audit import AuditRunner, CSVReporter, JSONReporter, MarkdownReporter

    # Load custom media panel if provided
    custom_media = None
    if media_panel:
        if not media_panel.exists():
            console.print(f"[red]Error:[/red] Media panel file not found: {media_panel}")
            raise typer.Exit(1)
        try:
            custom_media = json.loads(media_panel.read_text())
            console.print(f"[dim]Loaded custom media panel with {len(custom_media)} conditions[/dim]")
        except json.JSONDecodeError as e:
            console.print(f"[red]Error:[/red] Invalid JSON in media panel: {e}")
            raise typer.Exit(1)

    console.print()
    console.print(Panel.fit(
        "[bold]LocalGEM Audit Analysis[/bold]",
        border_style="blue",
    ))
    console.print()
    console.print(f"Runs dir:   [cyan]{runs_dir}[/cyan]")
    console.print(f"Pipeline:   [cyan]{pipeline}[/cyan]")
    console.print()

    try:
        runner = AuditRunner(pipeline=pipeline, media_panel=custom_media)

        result = runner.analyze_existing(
            runs_dir=runs_dir,
            output_dir=output,
            skip_phenotypes=fast,
        )

        # Save results
        output.mkdir(parents=True, exist_ok=True)

        json_path = output / "audit_results.json"
        JSONReporter.save(result, json_path)

        md_path = output / "audit_report.md"
        MarkdownReporter.save(result, md_path)

        csv_path = output / "audit_summary.csv"
        CSVReporter.save(result, csv_path)

        # Display summary
        _display_summary(result, output)

    except ValueError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    except Exception as e:
        console.print(f"[red]Error:[/red] Analysis failed: {e}")
        raise typer.Exit(1)


@app.command("validate")
def validate_audit(
    audit_json: Annotated[
        Path,
        typer.Option(
            "--audit-json",
            "-j",
            help="Path to audit_results.json from a previous run",
            exists=True,
        ),
    ],
    n_replicates: Annotated[
        int,
        typer.Option(
            "--replicates",
            "-n",
            help="Number of random baseline replicates to generate",
        ),
    ] = 100,
) -> None:
    """Validate audit results against a random baseline.

    Determines if the observed variation is 'structured' (e.g. isoenzyme swapping)
    or just random noise (e.g. random reaction dropouts).
    """
    import json
    import cobra
    from localgem.validation.reference import compare_pipeline_to_baseline

    # Load results
    try:
        data = json.loads(audit_json.read_text())
        j_obs = data["jaccard_statistics"]["mean"]
        f_rate = data["reaction_analysis"]["flickering_percentage"] / 100.0
        pipeline = data["metadata"]["pipeline"]
        
        # Load a representative model from the audit (first successful run)
        model_path = None
        for run in data["runs"]:
            if run["success"] and run.get("model_path"):
                model_path = Path(run["model_path"])
                break
        
        if not model_path or not model_path.exists():
            console.print("[red]Error:[/red] Representative model file not found. "
                          "Validation requires the original model files.")
            raise typer.Exit(1)
            
        model = cobra.io.read_sbml_model(str(model_path))
        
        console.print(Panel.fit(
            f"[bold]Methodological Validation: {pipeline}[/bold]",
            border_style="green"
        ))
        
        with console.status("[bold green]Generating random baseline..."):
            interpretation = compare_pipeline_to_baseline(j_obs, f_rate, model)
            
        console.print(f"\n[bold]Interpretation:[/bold]\n{interpretation}")
        
    except Exception as e:
        console.print(f"[red]Error:[/red] Validation failed: {e}")
        raise typer.Exit(1)


@app.command("biology")
def biology_audit(
    audit_json: Annotated[
        Path,
        typer.Option(
            "--audit-json",
            "-j",
            help="Path to audit_results.json from a previous run",
            exists=True,
        ),
    ],
) -> None:
    """Analyze the biological significance of flickering reactions.

    Checks if the reactions that differ between runs are functional
    equivalents (isoenzymes) or distinct metabolic pathways.
    """
    import json
    import cobra
    from localgem.validation.biological import validate_biological_significance

    try:
        data = json.loads(audit_json.read_text())
        flickering = set(data["reaction_analysis"]["flickering_reaction_ids"])
        
        if not flickering:
            console.print("[green]✓[/green] No flickering reactions to analyze.")
            return

        # Load a representative model
        model_path = None
        for run in data["runs"]:
            if run["success"] and run.get("model_path"):
                model_path = Path(run["model_path"])
                break
        
        if not model_path or not model_path.exists():
            console.print("[red]Error:[/red] Representative model file not found.")
            raise typer.Exit(1)
            
        model = cobra.io.read_sbml_model(str(model_path))
        
        console.print(Panel.fit(
            f"[bold]Biological Significance Analysis[/bold]",
            border_style="magenta"
        ))
        
        with console.status("[bold magenta]Analyzing biological properties..."):
            results = validate_biological_significance(model, flickering)
            
        console.print(f"\n[bold]Interpretation:[/bold]\n{results['interpretation']}")
        
        # Display breakdown
        table = Table(title="Reaction Classification")
        table.add_column("Reaction", style="cyan")
        table.add_column("Classification", style="yellow")
        
        for rxn_id, status in results["classification"].items():
            table.add_row(rxn_id, status)
            
        console.print(table)
        
    except Exception as e:
        console.print(f"[red]Error:[/red] Biological analysis failed: {e}")
        raise typer.Exit(1)


def _display_summary(result, output_dir: Path) -> None:
    """Display audit summary in Rich format."""

    console.print()
    console.print("=" * 60)
    console.print("[bold]STOCHASTICITY AUDIT COMPLETE[/bold]")
    console.print("=" * 60)
    console.print()

    # Summary table
    table = Table(title="Results Summary", show_header=True)
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="green")

    table.add_row("Pipeline", result.pipeline)
    table.add_row("Successful runs", f"{result.num_successful}/{result.num_runs}")
    table.add_row("Unique models", str(result.unique_hashes))
    table.add_row("Flickering reactions", str(len(result.flickering_reactions)))

    if result.jaccard_mean is not None:
        table.add_row("Mean Jaccard similarity", f"{result.jaccard_mean:.6f}")

    console.print(table)
    console.print()

    # Determinism verdict
    if result.is_deterministic:
        console.print(Panel.fit(
            "[bold green]DETERMINISTIC[/bold green]\n"
            "All runs produced identical models.",
            border_style="green",
        ))
    else:
        console.print(Panel.fit(
            f"[bold red]NON-DETERMINISM DETECTED[/bold red]\n"
            f"{result.unique_hashes} unique models from {result.num_successful} runs.\n"
            f"{len(result.flickering_reactions)} reactions flicker across runs.",
            border_style="red",
        ))

        # Biological impact
        if result.phenotype_impact:
            console.print()
            console.print(Panel.fit(
                "[bold yellow]BIOLOGICAL IMPACT[/bold yellow]\n"
                f"Growth predictions differ on: {', '.join(sorted(result.flickering_phenotypes))}",
                border_style="yellow",
            ))

    console.print()
    console.print(f"Results saved to: [bold]{output_dir}/[/bold]")
    console.print("  - audit_results.json")
    console.print("  - audit_report.md")
    console.print("  - audit_summary.csv")
