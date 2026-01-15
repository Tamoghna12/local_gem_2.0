"""Database management CLI commands."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
from rich.table import Table

from localgem.core.config import get_config
from localgem.db.manager import DatabaseManager
from localgem.db.profiles import get_profile, list_profiles

app = typer.Typer(
    name="db",
    help="Database management commands",
    no_args_is_help=True,
)

console = Console()


@app.command()
def install(
    profile: Annotated[
        str,
        typer.Option(
            "--profile",
            "-p",
            help="Database profile to install (default, minimal, full)",
        ),
    ] = "default",
    path: Annotated[
        Path | None,
        typer.Option(
            "--path",
            help="Custom path for database installation",
        ),
    ] = None,
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            "-f",
            help="Force reinstall even if databases exist",
        ),
    ] = False,
) -> None:
    """Install required databases for CarveMe and gapseq.

    Profiles:
        - default: Standard databases for both pipelines
        - minimal: Minimal databases for testing
        - full: All available databases including optional ones
    """
    config = get_config()
    db_dir = path or config.effective_db_dir

    try:
        db_profile = get_profile(profile)
    except ValueError as e:
        console.print(f"[red]✗[/red] {e}")
        raise typer.Exit(1)

    console.print(f"[bold]Installing databases for profile: {profile}[/bold]")
    console.print(f"Target directory: {db_dir}")
    console.print()

    manager = DatabaseManager(db_dir)

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        console=console,
    ) as progress:
        for db_info in db_profile.databases:
            task = progress.add_task(f"Installing {db_info.name}...", total=100)

            try:
                manager.install_database(
                    db_info,
                    force=force,
                    progress_callback=lambda p: progress.update(task, completed=p * 100),
                )
                progress.update(task, completed=100)
                console.print(f"  [green]✓[/green] {db_info.name}")
            except Exception as e:
                progress.update(task, completed=100)
                console.print(f"  [red]✗[/red] {db_info.name}: {e}")

    console.print()
    console.print("[green]Database installation complete.[/green]")


@app.command(name="list")
def list_dbs(
    path: Annotated[
        Path | None,
        typer.Option(
            "--path",
            help="Database directory to list",
        ),
    ] = None,
) -> None:
    """List installed databases and their status."""
    config = get_config()
    db_dir = path or config.effective_db_dir

    manager = DatabaseManager(db_dir)
    installed = manager.list_installed()

    if not installed:
        console.print("[yellow]No databases installed.[/yellow]")
        console.print("Run [bold]localgem db install[/bold] to install databases.")
        return

    table = Table(title="Installed Databases")
    table.add_column("Name", style="cyan")
    table.add_column("Version")
    table.add_column("Size")
    table.add_column("Checksum", style="dim")
    table.add_column("Status")

    for db in installed:
        status = "[green]OK[/green]" if db.verified else "[red]Invalid[/red]"
        table.add_row(
            db.name,
            db.version or "unknown",
            db.size_human,
            db.checksum[:16] + "..." if db.checksum else "N/A",
            status,
        )

    console.print(table)


@app.command()
def verify(
    path: Annotated[
        Path | None,
        typer.Option(
            "--path",
            help="Database directory to verify",
        ),
    ] = None,
    fix: Annotated[
        bool,
        typer.Option(
            "--fix",
            help="Attempt to fix invalid databases by re-downloading",
        ),
    ] = False,
) -> None:
    """Verify integrity of installed databases."""
    config = get_config()
    db_dir = path or config.effective_db_dir

    manager = DatabaseManager(db_dir)
    results = manager.verify_all()

    all_valid = True
    for name, is_valid, message in results:
        if is_valid:
            console.print(f"[green]✓[/green] {name}: {message}")
        else:
            console.print(f"[red]✗[/red] {name}: {message}")
            all_valid = False

    if all_valid:
        console.print()
        console.print("[green]All databases verified successfully.[/green]")
    else:
        console.print()
        console.print("[yellow]Some databases failed verification.[/yellow]")
        if not fix:
            console.print("Run with [bold]--fix[/bold] to attempt repair.")
        else:
            console.print("Attempting to repair invalid databases...")
            console.print()

            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
                console=console,
            ) as progress:
                tasks: dict[str, int] = {}

                def progress_callback(name: str, p: float) -> None:
                    if name not in tasks:
                        tasks[name] = progress.add_task(f"Repairing {name}...", total=100)
                    progress.update(tasks[name], completed=p * 100)

                repair_results = manager.repair_invalid(progress_callback=progress_callback)

            # Show repair results
            repair_failed = False
            for name, success, message in repair_results:
                if success:
                    console.print(f"  [green]✓[/green] {name}: {message}")
                else:
                    console.print(f"  [red]✗[/red] {name}: {message}")
                    repair_failed = True

            if repair_failed:
                console.print()
                console.print("[red]Some databases could not be repaired.[/red]")
                raise typer.Exit(1)
            elif repair_results:
                console.print()
                console.print("[green]All invalid databases repaired successfully.[/green]")
            else:
                console.print("[yellow]No databases needed repair.[/yellow]")


@app.command()
def profiles() -> None:
    """Show available database profiles."""
    table = Table(title="Database Profiles")
    table.add_column("Profile", style="cyan")
    table.add_column("Description")
    table.add_column("Databases")

    for profile in list_profiles():
        db_names = ", ".join(db.name for db in profile.databases)
        table.add_row(profile.name, profile.description, db_names)

    console.print(table)


@app.command()
def clean(
    path: Annotated[
        Path | None,
        typer.Option(
            "--path",
            help="Database directory to clean",
        ),
    ] = None,
    all_dbs: Annotated[
        bool,
        typer.Option(
            "--all",
            help="Remove all databases (not just cache)",
        ),
    ] = False,
) -> None:
    """Clean database cache and temporary files."""
    config = get_config()
    db_dir = path or config.effective_db_dir

    manager = DatabaseManager(db_dir)

    if all_dbs:
        confirm = typer.confirm(
            "This will remove ALL databases. Are you sure?",
            default=False,
        )
        if not confirm:
            raise typer.Abort()
        manager.remove_all()
        console.print("[yellow]All databases removed.[/yellow]")
    else:
        manager.clean_cache()
        console.print("[green]Cache cleaned.[/green]")
