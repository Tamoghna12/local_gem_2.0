"""Single-click development command for model reconstruction."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from localgem.core.logging import setup_logging
from localgem.pipelines import CarveMe, Gapseq
from localgem.qc.checks import generate_quality_score
from localgem.qc.memote import MemoteRunner
from localgem.risk.assessment import assess_input_quality
from localgem.risk.models import ConfidenceLevel

console = Console()
app = typer.Typer(help="Single-click model development workflow")


@app.callback(invoke_without_command=True)
def develop(
    input_file: Annotated[
        Path,
        typer.Option(
            "--input",
            "-i",
            help="Input FASTA file",
            exists=True,
        ),
    ],
    output_dir: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Output directory",
        ),
    ] = Path("develop_output"),
    pipeline: Annotated[
        str,
        typer.Option(
            "--pipeline",
            "-p",
            help="Pipeline to use (carveme/gapseq)",
        ),
    ] = "carveme",
    media: Annotated[
        str,
        typer.Option(
            "--media",
            "-m",
            help="Growth medium",
        ),
    ] = "M9",
    validate_thoroughly: Annotated[
        bool,
        typer.Option(
            "--validate-thoroughly",
            help="Run deep validation (multi-run audit) to check stability",
        ),
    ] = False,
    verbose: Annotated[
        bool,
        typer.Option(
            "--verbose",
            "-v",
            help="Enable verbose output",
        ),
    ] = False,
) -> None:
    """Run a standardized development workflow: Assess -> Build -> QC -> Report.

    This command prioritizes deterministic, high-quality reconstruction over speed.
    It performs:
    1. Input Risk Assessment (Genome quality check)
    2. Deterministic Reconstruction (Single-threaded)
    3. Comprehensive Quality Assessment (MEMOTE + Consistency)
    4. Optional: Deep Validation (Stochasticity Audit)
    """
    setup_logging(level="DEBUG" if verbose else "INFO")
    
    output_dir.mkdir(parents=True, exist_ok=True)
    
    console.print(Panel.fit(
        "[bold]LocalGEM Development Workflow[/bold]",
        border_style="blue"
    ))
    
    # 1. Risk Assessment
    console.print("\n[bold]Step 1: Input Risk Assessment[/bold]")
    risk_report = assess_input_quality(input_file)
    
    r_color = {
        ConfidenceLevel.HIGH: "green",
        ConfidenceLevel.MEDIUM: "yellow",
        ConfidenceLevel.LOW: "red"
    }[risk_report.confidence_level]
    
    console.print(f"Confidence Level: [{r_color}]{risk_report.confidence_level.value}[/{r_color}] "
                  f"(Score: {risk_report.confidence_score:.1f}/100)")
    
    if risk_report.risk_factors:
        console.print("Risk Factors Detected:")
        for risk in risk_report.risk_factors:
            console.print(f"  - [{r_color}]{risk.name}[/{r_color}]: {risk.description}")
            
    if risk_report.confidence_level == ConfidenceLevel.LOW:
        if not typer.confirm("Confidence is LOW. Do you want to proceed anyway?"):
            raise typer.Exit(1)

    # 2. Pipeline Execution
    model_path = None
    console.print("\n[bold]Step 2: Model Reconstruction[/bold]")
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        
        task_build = progress.add_task(f"Building model with {pipeline} (Deterministic)...", total=None)
        
        if pipeline == "carveme":
            adapter = CarveMe()
        else:
            adapter = Gapseq()
            
        if not adapter.is_available():
            progress.stop()
            console.print(f"[red]Error:[/red] {pipeline} not installed.")
            raise typer.Exit(1)
            
        result = adapter.run(
            fasta=input_file,
            output_dir=output_dir,
            media=media,
            threads=1,
            reproducible=True,
        )
        
        if not result.success:
            progress.stop()
            console.print(f"[red]Build Failed:[/red] {result.error}")
            if result.stderr:
                console.print(f"[dim]{result.stderr}[/dim]")
            raise typer.Exit(1)
            
        model_path = result.model_path
        progress.update(task_build, completed=True)
        console.print(f"[green]✓[/green] Model built: {model_path}")

        # 3. Quality Assessment
        console.print("\n[bold]Step 3: Quality Control[/bold]")
        task_qc = progress.add_task("Running Quality Assessment...", total=None)
        
        # Run MEMOTE
        memote_score = None
        try:
            memote_runner = MemoteRunner()
            memote_result = memote_runner.run(model_path, output_dir / "qc")
            if memote_result.success:
                memote_score = memote_result.total_score
        except Exception:
            console.print("[yellow]Warning:[/yellow] MEMOTE failed, proceeding with basic checks.")
            
        # Calculate Score
        try:
            qc_report = generate_quality_score(model_path, memote_score)
        except Exception as e:
            progress.stop()
            console.print(f"[red]QC Failed:[/red] {e}")
            raise typer.Exit(1)
            
        progress.update(task_qc, completed=True)

    # Report QC
    score = qc_report['total_score']
    color = "green" if score >= 80 else "yellow" if score >= 50 else "red"
    
    console.print(Panel(
        f"Total Quality Score: [{color}]{score}/100[/{color}]",
        title="Quality Assessment",
        border_style=color
    ))
    
    console.print("Breakdown:")
    for comp, val in qc_report['components'].items():
        max_val = qc_report['max_scores'][comp]
        console.print(f"  - {comp}: {val}/{max_val}")

    # 4. Optional Deep Validation
    if validate_thoroughly:
        console.print("\n[bold]Step 4: Deep Validation (Stochasticity Audit)[/bold]")
        from localgem.audit import AuditRunner
        
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            task_audit = progress.add_task("Running 3-replicate audit...", total=None)
            
            audit_runner = AuditRunner(
                pipeline=pipeline,
                num_runs=3,
                threads=1,
                media=media,
                reproducible=True
            )
            
            audit_result = audit_runner.run(
                input_file=input_file,
                output_dir=output_dir / "validation",
                skip_phenotypes=False
            )
            progress.update(task_audit, completed=True)
            
        if audit_result.is_deterministic:
            console.print("[green]✓[/green] Model is deterministic (3/3 runs identical).")
        else:
            console.print(f"[yellow]⚠[/yellow] Non-determinism detected: {audit_result.unique_hashes} variants found.")
            console.print(f"  Jaccard Similarity: {audit_result.jaccard_mean:.4f}")
            if audit_result.phenotype_impact:
                console.print("[red]CRITICAL:[/red] Phenotypes vary across runs.")
    
    console.print(f"\n[bold]Workflow Complete.[/bold] Output: {output_dir}")