"""CLI commands for lockfile management."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from localgem.core.manifest import Manifest, find_manifest
from localgem.lock.lockfile import Lockfile
from localgem.lock.verify import VerificationStatus, verify_lockfile

console = Console()

app = typer.Typer(
    name="lock",
    help="Lockfile management for reproducibility verification",
    no_args_is_help=True,
)


@app.command("create")
def create_lockfile(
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
            help="Output lockfile path (default: model.lock)",
        ),
    ] = None,
    input_file: Annotated[
        Path | None,
        typer.Option(
            "--input",
            "-i",
            help="Path to the input proteome file",
            exists=True,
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
) -> None:
    """Create a lockfile from a model and its build artifacts.

    The lockfile captures:
    - Input file checksums
    - Output model checksums (file and semantic content)
    - Environment versions (Python, LocalGEM, CarveMe, etc.)
    - Build parameters

    Example:
        localgem lock create --model model.xml --input proteome.faa
        localgem lock create --model model.xml --manifest manifest.yml
    """
    # Load manifest if provided or try to find it
    manifest = None
    if manifest_file:
        manifest = Manifest.load(manifest_file)
    else:
        # Try to find manifest in same directory as model
        manifest_path = find_manifest(model.parent)
        if manifest_path:
            try:
                manifest = Manifest.load(manifest_path)
                console.print(f"[dim]Found manifest: {manifest_path}[/dim]")
            except Exception:
                pass

    # Determine output path
    if output is None:
        output = model.with_suffix(".lock")

    try:
        lockfile = Lockfile.create(
            model_path=model,
            manifest=manifest,
            input_path=input_file,
        )
        lockfile.save(output)

        # Display summary
        console.print()
        console.print(f"[green]\u2713[/green] Created lockfile: [bold]{output}[/bold]")
        console.print()

        # Show content summary
        table = Table(title="Lockfile Summary", show_header=True)
        table.add_column("Section", style="cyan")
        table.add_column("Items", style="green")

        table.add_row("Inputs", str(len(lockfile.inputs)))
        table.add_row("Outputs", str(len(lockfile.outputs)))

        # Environment packages
        env_dict = lockfile.environment.model_dump(exclude_none=True)
        table.add_row("Environment", str(len(env_dict)))

        console.print(table)

        # Show model info
        if "model" in lockfile.outputs:
            out = lockfile.outputs["model"]
            console.print()
            console.print("[bold]Model Fingerprint:[/bold]")
            console.print(f"  Content hash: [cyan]{out.content_hash}[/cyan]")
            console.print(f"  Reactions:    {out.reactions}")
            console.print(f"  Metabolites:  {out.metabolites}")
            console.print(f"  Genes:        {out.genes}")

        console.print()
        console.print("[dim]Verify with: localgem lock verify --lockfile", str(output), "[/dim]")

    except Exception as e:
        console.print(f"[red]\u2717[/red] Failed to create lockfile: {e}")
        raise typer.Exit(1)


@app.command("verify")
def verify_lockfile_cmd(
    lockfile_path: Annotated[
        Path,
        typer.Option(
            "--lockfile",
            "-l",
            help="Path to the lockfile to verify",
            exists=True,
        ),
    ],
    base_dir: Annotated[
        Path | None,
        typer.Option(
            "--base-dir",
            "-d",
            help="Base directory for resolving relative paths",
        ),
    ] = None,
    skip_inputs: Annotated[
        bool,
        typer.Option(
            "--skip-inputs",
            help="Skip input file verification",
        ),
    ] = False,
    skip_outputs: Annotated[
        bool,
        typer.Option(
            "--skip-outputs",
            help="Skip output model verification",
        ),
    ] = False,
    skip_environment: Annotated[
        bool,
        typer.Option(
            "--skip-env",
            help="Skip environment verification",
        ),
    ] = False,
) -> None:
    """Verify current environment against a lockfile.

    Checks:
    - Environment versions match (Python, LocalGEM, solvers, etc.)
    - Input file checksums match
    - Output model checksums match (both file and semantic content)

    Example:
        localgem lock verify --lockfile model.lock
        localgem lock verify --lockfile model.lock --skip-env
    """
    try:
        lockfile = Lockfile.load(lockfile_path)
    except Exception as e:
        console.print(f"[red]\u2717[/red] Failed to load lockfile: {e}")
        raise typer.Exit(1)

    # Use lockfile directory as base if not specified
    if base_dir is None:
        base_dir = lockfile_path.parent

    result = verify_lockfile(
        lockfile,
        check_inputs=not skip_inputs,
        check_outputs=not skip_outputs,
        check_environment=not skip_environment,
        base_dir=base_dir,
    )

    # Display results
    console.print()
    console.print(Panel.fit(
        "[bold]LocalGEM Lockfile Verification[/bold]",
        border_style="blue",
    ))
    console.print()

    # Group items by category
    categories = ["environment", "input", "output"]
    category_names = {
        "environment": "Environment Check",
        "input": "Input Check",
        "output": "Output Check",
    }

    for category in categories:
        items = [i for i in result.items if i.category == category]
        if not items:
            continue

        console.print(f"[bold]{category_names[category]}:[/bold]")
        for item in items:
            if item.status == VerificationStatus.MATCH:
                symbol = "[green]\u2713[/green]"
                detail = f"{item.actual} (matches)"
            elif item.status == VerificationStatus.MISMATCH:
                symbol = "[red]\u2717[/red]"
                detail = f"{item.actual} [dim](expected {item.expected})[/dim]"
            elif item.status == VerificationStatus.MISSING:
                symbol = "[yellow]?[/yellow]"
                detail = f"not found [dim](expected {item.expected})[/dim]"
            else:
                symbol = "[dim]-[/dim]"
                detail = "skipped"

            console.print(f"  {symbol} {item.name}: {detail}")
        console.print()

    # Final result
    n_matched = len(result.matched)
    n_mismatched = len(result.mismatched)
    n_missing = len(result.missing)
    total = len(result.items)

    if result.passed:
        console.print(Panel.fit(
            f"[bold green]PASSED[/bold green] ({n_matched}/{total} checks passed)",
            border_style="green",
        ))
    else:
        failures = n_mismatched + n_missing
        console.print(Panel.fit(
            f"[bold red]FAILED[/bold red] ({failures} issue(s))",
            border_style="red",
        ))

        # Suggestions
        if n_mismatched > 0:
            console.print()
            console.print("[bold]To fix:[/bold]")
            for item in result.mismatched:
                if item.category == "environment":
                    console.print(f"  pip install {item.name}=={item.expected}")

        raise typer.Exit(1)


@app.command("show")
def show_lockfile(
    lockfile_path: Annotated[
        Path,
        typer.Option(
            "--lockfile",
            "-l",
            help="Path to the lockfile to display",
            exists=True,
        ),
    ],
) -> None:
    """Display contents of a lockfile.

    Example:
        localgem lock show --lockfile model.lock
    """
    try:
        lockfile = Lockfile.load(lockfile_path)
    except Exception as e:
        console.print(f"[red]\u2717[/red] Failed to load lockfile: {e}")
        raise typer.Exit(1)

    console.print()
    console.print(Panel.fit(
        f"[bold]Lockfile: {lockfile_path.name}[/bold]",
        border_style="blue",
    ))
    console.print()

    # Metadata
    console.print("[bold cyan]Metadata:[/bold cyan]")
    console.print(f"  Version:  {lockfile.lockfile_version}")
    console.print(f"  Created:  {lockfile.created_at}")
    console.print(f"  LocalGEM: {lockfile.localgem_version}")
    console.print()

    # Environment
    console.print("[bold cyan]Environment:[/bold cyan]")
    env = lockfile.environment.model_dump(exclude_none=True)
    for key, value in env.items():
        console.print(f"  {key}: {value}")
    console.print()

    # Inputs
    if lockfile.inputs:
        console.print("[bold cyan]Inputs:[/bold cyan]")
        for name, inp in lockfile.inputs.items():
            hash_short = inp.sha256[:27] + "..."
            console.print(f"  {name}: {inp.path}")
            console.print(f"    SHA256: {hash_short}")
            console.print(f"    Size:   {inp.size_bytes:,} bytes")
        console.print()

    # Outputs
    if lockfile.outputs:
        console.print("[bold cyan]Outputs:[/bold cyan]")
        for name, out in lockfile.outputs.items():
            console.print(f"  {name}: {out.path}")
            console.print(f"    File hash:    {out.sha256[:27]}...")
            console.print(f"    Content hash: {out.content_hash[:27]}...")
            console.print(f"    Reactions:    {out.reactions}")
            console.print(f"    Metabolites:  {out.metabolites}")
            console.print(f"    Genes:        {out.genes}")
        console.print()

    # Build params
    if lockfile.build_params:
        console.print("[bold cyan]Build Parameters:[/bold cyan]")
        params = lockfile.build_params.model_dump(exclude_none=True)
        for key, value in params.items():
            console.print(f"  {key}: {value}")
        console.print()

    # Integrity hash
    console.print("[bold cyan]Integrity:[/bold cyan]")
    console.print(f"  Lockfile hash: {lockfile.integrity_hash}")
