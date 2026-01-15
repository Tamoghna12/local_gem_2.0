"""Model comparison CLI command."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from localgem.compare.diff import ModelDiff, compare_models
from localgem.core.config import get_config
from localgem.core.manifest import Manifest, find_manifest

console = Console()


def app(
    run: Annotated[
        str | None,
        typer.Option(
            "--run",
            "-r",
            help="Run ID to compare models from",
        ),
    ] = None,
    a: Annotated[
        str | None,
        typer.Option(
            "--a",
            help="First model (pipeline name or file path)",
        ),
    ] = None,
    b: Annotated[
        str | None,
        typer.Option(
            "--b",
            help="Second model (pipeline name or file path)",
        ),
    ] = None,
    model_a: Annotated[
        Path | None,
        typer.Option(
            "--model-a",
            help="Direct path to first model",
            exists=True,
        ),
    ] = None,
    model_b: Annotated[
        Path | None,
        typer.Option(
            "--model-b",
            help="Direct path to second model",
            exists=True,
        ),
    ] = None,
    output_format: Annotated[
        str,
        typer.Option(
            "--format",
            "-f",
            help="Output format (md, json, table)",
        ),
    ] = "table",
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="Output file for diff results",
        ),
    ] = None,
    show_details: Annotated[
        bool,
        typer.Option(
            "--details",
            "-d",
            help="Show detailed differences (reaction IDs, etc.)",
        ),
    ] = False,
    biological_impact: Annotated[
        bool,
        typer.Option(
            "--biological-impact",
            "-B",
            help="Analyze biological impact of differing reactions",
        ),
    ] = False,
    impact_output: Annotated[
        Path | None,
        typer.Option(
            "--impact-output",
            help="Output file for biological impact analysis",
        ),
    ] = None,
) -> None:
    """Compare two metabolic models.

    Compare models from the same run (different pipelines) or from different files.

    [bold]Examples:[/bold]

        # Compare CarveMe and gapseq from a run
        localgem compare --run <run_id> --a carveme --b gapseq

        # Compare two model files directly
        localgem compare --model-a model1.xml --model-b model2.xml

        # Export comparison as JSON
        localgem compare --run <run_id> --format json --output diff.json
    """
    config = get_config()

    # Resolve model paths
    path_a: Path | None = None
    path_b: Path | None = None

    if model_a and model_b:
        path_a = model_a
        path_b = model_b
    elif run and a and b:
        run_dir = config.effective_runs_dir / run
        if not run_dir.exists():
            console.print(f"[red]✗[/red] Run not found: {run}")
            raise typer.Exit(1)

        manifest_path = find_manifest(run_dir)
        if not manifest_path:
            console.print("[red]✗[/red] No manifest found in run directory")
            raise typer.Exit(1)

        manifest = Manifest.load(manifest_path)

        # Find model paths for pipelines
        for out in manifest.outputs:
            if out.pipeline == a and out.model_sbml:
                path_a = Path(out.model_sbml)
                if not path_a.is_absolute():
                    path_a = run_dir / path_a
            if out.pipeline == b and out.model_sbml:
                path_b = Path(out.model_sbml)
                if not path_b.is_absolute():
                    path_b = run_dir / path_b

        if not path_a:
            console.print(f"[red]✗[/red] Model not found for pipeline: {a}")
            raise typer.Exit(1)
        if not path_b:
            console.print(f"[red]✗[/red] Model not found for pipeline: {b}")
            raise typer.Exit(1)
    else:
        console.print("[red]✗[/red] Must specify either --run with --a/--b or --model-a/--model-b")
        raise typer.Exit(1)

    # Verify paths exist
    if not path_a.exists():
        console.print(f"[red]✗[/red] Model file not found: {path_a}")
        raise typer.Exit(1)
    if not path_b.exists():
        console.print(f"[red]✗[/red] Model file not found: {path_b}")
        raise typer.Exit(1)

    # Run comparison
    console.print("[bold]Comparing models:[/bold]")
    console.print(f"  A: {path_a.name}")
    console.print(f"  B: {path_b.name}")
    console.print()

    diff = compare_models(path_a, path_b)

    # Output results
    if output_format == "json":
        result = diff.to_dict()
        if output:
            output.write_text(json.dumps(result, indent=2))
            console.print(f"[green]\u2713[/green] Diff saved to {output}")
        else:
            console.print_json(data=result)
    elif output_format == "md":
        md_output = _format_markdown(diff, path_a.name, path_b.name, show_details)
        if output:
            output.write_text(md_output)
            console.print(f"[green]\u2713[/green] Diff saved to {output}")
        else:
            console.print(md_output)
    else:
        _display_table(diff, path_a.name, path_b.name, show_details)

    # Biological impact analysis
    if biological_impact:
        _run_biological_impact_analysis(
            path_a, path_b, diff, impact_output, console
        )


def _display_table(
    diff: ModelDiff,
    name_a: str,
    name_b: str,
    show_details: bool = False,
) -> None:
    """Display diff as Rich tables."""
    # Summary panel
    console.print(Panel(
        f"[bold]Reactions:[/bold] {diff.reactions_a} vs {diff.reactions_b}\n"
        f"[bold]Metabolites:[/bold] {diff.metabolites_a} vs {diff.metabolites_b}\n"
        f"[bold]Genes:[/bold] {diff.genes_a} vs {diff.genes_b}",
        title="Model Summary",
        border_style="blue",
    ))

    # Reactions diff
    table = Table(title="Reaction Differences")
    table.add_column("Metric", style="cyan")
    table.add_column(name_a, justify="right")
    table.add_column(name_b, justify="right")
    table.add_column("Shared", justify="right")

    table.add_row(
        "Total Reactions",
        str(diff.reactions_a),
        str(diff.reactions_b),
        str(len(diff.shared_reactions)),
    )
    table.add_row(
        "Unique Reactions",
        str(len(diff.unique_reactions_a)),
        str(len(diff.unique_reactions_b)),
        "-",
    )

    console.print(table)

    # Metabolites diff
    table = Table(title="Metabolite Differences")
    table.add_column("Metric", style="cyan")
    table.add_column(name_a, justify="right")
    table.add_column(name_b, justify="right")
    table.add_column("Shared", justify="right")

    table.add_row(
        "Total Metabolites",
        str(diff.metabolites_a),
        str(diff.metabolites_b),
        str(len(diff.shared_metabolites)),
    )
    table.add_row(
        "Unique Metabolites",
        str(len(diff.unique_metabolites_a)),
        str(len(diff.unique_metabolites_b)),
        "-",
    )

    console.print(table)

    # Genes diff
    table = Table(title="Gene Differences")
    table.add_column("Metric", style="cyan")
    table.add_column(name_a, justify="right")
    table.add_column(name_b, justify="right")
    table.add_column("Shared", justify="right")

    table.add_row(
        "Total Genes",
        str(diff.genes_a),
        str(diff.genes_b),
        str(len(diff.shared_genes)),
    )
    table.add_row(
        "Unique Genes",
        str(len(diff.unique_genes_a)),
        str(len(diff.unique_genes_b)),
        "-",
    )

    console.print(table)

    # Show details if requested
    if show_details:
        if diff.unique_reactions_a:
            console.print(f"\n[bold]Reactions unique to {name_a}:[/bold]")
            for rxn in sorted(diff.unique_reactions_a)[:20]:
                console.print(f"  • {rxn}")
            if len(diff.unique_reactions_a) > 20:
                console.print(f"  [dim]... and {len(diff.unique_reactions_a) - 20} more[/dim]")

        if diff.unique_reactions_b:
            console.print(f"\n[bold]Reactions unique to {name_b}:[/bold]")
            for rxn in sorted(diff.unique_reactions_b)[:20]:
                console.print(f"  • {rxn}")
            if len(diff.unique_reactions_b) > 20:
                console.print(f"  [dim]... and {len(diff.unique_reactions_b) - 20} more[/dim]")


def _run_biological_impact_analysis(
    path_a: Path,
    path_b: Path,
    diff: ModelDiff,
    impact_output: Path | None,
    console: Console,
) -> None:
    """Run biological impact analysis on differing reactions."""
    from localgem.compare.biological_impact import (
        analyze_biological_impact,
        save_impact_report,
    )

    console.print()
    console.print(Panel.fit(
        "[bold]Biological Impact Analysis[/bold]",
        border_style="green",
    ))

    # Get all unique reactions
    all_unique = diff.unique_reactions_a | diff.unique_reactions_b
    if not all_unique:
        console.print("[dim]No unique reactions to analyze.[/dim]")
        return

    console.print(f"Analyzing {len(all_unique)} unique reactions...")

    # Load model A for analysis (could also do B, they have different contexts)
    try:
        import cobra
        model = cobra.io.read_sbml_model(str(path_a))
    except Exception as e:
        console.print(f"[red]\u2717[/red] Failed to load model: {e}")
        return

    # Run analysis with progress
    with console.status("[bold green]Analyzing biological impact..."):
        report = analyze_biological_impact(
            model,
            all_unique,
            test_carbon_sources=True,
        )

    # Display summary
    console.print()
    console.print("[bold]Results:[/bold]")
    console.print(f"  Critical impacts:    [red]{len(report.critical_impacts)}[/red]")
    console.print(f"  Significant impacts: [magenta]{len(report.significant_impacts)}[/magenta]")
    console.print(f"  Moderate impacts:    [yellow]{len(report.moderate_impacts)}[/yellow]")
    console.print(f"  Minimal impacts:     [green]{len(report.minimal_impacts)}[/green]")

    # Show critical impacts
    if report.critical_impacts:
        console.print()
        console.print("[bold red]Critical Impacts (affects growth):[/bold red]")
        for impact in report.critical_impacts[:5]:
            console.print(f"  \u2022 {impact.reaction_id}: {impact.impact_summary}")
        if len(report.critical_impacts) > 5:
            console.print(f"  [dim]... and {len(report.critical_impacts) - 5} more[/dim]")

    # Show significant impacts
    if report.significant_impacts:
        console.print()
        console.print("[bold magenta]Significant Impacts (growth rate reduced > 1%):[/bold magenta]")
        for impact in report.significant_impacts[:5]:
            console.print(f"  \u2022 {impact.reaction_id}: {impact.impact_summary}")
        if len(report.significant_impacts) > 5:
            console.print(f"  [dim]... and {len(report.significant_impacts) - 5} more[/dim]")

    # Show moderate impacts
    if report.moderate_impacts:
        console.print()
        console.print("[bold yellow]Moderate Impacts (carbon utilization):[/bold yellow]")
        for impact in report.moderate_impacts[:5]:
            console.print(f"  \u2022 {impact.reaction_id}: {impact.impact_summary}")
        if len(report.moderate_impacts) > 5:
            console.print(f"  [dim]... and {len(report.moderate_impacts) - 5} more[/dim]")

    # Save report if output specified
    if impact_output:
        save_impact_report(report, impact_output)
        console.print()
        console.print(f"[green]\u2713[/green] Impact report saved to {impact_output}")


def _format_markdown(
    diff: ModelDiff,
    name_a: str,
    name_b: str,
    show_details: bool = False,
) -> str:
    """Format diff as Markdown."""
    lines = [
        f"# Model Comparison: {name_a} vs {name_b}",
        "",
        "## Summary",
        "",
        "| Metric | {name_a} | {name_b} | Shared |",
        "|--------|---------|---------|--------|",
        f"| Reactions | {diff.reactions_a} | {diff.reactions_b} | {len(diff.shared_reactions)} |",
        f"| Metabolites | {diff.metabolites_a} | {diff.metabolites_b} | {len(diff.shared_metabolites)} |",
        f"| Genes | {diff.genes_a} | {diff.genes_b} | {len(diff.shared_genes)} |",
        "",
    ]

    if show_details:
        if diff.unique_reactions_a:
            lines.append(f"## Reactions unique to {name_a}")
            lines.append("")
            for rxn in sorted(diff.unique_reactions_a):
                lines.append(f"- {rxn}")
            lines.append("")

        if diff.unique_reactions_b:
            lines.append(f"## Reactions unique to {name_b}")
            lines.append("")
            for rxn in sorted(diff.unique_reactions_b):
                lines.append(f"- {rxn}")
            lines.append("")

    return "\n".join(lines)
