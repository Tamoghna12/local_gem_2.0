"""Dependency installation and management commands."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from localgem.core.config import get_config

console = Console()

app = typer.Typer(help="Dependency installation commands")


@app.command()
def install(
    tool: Annotated[
        str,
        typer.Argument(
            help="Tool to install (gapseq, carveme)",
        ),
    ],
    path: Annotated[
        Path | None,
        typer.Option(
            "--path",
            "-p",
            help="Custom installation path (default: ~/.local/share/localgem/tools)",
        ),
    ] = None,
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            "-f",
            help="Force reinstall even if already present",
        ),
    ] = False,
) -> None:
    """Install a reconstruction tool.

    [bold]Supported tools:[/bold]
    - gapseq: Bottom-up metabolic model reconstruction
    - carveme: Top-down metabolic model reconstruction

    [bold]Examples:[/bold]

        localgem deps install gapseq
        localgem deps install gapseq --path /opt/gapseq
        localgem deps install carveme
    """
    tool = tool.lower()

    if tool == "gapseq":
        _install_gapseq(path, force)
    elif tool == "carveme":
        _install_carveme(force)
    else:
        console.print(f"[red]✗[/red] Unknown tool: {tool}")
        console.print("Supported tools: gapseq, carveme")
        raise typer.Exit(1)


@app.command()
def register(
    tool: Annotated[
        str,
        typer.Argument(help="Tool to register (gapseq)"),
    ],
    path: Annotated[
        Path,
        typer.Argument(
            help="Path to existing installation",
            exists=True,
        ),
    ],
) -> None:
    """Register an existing tool installation.

    Use this if you already have gapseq installed and want LocalGEM to use it.

    [bold]Examples:[/bold]

        localgem deps register gapseq /path/to/gapseq
    """
    tool = tool.lower()

    if tool == "gapseq":
        _register_gapseq(path)
    else:
        console.print(f"[red]✗[/red] Registration not supported for: {tool}")
        raise typer.Exit(1)


@app.command()
def status() -> None:
    """Show installation status of all tools."""
    from localgem.pipelines import CarveMe, Gapseq

    console.print("[bold]Tool Installation Status[/bold]")
    console.print()

    # CarveMe
    carveme = CarveMe()
    carve_path = shutil.which("carve")
    if carveme.is_available():
        version = carveme.get_version()
        console.print(f"[green]✓[/green] CarveMe: {version}")
        console.print(f"    Path: {carve_path}")
    else:
        console.print("[red]✗[/red] CarveMe: not installed")
        console.print("    Install: localgem deps install carveme")

    console.print()

    # gapseq
    gapseq = Gapseq()
    gapseq_path = shutil.which("gapseq")

    # Also check registered path
    config = get_config()
    registered_path = _get_registered_gapseq_path()

    if gapseq.is_available():
        version = gapseq.get_version()
        console.print(f"[green]✓[/green] gapseq: {version}")
        console.print(f"    Path: {gapseq_path}")
    elif registered_path and registered_path.exists():
        console.print("[yellow]⚠[/yellow] gapseq: registered but not in PATH")
        console.print(f"    Registered: {registered_path}")
        console.print(f"    Add to PATH: export PATH=$PATH:{registered_path}")
    else:
        console.print("[red]✗[/red] gapseq: not installed")
        console.print("    Install: localgem deps install gapseq")

    console.print()

    # DIAMOND (dependency)
    diamond_path = shutil.which("diamond")
    if diamond_path:
        try:
            result = subprocess.run(
                ["diamond", "version"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            version = result.stdout.strip().split("\n")[0]
            console.print(f"[green]✓[/green] DIAMOND: {version}")
        except Exception:
            console.print("[green]✓[/green] DIAMOND: installed")
        console.print(f"    Path: {diamond_path}")
    else:
        console.print("[red]✗[/red] DIAMOND: not installed (required by CarveMe)")


def _install_gapseq(custom_path: Path | None, force: bool) -> None:
    """Install gapseq from GitHub."""
    config = get_config()

    # Determine installation path
    if custom_path:
        install_dir = custom_path
    else:
        install_dir = config.effective_data_dir / "tools" / "gapseq"

    gapseq_exe = install_dir / "gapseq"

    # Check if already installed
    if gapseq_exe.exists() and not force:
        console.print(f"[yellow]⚠[/yellow] gapseq already installed at: {install_dir}")
        console.print("Use --force to reinstall")
        return

    console.print(Panel(
        "Installing gapseq from GitHub.\n\n"
        "[bold]Requirements:[/bold]\n"
        "  • git\n"
        "  • R (with required packages)\n"
        "  • NCBI BLAST+\n"
        "  • barrnap, bedtools, exonerate\n\n"
        "[dim]See: https://github.com/jotech/gapseq[/dim]",
        title="gapseq Installation",
        border_style="blue",
    ))

    # Check prerequisites
    missing = []
    for cmd in ["git", "R", "blastp"]:
        if not shutil.which(cmd):
            missing.append(cmd)

    if missing:
        console.print(f"[red]✗[/red] Missing prerequisites: {', '.join(missing)}")
        console.print()
        console.print("[bold]Install prerequisites first:[/bold]")
        console.print("  Ubuntu/Debian:")
        console.print("    sudo apt install git r-base ncbi-blast+ barrnap bedtools exonerate")
        console.print("  Fedora:")
        console.print("    sudo dnf install git R ncbi-blast+ barrnap bedtools exonerate")
        raise typer.Exit(1)

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        # Clone repository
        task = progress.add_task("Cloning gapseq repository...", total=None)

        install_dir.parent.mkdir(parents=True, exist_ok=True)

        if install_dir.exists():
            shutil.rmtree(install_dir)

        try:
            result = subprocess.run(
                ["git", "clone", "--depth", "1", "https://github.com/jotech/gapseq.git", str(install_dir)],
                capture_output=True,
                text=True,
                timeout=300,
            )
            if result.returncode != 0:
                console.print(f"[red]✗[/red] Git clone failed: {result.stderr}")
                raise typer.Exit(1)

            progress.update(task, description="[green]✓[/green] Cloned repository")

        except subprocess.TimeoutExpired:
            console.print("[red]✗[/red] Clone timed out")
            raise typer.Exit(1)

        # Run gapseq check to download databases
        task2 = progress.add_task("Running gapseq setup (downloading databases)...", total=None)

        try:
            result = subprocess.run(
                ["./gapseq", "check"],
                cwd=install_dir,
                capture_output=True,
                text=True,
                timeout=1800,  # 30 minutes for database download
            )
            # gapseq check may return non-zero but still work
            progress.update(task2, description="[green]✓[/green] Setup complete")

        except subprocess.TimeoutExpired:
            console.print("[yellow]⚠[/yellow] Setup timed out - databases may need manual download")

    # Register the installation
    _save_registered_path("gapseq", install_dir)

    console.print()
    console.print(f"[green]✓[/green] gapseq installed to: {install_dir}")
    console.print()
    console.print("[bold]Add to PATH:[/bold]")
    console.print(f"  export PATH=$PATH:{install_dir}")
    console.print()
    console.print("Or add to ~/.bashrc for persistence:")
    console.print(f"  echo 'export PATH=$PATH:{install_dir}' >> ~/.bashrc")
    console.print()
    console.print("Verify with: localgem doctor")


def _install_carveme(force: bool) -> None:
    """Install CarveMe via pip."""
    if shutil.which("carve") and not force:
        console.print("[yellow]⚠[/yellow] CarveMe already installed")
        console.print("Use --force to reinstall")
        return

    console.print(Panel(
        "Installing CarveMe via pip.\n\n"
        "[bold]Requirements:[/bold]\n"
        "  • DIAMOND (sequence aligner)\n"
        "  • Python 3.8+\n\n"
        "[dim]See: https://github.com/cdanielmachado/carveme[/dim]",
        title="CarveMe Installation",
        border_style="blue",
    ))

    # Check DIAMOND
    if not shutil.which("diamond"):
        console.print("[yellow]⚠[/yellow] DIAMOND not found - CarveMe requires it")
        console.print()
        console.print("[bold]Install DIAMOND first:[/bold]")
        console.print("  conda install -c bioconda diamond")
        console.print("  # or download from: https://github.com/bbuchfink/diamond")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Installing CarveMe...", total=None)

        try:
            result = subprocess.run(
                ["pip", "install", "carveme"],
                capture_output=True,
                text=True,
                timeout=300,
            )
            if result.returncode != 0:
                # Try with uv
                result = subprocess.run(
                    ["uv", "pip", "install", "carveme"],
                    capture_output=True,
                    text=True,
                    timeout=300,
                )
                if result.returncode != 0:
                    console.print(f"[red]✗[/red] Installation failed: {result.stderr}")
                    raise typer.Exit(1)

            progress.update(task, description="[green]✓[/green] CarveMe installed")

        except subprocess.TimeoutExpired:
            console.print("[red]✗[/red] Installation timed out")
            raise typer.Exit(1)

    console.print()
    console.print("[green]✓[/green] CarveMe installed successfully")
    console.print()
    console.print("Verify with: localgem doctor")


def _register_gapseq(path: Path) -> None:
    """Register an existing gapseq installation."""
    gapseq_exe = path / "gapseq" if path.is_dir() else path

    if not gapseq_exe.exists():
        console.print(f"[red]✗[/red] gapseq executable not found at: {gapseq_exe}")
        raise typer.Exit(1)

    # Verify it works
    try:
        result = subprocess.run(
            [str(gapseq_exe), "--version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        version = result.stdout.strip() or result.stderr.strip() or "unknown"
    except Exception as e:
        console.print(f"[red]✗[/red] Failed to verify gapseq: {e}")
        raise typer.Exit(1)

    # Save registration
    install_dir = gapseq_exe.parent if gapseq_exe.name == "gapseq" else path
    _save_registered_path("gapseq", install_dir)

    console.print(f"[green]✓[/green] Registered gapseq: {install_dir}")
    console.print(f"    Version: {version}")
    console.print()
    console.print("[bold]Add to PATH:[/bold]")
    console.print(f"  export PATH=$PATH:{install_dir}")


def _save_registered_path(tool: str, path: Path) -> None:
    """Save a registered tool path."""
    config = get_config()
    registry_file = config.effective_data_dir / "tool_registry.txt"
    registry_file.parent.mkdir(parents=True, exist_ok=True)

    # Load existing registry
    registry: dict[str, str] = {}
    if registry_file.exists():
        for line in registry_file.read_text().strip().split("\n"):
            if "=" in line:
                k, v = line.split("=", 1)
                registry[k.strip()] = v.strip()

    registry[tool] = str(path)

    # Save
    lines = [f"{k}={v}" for k, v in registry.items()]
    registry_file.write_text("\n".join(lines))


def _get_registered_gapseq_path() -> Path | None:
    """Get registered gapseq path if any."""
    config = get_config()
    registry_file = config.effective_data_dir / "tool_registry.txt"

    if not registry_file.exists():
        return None

    for line in registry_file.read_text().strip().split("\n"):
        if line.startswith("gapseq="):
            return Path(line.split("=", 1)[1])

    return None
