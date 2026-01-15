"""Doctor command for checking system dependencies."""

from __future__ import annotations

from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from localgem.core.config import get_config
from localgem.core.logging import get_logger
from localgem.core.subprocess_utils import (
    check_command_available,
    get_command_version,
)
from localgem.pipelines.gapseq import find_gapseq_executable

console = Console()
logger = get_logger(__name__)


def app(
    verbose: Annotated[
        bool,
        typer.Option(
            "--verbose",
            "-v",
            help="Show detailed version information",
        ),
    ] = False,
) -> None:
    """Check LocalGEM dependencies and configuration.

    Verifies that all required tools are installed and accessible:
    - CarveMe (model reconstruction)
    - gapseq (model reconstruction)
    - MEMOTE (quality control)
    - DIAMOND (sequence alignment, used by CarveMe)

    [bold]Examples:[/bold]

        localgem doctor
        localgem doctor --verbose
    """
    console.print("[bold]LocalGEM System Check[/bold]")
    console.print()

    config = get_config()
    all_ok = True
    results: list[tuple[str, str, str, bool]] = []  # (name, status, version, ok)

    # Check Python
    import sys
    python_version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    python_ok = sys.version_info >= (3, 10)
    results.append((
        "Python",
        "✓" if python_ok else "✗",
        python_version,
        python_ok,
    ))
    if not python_ok:
        all_ok = False

    # Check COBRApy
    try:
        import cobra
        cobra_version = cobra.__version__
        results.append(("COBRApy", "✓", cobra_version, True))
    except ImportError:
        results.append(("COBRApy", "✗", "not installed", False))
        all_ok = False

    # Check CarveMe
    if check_command_available("carve"):
        carve_version = get_command_version(["carve", "--version"])
        results.append(("CarveMe", "✓", carve_version, True))
    else:
        results.append(("CarveMe", "✗", "not found in PATH", False))
        all_ok = False

    # Check gapseq
    gapseq_exe = find_gapseq_executable()
    if gapseq_exe:
        gapseq_version = get_command_version([gapseq_exe, "--version"])
        # If it's not just "gapseq", it was found via robust search
        status = "✓"
        if gapseq_exe != "gapseq":
            gapseq_version += f" (via {gapseq_exe})"
        results.append(("gapseq", "✓", gapseq_version, True))
    else:
        results.append(("gapseq", "⚠", "not found in PATH", True))  # Optional

    # Check MEMOTE
    try:
        import memote
        memote_version = memote.__version__
        results.append(("MEMOTE", "✓", memote_version, True))
    except ImportError:
        results.append(("MEMOTE", "⚠", "not installed", True))  # Optional but recommended

    # Check DIAMOND (used by CarveMe)
    if check_command_available("diamond"):
        diamond_version = get_command_version(["diamond", "version"])
        results.append(("DIAMOND", "✓", diamond_version, True))
    else:
        results.append(("DIAMOND", "⚠", "not found (needed by CarveMe)", True))

    # Check LP solver
    solver_name = config.solver
    solver_ok = _check_solver(solver_name)
    if solver_ok:
        results.append((f"Solver ({solver_name})", "✓", "available", True))
    else:
        results.append((f"Solver ({solver_name})", "✗", "not available", False))
        all_ok = False

    # Display results
    table = Table(title="Dependency Status")
    table.add_column("Component", style="cyan")
    table.add_column("Status", justify="center")
    table.add_column("Version/Info")

    for name, status, version, ok in results:
        if status == "✓":
            style = "green"
        elif status == "⚠":
            style = "yellow"
        else:
            style = "red"
        table.add_row(name, f"[{style}]{status}[/{style}]", version)

    console.print(table)
    console.print()

    # Configuration info
    if verbose:
        console.print("[bold]Configuration:[/bold]")
        console.print(f"  Data directory: {config.effective_data_dir}")
        console.print(f"  Runs directory: {config.effective_runs_dir}")
        console.print(f"  DB directory: {config.effective_db_dir}")
        console.print(f"  Threads: {config.threads}")
        console.print(f"  Solver: {config.solver}")
        if config.llm_model_path:
            console.print(f"  LLM model: {config.llm_model_path}")
        console.print()

    # Summary
    if all_ok:
        console.print("[green]✓ All required dependencies are available[/green]")
    else:
        console.print("[red]✗ Some required dependencies are missing[/red]")
        console.print()
        console.print("[bold]Installation instructions:[/bold]")

        if not check_command_available("carve"):
            console.print()
            console.print("[cyan]CarveMe:[/cyan]")
            console.print("  pip install carveme")
            console.print("  # or: conda install -c bioconda carveme")

        if not find_gapseq_executable():
            console.print()
            console.print("[cyan]gapseq (optional):[/cyan]")
            console.print("  git clone https://github.com/jotech/gapseq.git")
            console.print("  cd gapseq && ./gapseq check")
            console.print("  export PATH=$PATH:$(pwd)")

        raise typer.Exit(1)


def _check_solver(solver_name: str) -> bool:
    """Check if the specified solver is available.

    Args:
        solver_name: Name of the LP solver to check.

    Returns:
        True if solver is available and working.
    """
    try:
        import cobra

        # Create a simple test model
        model = cobra.Model("test")
        met = cobra.Metabolite("m", compartment="c")
        rxn = cobra.Reaction("r")
        rxn.add_metabolites({met: -1})
        rxn.bounds = (0, 1000)
        model.add_reactions([rxn])
        model.objective = rxn

        # Try to solve
        with model:
            model.solver = solver_name
            solution = model.optimize()
            return solution.status == "optimal"

    except ImportError as e:
        logger.debug(f"Solver check failed - import error: {e}")
        return False
    except Exception as e:
        logger.debug(f"Solver check failed: {e}")
        return False
