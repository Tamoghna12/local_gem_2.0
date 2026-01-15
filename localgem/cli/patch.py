"""Patch validation and application CLI commands."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from localgem.patch.applier import apply_patch
from localgem.patch.parser import load_patch
from localgem.patch.validator import ValidationResult, validate_patch

app = typer.Typer(
    name="patch",
    help="Patch validation and application",
    no_args_is_help=True,
)

console = Console()


@app.command()
def validate(
    model: Annotated[
        Path,
        typer.Option(
            "--model",
            "-m",
            help="Path to model file",
            exists=True,
        ),
    ],
    patch_file: Annotated[
        Path,
        typer.Option(
            "--patch",
            "-p",
            help="Path to patch file",
            exists=True,
        ),
    ],
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help="Enable strict validation mode",
        ),
    ] = False,
) -> None:
    """Validate a patch against a model without applying it.

    Checks that:
    - Patch schema is valid
    - Target model matches the patch's target checksum
    - All referenced IDs exist (or will be created by earlier changes)
    - All validation checks pass in dry-run mode

    [bold]Examples:[/bold]

        localgem patch validate --model model.xml --patch fix.json
    """
    console.print("[bold]Validating patch...[/bold]")
    console.print(f"  Model: {model}")
    console.print(f"  Patch: {patch_file}")
    console.print()

    try:
        patch = load_patch(patch_file)
    except Exception as e:
        console.print(f"[red]✗[/red] Failed to parse patch: {e}")
        raise typer.Exit(1)

    # Display patch info
    console.print(Panel(
        f"[bold]Goal:[/bold] {patch.intent.goal}\n"
        f"[bold]Risk Level:[/bold] {patch.intent.risk_level}\n"
        f"[bold]Changes:[/bold] {len(patch.changes)}\n"
        f"[bold]Uncertainty:[/bold] {patch.uncertainty.overall:.0%}",
        title="Patch Summary",
        border_style="blue",
    ))

    # Run validation
    result = validate_patch(model, patch, strict=strict)

    # Display results
    _display_validation_result(result)

    if not result.valid:
        raise typer.Exit(1)


@app.command(name="apply")
def apply_cmd(
    model: Annotated[
        Path,
        typer.Option(
            "--model",
            "-m",
            help="Path to input model file",
            exists=True,
        ),
    ],
    patch_file: Annotated[
        Path,
        typer.Option(
            "--patch",
            "-p",
            help="Path to patch file",
            exists=True,
        ),
    ],
    out: Annotated[
        Path,
        typer.Option(
            "--out",
            "-o",
            help="Output path for patched model",
        ),
    ],
    skip_validation: Annotated[
        bool,
        typer.Option(
            "--skip-validation",
            help="Skip pre-application validation (not recommended)",
        ),
    ] = False,
    skip_checks: Annotated[
        bool,
        typer.Option(
            "--skip-checks",
            help="Skip post-application checks (not recommended)",
        ),
    ] = False,
) -> None:
    """Apply a patch to a model.

    The patch is validated before application unless --skip-validation is used.
    Post-application checks are run to verify the patch succeeded.

    [bold]Examples:[/bold]

        localgem patch apply --model model.xml --patch fix.json --out model_fixed.xml
    """
    console.print("[bold]Applying patch...[/bold]")
    console.print(f"  Input:  {model}")
    console.print(f"  Patch:  {patch_file}")
    console.print(f"  Output: {out}")
    console.print()

    try:
        patch = load_patch(patch_file)
    except Exception as e:
        console.print(f"[red]✗[/red] Failed to parse patch: {e}")
        raise typer.Exit(1)

    # Pre-validation
    if not skip_validation:
        console.print("Running pre-validation...")
        result = validate_patch(model, patch, strict=False)
        if not result.valid:
            console.print("[red]✗[/red] Patch validation failed:")
            _display_validation_result(result)
            console.print("\nUse --skip-validation to force apply (not recommended).")
            raise typer.Exit(1)
        console.print("[green]✓[/green] Pre-validation passed")

    # Apply patch
    console.print("Applying changes...")
    try:
        result = apply_patch(model, patch, out, run_checks=not skip_checks)

        if result.success:
            console.print("[green]✓[/green] Patch applied successfully")
            console.print(f"  Output model: {out}")
            console.print(f"  Output checksum: {result.output_checksum}")

            if result.check_results:
                console.print("\n[bold]Post-application checks:[/bold]")
                for check in result.check_results:
                    status = "[green]✓[/green]" if check.passed else "[red]✗[/red]"
                    console.print(f"  {status} {check.name}: {check.message}")
        else:
            console.print(f"[red]✗[/red] Patch application failed: {result.error}")
            raise typer.Exit(1)

    except Exception as e:
        console.print(f"[red]✗[/red] Error applying patch: {e}")
        raise typer.Exit(1)


@app.command()
def show(
    patch_file: Annotated[
        Path,
        typer.Argument(
            help="Path to patch file",
            exists=True,
        ),
    ],
    verbose: Annotated[
        bool,
        typer.Option(
            "--verbose",
            "-v",
            help="Show all details including evidence",
        ),
    ] = False,
) -> None:
    """Display contents of a patch file."""
    try:
        patch = load_patch(patch_file)
    except Exception as e:
        console.print(f"[red]✗[/red] Failed to parse patch: {e}")
        raise typer.Exit(1)

    # Summary
    console.print(Panel(
        f"[bold]Version:[/bold] {patch.patch_version}\n"
        f"[bold]Created:[/bold] {patch.created_at}\n"
        f"[bold]Tool:[/bold] {patch.created_by.tool} v{patch.created_by.tool_version}\n"
        f"[bold]Target:[/bold] {patch.target_model.format}\n"
        f"[bold]Goal:[/bold] {patch.intent.goal}\n"
        f"[bold]Risk:[/bold] {patch.intent.risk_level}\n"
        f"[bold]Uncertainty:[/bold] {patch.uncertainty.overall:.0%}",
        title="Patch Information",
        border_style="blue",
    ))

    # Changes table
    table = Table(title="Changes")
    table.add_column("#", style="dim")
    table.add_column("Operation", style="cyan")
    table.add_column("Target")
    table.add_column("Justification")

    for i, change in enumerate(patch.changes, 1):
        target = _get_change_target(change)
        justification = change.justification[:50] + "..." if len(change.justification) > 50 else change.justification
        table.add_row(str(i), change.op, target, justification)

    console.print(table)

    # Evidence if verbose
    if verbose and patch.evidence:
        console.print("\n[bold]Evidence:[/bold]")
        for ev in patch.evidence:
            console.print(f"  • [{ev.type}] {ev.id}: {ev.path}")

    # Uncertainty notes
    if patch.uncertainty.notes:
        console.print("\n[bold]Uncertainty Notes:[/bold]")
        console.print(f"  {patch.uncertainty.notes}")


def _display_validation_result(result: ValidationResult) -> None:
    """Display validation results."""
    if result.valid:
        console.print("[green]✓[/green] Patch is valid")
    else:
        console.print("[red]✗[/red] Patch validation failed")

    if result.errors:
        console.print("\n[bold red]Errors:[/bold red]")
        for error in result.errors:
            console.print(f"  • {error}")

    if result.warnings:
        console.print("\n[bold yellow]Warnings:[/bold yellow]")
        for warning in result.warnings:
            console.print(f"  • {warning}")

    if result.check_results:
        console.print("\n[bold]Check Results:[/bold]")
        for check in result.check_results:
            status = "[green]✓[/green]" if check.passed else "[red]✗[/red]"
            console.print(f"  {status} {check.name}: {check.message}")


def _get_change_target(change) -> str:
    """Get the target identifier for a change."""
    if hasattr(change, "reaction_id"):
        return f"reaction:{change.reaction_id}"
    if hasattr(change, "metabolite_id"):
        return f"metabolite:{change.metabolite_id}"
    if hasattr(change, "entity_id"):
        return f"{change.entity_type}:{change.entity_id}"
    if hasattr(change, "reaction") and hasattr(change.reaction, "id"):
        return f"reaction:{change.reaction.id}"
    if hasattr(change, "metabolite") and hasattr(change.metabolite, "id"):
        return f"metabolite:{change.metabolite.id}"
    return "unknown"
