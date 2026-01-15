"""CLI command for report generation."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from localgem.core.manifest import Manifest, find_manifest

console = Console()


def report_cmd(
    model: Annotated[
        Path,
        typer.Option(
            "--model",
            "-m",
            help="Path to the model SBML file",
            exists=True,
        ),
    ],
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="Output path (default: model_report.pdf or .txt)",
        ),
    ] = None,
    manifest_file: Annotated[
        Path | None,
        typer.Option(
            "--manifest",
            help="Path to manifest.yml from the build",
            exists=True,
        ),
    ] = None,
    text_only: Annotated[
        bool,
        typer.Option(
            "--text",
            "-t",
            help="Generate text report instead of PDF",
        ),
    ] = False,
    skip_stability: Annotated[
        bool,
        typer.Option(
            "--skip-stability",
            help="Skip stability score computation",
        ),
    ] = False,
    stability_runs: Annotated[
        int,
        typer.Option(
            "--stability-runs",
            help="Number of FBA runs for stability score",
        ),
    ] = 5,
) -> None:
    """Generate a journal-ready validation report for a metabolic model.

    The report includes:
    - Model fingerprint (canonical content hash)
    - Model statistics (reactions, metabolites, genes)
    - Stability score (FBA solver consistency)
    - GPR coverage
    - Growth feasibility check
    - Provenance information

    Example:
        localgem report --model model.xml
        localgem report --model model.xml --output report.pdf
        localgem report --model model.xml --text
    """
    from localgem.report.pdf_generator import (
        extract_report_data,
        generate_report_pdf,
        generate_report_text,
    )
    from localgem.report.stability import compute_stability_score

    # Load manifest if provided or try to find it
    manifest = None
    if manifest_file:
        manifest = Manifest.load(manifest_file)
    else:
        manifest_path = find_manifest(model.parent)
        if manifest_path:
            try:
                manifest = Manifest.load(manifest_path)
                console.print(f"[dim]Found manifest: {manifest_path}[/dim]")
            except Exception:
                pass

    # Determine output path and format
    if output is None:
        if text_only:
            output = model.with_suffix(".report.txt")
        else:
            output = model.with_suffix(".report.pdf")

    console.print()
    console.print(f"[bold blue]Generating report for:[/bold blue] {model.name}")
    console.print()

    try:
        # Extract report data
        with console.status("[bold green]Analyzing model..."):
            data = extract_report_data(
                model_path=model,
                manifest=manifest,
                compute_stability=not skip_stability,
            )

        # Override stability runs if specified
        if not skip_stability and stability_runs != 5:
            with console.status(f"[bold green]Computing stability ({stability_runs} runs)..."):
                import cobra
                m = cobra.io.read_sbml_model(str(model))
                data.stability = compute_stability_score(m, n_runs=stability_runs)

        # Show summary
        console.print("[bold]Model Summary:[/bold]")
        console.print(f"  Reactions:    {data.n_reactions:,}")
        console.print(f"  Metabolites:  {data.n_metabolites:,}")
        console.print(f"  Genes:        {data.n_genes:,}")
        console.print(f"  GPR Coverage: {data.gpr_coverage:.1%}")
        console.print()

        if data.stability:
            status_symbol = "[green]\u2713[/green]" if data.stability.is_stable else "[red]\u2717[/red]"
            console.print(f"[bold]Stability:[/bold] {status_symbol} {data.stability.score:.1f}%")
        else:
            console.print("[bold]Stability:[/bold] [dim]skipped[/dim]")

        if data.growth_feasible:
            console.print(f"[bold]Growth:[/bold] [green]\u2713[/green] Feasible (obj: {data.objective_value:.4f})")
        else:
            console.print("[bold]Growth:[/bold] [red]\u2717[/red] Infeasible")
        console.print()

        # Generate report
        if text_only:
            report_text = generate_report_text(data)
            output.write_text(report_text)
            console.print(f"[green]\u2713[/green] Text report saved: [bold]{output}[/bold]")
        else:
            try:
                generate_report_pdf(data, output)
                console.print(f"[green]\u2713[/green] PDF report saved: [bold]{output}[/bold]")
            except ImportError:
                console.print(
                    "[yellow]Warning:[/yellow] reportlab not installed. "
                    "Generating text report instead."
                )
                output = output.with_suffix(".txt")
                report_text = generate_report_text(data)
                output.write_text(report_text)
                console.print(f"[green]\u2713[/green] Text report saved: [bold]{output}[/bold]")
                console.print()
                console.print("[dim]Install reportlab for PDF output: pip install 'localgem[report]'[/dim]")

        console.print()
        console.print(f"[bold]Fingerprint:[/bold] {data.content_hash}")

    except Exception as e:
        console.print(f"[red]\u2717[/red] Failed to generate report: {e}")
        raise typer.Exit(1)


# Create the command as a callable for registration
app = report_cmd
