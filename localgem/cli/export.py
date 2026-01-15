"""Export command for model format conversion."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from localgem.core.config import get_config
from localgem.core.manifest import Manifest, find_manifest
from localgem.export.formats import export_model

console = Console()


def app(
    run: Annotated[
        str | None,
        typer.Option(
            "--run",
            "-r",
            help="Run ID to export models from",
        ),
    ] = None,
    model: Annotated[
        Path | None,
        typer.Option(
            "--model",
            "-m",
            help="Direct path to model file",
            exists=True,
        ),
    ] = None,
    pipeline: Annotated[
        str | None,
        typer.Option(
            "--pipeline",
            "-p",
            help="Specific pipeline to export (carveme or gapseq)",
        ),
    ] = None,
    output_format: Annotated[
        str,
        typer.Option(
            "--format",
            "-f",
            help="Output format (sbml, json, both)",
        ),
    ] = "both",
    output: Annotated[
        Path | None,
        typer.Option(
            "--out",
            "-o",
            help="Output directory or file",
        ),
    ] = None,
) -> None:
    """Export models to different formats.

    Converts between SBML3FBC and COBRA JSON formats.

    [bold]Examples:[/bold]

        # Export all models from a run
        localgem export --run <run_id>

        # Export specific pipeline
        localgem export --run <run_id> --pipeline carveme

        # Export a model file directly
        localgem export --model model.xml --format json

        # Export to specific location
        localgem export --model model.xml --out ./exports/
    """
    config = get_config()

    if not run and not model:
        console.print("[red]✗[/red] Must specify either --run or --model")
        raise typer.Exit(1)

    if model:
        # Direct model export
        out_path = output or model.parent
        if out_path.is_dir():
            if output_format == "sbml":
                out_file = out_path / f"{model.stem}.xml"
            elif output_format == "json":
                out_file = out_path / f"{model.stem}.json"
            else:
                # Export both
                _export_both(model, out_path)
                return
        else:
            out_file = out_path

        try:
            export_model(model, out_file, output_format)
            console.print(f"[green]✓[/green] Exported: {out_file}")
        except Exception as e:
            console.print(f"[red]✗[/red] Export failed: {e}")
            raise typer.Exit(1)

    else:
        # Export from run
        run_dir = config.effective_runs_dir / run
        if not run_dir.exists():
            console.print(f"[red]✗[/red] Run not found: {run}")
            raise typer.Exit(1)

        manifest_path = find_manifest(run_dir)
        if not manifest_path:
            console.print("[red]✗[/red] No manifest found in run directory")
            raise typer.Exit(1)

        manifest = Manifest.load(manifest_path)

        # Determine which pipelines to export
        if pipeline:
            pipelines_to_export = [pipeline]
        else:
            pipelines_to_export = [out.pipeline for out in manifest.outputs]

        export_dir = output or (run_dir / "exports")
        export_dir.mkdir(parents=True, exist_ok=True)

        for pipe in pipelines_to_export:
            output_entry = next(
                (o for o in manifest.outputs if o.pipeline == pipe), None
            )

            if not output_entry or not output_entry.model_sbml:
                console.print(f"[yellow]No model found for pipeline: {pipe}[/yellow]")
                continue

            model_path = Path(output_entry.model_sbml)
            if not model_path.is_absolute():
                model_path = run_dir / model_path

            if not model_path.exists():
                console.print(f"[red]✗[/red] Model file not found: {model_path}")
                continue

            pipe_export_dir = export_dir / pipe
            pipe_export_dir.mkdir(parents=True, exist_ok=True)

            console.print(f"[bold]Exporting {pipe}...[/bold]")

            try:
                if output_format == "both":
                    _export_both(model_path, pipe_export_dir)
                else:
                    if output_format == "sbml":
                        out_file = pipe_export_dir / "model.xml"
                    else:
                        out_file = pipe_export_dir / "model.json"
                    export_model(model_path, out_file, output_format)
                    console.print(f"  [green]✓[/green] {out_file}")
            except Exception as e:
                console.print(f"  [red]✗[/red] Export failed: {e}")

        console.print()
        console.print(f"[green]Exports saved to: {export_dir}[/green]")


def _export_both(model_path: Path, output_dir: Path) -> None:
    """Export model to both SBML and JSON formats."""
    output_dir.mkdir(parents=True, exist_ok=True)

    sbml_path = output_dir / f"{model_path.stem}.xml"
    json_path = output_dir / f"{model_path.stem}.json"

    # If input is SBML, just copy and export JSON
    if model_path.suffix.lower() in (".xml", ".sbml"):
        import shutil
        shutil.copy2(model_path, sbml_path)
        export_model(model_path, json_path, "json")
    else:
        # If input is JSON, export both
        export_model(model_path, sbml_path, "sbml")
        import shutil
        shutil.copy2(model_path, json_path)

    console.print(f"  [green]✓[/green] {sbml_path}")
    console.print(f"  [green]✓[/green] {json_path}")
