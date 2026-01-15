"""Main CLI entry point for LocalGEM."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel

from localgem import __version__
from localgem.core.config import get_config
from localgem.core.logging import setup_logging

# Create main app
app = typer.Typer(
    name="localgem",
    help="LocalGEM: Linux-first offline FASTA to GEM reconstruction tool",
    no_args_is_help=True,
    rich_markup_mode="rich",
)

# Import and register subcommands
from localgem.cli.agent import app as agent_app
from localgem.cli.audit import app as audit_app
from localgem.cli.benchmark import app as benchmark_app
from localgem.cli.build import app as build_app
from localgem.cli.compare import app as compare_app
from localgem.cli.db import app as db_app
from localgem.cli.deps import app as deps_app
from localgem.cli.doctor import app as doctor_app
from localgem.cli.export import app as export_app
from localgem.cli.lock import app as lock_app
from localgem.cli.patch import app as patch_app
from localgem.cli.qc import app as qc_app
from localgem.cli.report import app as report_app
from localgem.cli.validate import app as validate_app
from localgem.cli.develop import app as develop_app

app.add_typer(db_app, name="db", help="Database management commands")
app.add_typer(agent_app, name="agent", help="Agent commands for patch proposals")
app.add_typer(patch_app, name="patch", help="Patch validation and application")
app.add_typer(benchmark_app, name="benchmark", help="Benchmarking commands")
app.add_typer(deps_app, name="deps", help="Tool installation and management")
app.add_typer(lock_app, name="lock", help="Lockfile management for reproducibility")
app.add_typer(audit_app, name="audit", help="Stochasticity audit for reproducibility testing")
app.add_typer(develop_app, name="develop", help="Single-click development workflow")

# Register standalone commands from submodules
app.command(name="build")(build_app)
app.command(name="qc")(qc_app)
app.command(name="compare")(compare_app)
app.command(name="export")(export_app)
app.command(name="validate-fasta")(validate_app)
app.command(name="doctor")(doctor_app)
app.command(name="report")(report_app)

console = Console()


def version_callback(value: bool) -> None:
    """Print version and exit."""
    if value:
        console.print(f"[bold blue]LocalGEM[/bold blue] version {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool | None,
        typer.Option(
            "--version",
            "-V",
            help="Show version and exit",
            callback=version_callback,
            is_eager=True,
        ),
    ] = None,
    verbose: Annotated[
        bool,
        typer.Option(
            "--verbose",
            "-v",
            help="Enable verbose output",
        ),
    ] = False,
    quiet: Annotated[
        bool,
        typer.Option(
            "--quiet",
            "-q",
            help="Suppress non-essential output",
        ),
    ] = False,
    config_file: Annotated[
        Path | None,
        typer.Option(
            "--config",
            "-c",
            help="Path to configuration file",
        ),
    ] = None,
) -> None:
    """LocalGEM: Generate draft genome-scale metabolic models from FASTA inputs.

    LocalGEM provides a reproducible, offline-first workflow for metabolic model
    reconstruction using CarveMe and gapseq, with MEMOTE quality control and
    an offline agent for patch proposals.

    [bold]Quick Start:[/bold]

        1. Install databases:     localgem db install
        2. Build a model:         localgem build --fasta genome.fna
        3. Run quality control:   localgem qc --run <run_id>
        4. Compare pipelines:     localgem compare --run <run_id>

    [bold]Documentation:[/bold]
        https://github.com/localgem/localgem
    """
    # Set up logging based on verbosity
    if verbose:
        setup_logging(level="DEBUG")
    elif quiet:
        setup_logging(level="WARNING")
    else:
        setup_logging(level="INFO")


@app.command()
def info() -> None:
    """Show LocalGEM configuration and environment information."""
    config = get_config()

    info_text = f"""[bold]LocalGEM v{__version__}[/bold]

[bold cyan]Directories:[/bold cyan]
  Data:      {config.data_dir}
  Runs:      {config.effective_runs_dir}
  Databases: {config.effective_db_dir}
  Cache:     {config.effective_cache_dir}

[bold cyan]Settings:[/bold cyan]
  Threads:   {config.threads}
  Solver:    {config.solver}
  Log Level: {config.log_level}

[bold cyan]Agent:[/bold cyan]
  LLM Model: {config.llm_model_path or 'Not configured'}
  Context:   {config.llm_context_size} tokens
"""

    console.print(Panel(info_text, title="LocalGEM Configuration", border_style="blue"))


@app.command()
def init(
    path: Annotated[
        Path | None,
        typer.Argument(
            help="Directory to initialize (default: current directory)",
        ),
    ] = None,
) -> None:
    """Initialize LocalGEM directories and configuration."""
    config = get_config()

    try:
        config.ensure_directories()
        console.print("[green]✓[/green] Created LocalGEM directories:")
        console.print(f"  Data:      {config.data_dir}")
        console.print(f"  Runs:      {config.effective_runs_dir}")
        console.print(f"  Databases: {config.effective_db_dir}")
        console.print(f"  Cache:     {config.effective_cache_dir}")
        console.print()
        console.print(
            "[dim]Next steps:[/dim]\n"
            "  1. Run [bold]localgem db install[/bold] to download required databases\n"
            "  2. Run [bold]localgem build --fasta <file>[/bold] to generate a model"
        )
    except Exception as e:
        console.print(f"[red]✗[/red] Failed to initialize: {e}")
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
