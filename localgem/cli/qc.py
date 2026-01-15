"""Quality control CLI command."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from localgem.core.config import get_config
from localgem.core.manifest import Manifest, find_manifest
from localgem.core.security import PathValidationError, validate_path_within_base
from localgem.qc.memote import MemoteResult, MemoteRunner

console = Console()


def app(
    run: Annotated[
        str | None,
        typer.Option(
            "--run",
            "-r",
            help="Run ID to analyze",
        ),
    ] = None,
    model: Annotated[
        Path | None,
        typer.Option(
            "--model",
            "-m",
            help="Direct path to model file (alternative to --run)",
            exists=True,
        ),
    ] = None,
    pipeline: Annotated[
        str | None,
        typer.Option(
            "--pipeline",
            "-p",
            help="Specific pipeline to analyze (carveme or gapseq)",
        ),
    ] = None,
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="Output directory for QC reports",
        ),
    ] = None,
    rerun: Annotated[
        bool,
        typer.Option(
            "--rerun",
            help="Rerun MEMOTE even if results exist",
        ),
    ] = False,
    show_issues: Annotated[
        bool,
        typer.Option(
            "--issues",
            help="Show detailed issue list",
        ),
    ] = False,
) -> None:
    """Run or view quality control (MEMOTE) for models.

    [bold]Examples:[/bold]

        # View QC for a run
        localgem qc --run 2024-01-01T12-00-00_sample

        # Run QC on a specific model file
        localgem qc --model model.xml

        # View QC for specific pipeline
        localgem qc --run <run_id> --pipeline carveme

        # Show detailed issues
        localgem qc --run <run_id> --issues
    """
    if not run and not model:
        console.print("[red]✗[/red] Must specify either --run or --model")
        raise typer.Exit(1)

    config = get_config()
    runner = MemoteRunner()

    if model:
        # Direct model file
        out_dir = output or model.parent / "qc"
        out_dir.mkdir(parents=True, exist_ok=True)

        console.print(f"[bold]Running MEMOTE on:[/bold] {model}")
        result = runner.run(model, out_dir)
        _display_result(result, show_issues)

    else:
        # Run directory
        run_dir = config.effective_runs_dir / run
        if not run_dir.exists():
            console.print(f"[red]✗[/red] Run not found: {run}")
            raise typer.Exit(1)

        manifest_path = find_manifest(run_dir)
        if not manifest_path:
            console.print("[red]✗[/red] No manifest found in run directory")
            raise typer.Exit(1)

        manifest = Manifest.load(manifest_path)

        # Determine which pipelines to show
        if pipeline:
            pipelines_to_show = [pipeline]
        else:
            pipelines_to_show = [out.pipeline for out in manifest.outputs]

        for pipe in pipelines_to_show:
            output_entry = next(
                (o for o in manifest.outputs if o.pipeline == pipe), None
            )

            if not output_entry:
                console.print(f"[yellow]No output found for pipeline: {pipe}[/yellow]")
                continue

            console.print(f"\n[bold cyan]Pipeline: {pipe}[/bold cyan]")

            # Check if MEMOTE results exist
            qc_dir = run_dir / "qc" / pipe
            json_path = qc_dir / "memote.json"

            if json_path.exists() and not rerun:
                result = runner.load_result(json_path)
                _display_result(result, show_issues)
            elif output_entry.model_sbml:
                model_path = Path(output_entry.model_sbml)
                if not model_path.is_absolute():
                    model_path = run_dir / model_path

                # Validate path is within run directory (prevent traversal)
                try:
                    model_path = validate_path_within_base(
                        model_path,
                        run_dir,
                        must_exist=True,
                    )
                except PathValidationError as e:
                    console.print(f"[red]✗[/red] Invalid model path: {e}")
                    continue
                except FileNotFoundError:
                    console.print(f"[red]✗[/red] Model file not found: {model_path}")
                    continue

                qc_dir.mkdir(parents=True, exist_ok=True)
                console.print("Running MEMOTE...")
                result = runner.run(model_path, qc_dir)
                _display_result(result, show_issues)
            else:
                console.print("[yellow]No model available for QC[/yellow]")


def _display_result(result: MemoteResult, show_issues: bool = False) -> None:
    """Display MEMOTE results."""
    if not result.success:
        console.print(f"[red]✗[/red] MEMOTE failed: {result.error}")
        return

    # Summary panel
    score_color = "green" if result.total_score >= 70 else "yellow" if result.total_score >= 50 else "red"
    console.print(Panel(
        f"[bold]Total Score:[/bold] [{score_color}]{result.total_score:.1f}%[/{score_color}]",
        title="MEMOTE Summary",
        border_style="blue",
    ))

    # Scores table
    if result.scores:
        table = Table(title="Category Scores")
        table.add_column("Category", style="cyan")
        table.add_column("Score", justify="right")
        table.add_column("Status")

        for category, score in result.scores.items():
            if score is not None:
                status = "✓" if score >= 70 else "⚠" if score >= 50 else "✗"
                color = "green" if score >= 70 else "yellow" if score >= 50 else "red"
                table.add_row(category, f"{score:.1f}%", f"[{color}]{status}[/{color}]")

        console.print(table)

    # Issues
    if show_issues and result.issues:
        console.print()
        console.print("[bold]Issues:[/bold]")
        for issue in result.issues[:20]:  # Limit to first 20
            severity_color = {
                "error": "red",
                "warning": "yellow",
                "info": "blue",
            }.get(issue.get("severity", "info"), "white")

            console.print(f"  [{severity_color}]•[/{severity_color}] {issue.get('message', 'Unknown issue')}")

        if len(result.issues) > 20:
            console.print(f"  [dim]... and {len(result.issues) - 20} more issues[/dim]")

    # Report locations
    if result.html_path:
        console.print()
        console.print(f"[dim]HTML Report: {result.html_path}[/dim]")
    if result.json_path:
        console.print(f"[dim]JSON Report: {result.json_path}[/dim]")
