"""Build command for model reconstruction."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, TimeElapsedColumn

from localgem.core.checksums import compute_sha256
from localgem.core.config import MEDIA_PRESETS, generate_run_id, get_config
from localgem.core.logging import get_logger, setup_run_logging
from localgem.core.manifest import Manifest, ManifestOutput, ManifestParams, ModelMetrics
from localgem.export.formats import export_model
from localgem.pipelines.registry import get_pipeline_class
from localgem.qc.memote import MemoteRunner

console = Console()

# Mandatory quality threshold for publication-grade models
MEMOTE_THRESHOLD = 50.0


def app(
    proteins: Annotated[
        Path | None,
        typer.Option(
            "--proteins",
            "-p",
            help="[Recommended] Protein FASTA file (.faa) from Prodigal/Prokka",
            exists=True,
            readable=True,
        ),
    ] = None,
    genome: Annotated[
        Path | None,
        typer.Option(
            "--genome",
            "-g",
            help="[Experimental] Nucleotide FASTA file (.fna) - gene calling done internally",
            exists=True,
            readable=True,
        ),
    ] = None,
    fasta: Annotated[
        Path | None,
        typer.Option(
            "--fasta",
            "-f",
            help="[Deprecated] Use --proteins or --genome instead",
            exists=True,
            readable=True,
            hidden=True,
        ),
    ] = None,
    pipelines: Annotated[
        str,
        typer.Option(
            "--pipelines",
            help="Comma-separated list of pipelines (carveme,gapseq)",
        ),
    ] = "carveme",
    media: Annotated[
        str | None,
        typer.Option(
            "--media",
            "-m",
            help=f"Media preset ({', '.join(MEDIA_PRESETS.keys())}) or path to media file",
        ),
    ] = None,
    threads: Annotated[
        int | None,
        typer.Option(
            "--threads",
            "-t",
            help="Number of threads for parallel operations",
        ),
    ] = None,
    out: Annotated[
        Path | None,
        typer.Option(
            "--out",
            "-o",
            help="Output directory (default: auto-generated run directory)",
        ),
    ] = None,
    sample_id: Annotated[
        str | None,
        typer.Option(
            "--sample-id",
            "-s",
            help="Sample identifier for run naming",
        ),
    ] = None,
    gram: Annotated[
        str | None,
        typer.Option(
            "--gram",
            help="Gram staining (positive, negative, unknown)",
        ),
    ] = None,
    taxonomy: Annotated[
        str | None,
        typer.Option(
            "--taxonomy",
            help="Taxonomy string for organism",
        ),
    ] = None,
    skip_export: Annotated[
        bool,
        typer.Option(
            "--skip-export",
            help="Skip COBRA JSON export (only produce SBML)",
        ),
    ] = False,
    reproducible: Annotated[
        bool,
        typer.Option(
            "--reproducible",
            help="Enable reproducible mode (single-thread DIAMOND, slower but deterministic)",
        ),
    ] = False,
) -> None:
    """Build draft metabolic models from FASTA input.

    This command runs the selected reconstruction pipelines (CarveMe, gapseq)
    on the input FASTA file and produces SBML models with quality control.

    [bold]Recommended:[/bold] Use --proteins with a protein FASTA from Prodigal/Prokka
    for stable gene IDs and reproducible GPR associations.

    [bold]Examples:[/bold]

        # Recommended: Build from protein FASTA
        localgem build --proteins proteome.faa

        # Experimental: Build from genome (internal gene calling)
        localgem build --genome genome.fna

        # Build with both pipelines
        localgem build --proteins proteome.faa --pipelines carveme,gapseq

        # Build with specific media
        localgem build --proteins proteome.faa --media M9
    """
    config = get_config()

    # Input validation: exactly one of proteins, genome, or fasta must be provided
    input_count = sum(1 for x in [proteins, genome, fasta] if x is not None)
    if input_count == 0:
        console.print("[red]✗[/red] No input provided. Use --proteins (recommended) or --genome")
        console.print()
        console.print("[dim]Examples:[/dim]")
        console.print("  localgem build --proteins proteome.faa  [green](recommended)[/green]")
        console.print("  localgem build --genome genome.fna      [yellow](experimental)[/yellow]")
        raise typer.Exit(1)
    if input_count > 1:
        console.print("[red]✗[/red] Multiple inputs provided. Use only one of --proteins or --genome")
        raise typer.Exit(1)

    # Determine input type and set appropriate flags
    if proteins is not None:
        input_fasta = proteins
        input_type = "protein"
        is_dna = False
    elif genome is not None:
        input_fasta = genome
        input_type = "nucleotide"
        is_dna = True
        # Emit experimental warning for genome input
        console.print(Panel(
            "[yellow]⚠ EXPERIMENTAL MODE[/yellow]\n\n"
            "Using nucleotide FASTA with internal gene calling.\n"
            "This may result in:\n"
            "  • Unstable gene IDs across runs\n"
            "  • Potential GPR traceability issues\n"
            "  • Codon table assumptions\n\n"
            "[dim]For reproducible results, use --proteins with a protein FASTA\n"
            "from Prodigal, Prokka, or your annotation pipeline.[/dim]",
            title="Genome Mode Warning",
            border_style="yellow",
        ))
    else:
        # Legacy --fasta option
        input_fasta = fasta
        console.print("[yellow]⚠[/yellow] --fasta is deprecated. Use --proteins or --genome instead.")
        # Auto-detect based on extension
        ext = fasta.suffix.lower()
        if ext == ".faa":
            input_type = "protein"
            is_dna = False
        else:
            input_type = "nucleotide"
            is_dna = True

    # Reproducibility warning for multi-threaded mode
    if not reproducible:
        console.print(
            "[dim]Note: For bit-identical reproducibility, use --reproducible "
            "(slower but deterministic)[/dim]"
        )

    # Parse pipelines
    pipeline_names = [p.strip().lower() for p in pipelines.split(",")]
    valid_pipelines = {"carveme", "gapseq"}
    invalid = set(pipeline_names) - valid_pipelines
    if invalid:
        console.print(f"[red]✗[/red] Unknown pipelines: {', '.join(invalid)}")
        console.print(f"Valid pipelines: {', '.join(valid_pipelines)}")
        raise typer.Exit(1)

    # Generate run ID and create directories
    run_id = generate_run_id(sample_id or input_fasta.stem)
    run_dir = out or (config.effective_runs_dir / run_id)
    run_dir.mkdir(parents=True, exist_ok=True)

    # Set up logging
    log_file = setup_run_logging(run_dir, run_id)
    logger = get_logger(run_id=run_id)

    console.print(Panel(
        f"[bold]Run ID:[/bold] {run_id}\n"
        f"[bold]Input:[/bold] {input_fasta} ({input_type})\n"
        f"[bold]Pipelines:[/bold] {', '.join(pipeline_names)}\n"
        f"[bold]Reproducible:[/bold] {reproducible}\n"
        f"[bold]Output:[/bold] {run_dir}",
        title="LocalGEM Build",
        border_style="blue",
    ))

    # Compute input checksum
    fasta_checksum = compute_sha256(input_fasta)
    logger.info(f"Input FASTA checksum: {fasta_checksum}")

    # Create manifest
    params = ManifestParams(
        pipelines=pipeline_names,
        threads=threads or config.threads,
        media=media,
        gram=gram,  # type: ignore[arg-type]
        taxonomy=taxonomy,
    )
    manifest = Manifest.create(run_id, params, config.solver)
    fasta_type = "fasta_nucleotide" if is_dna else "fasta_protein"
    manifest.add_input("fasta", str(input_fasta), fasta_checksum, fasta_type)

    # Create pipeline adapters
    adapters: dict[str, PipelineAdapter] = {}
    for name in pipeline_names:
        adapter_cls = get_pipeline_class(name)
        adapters[name] = adapter_cls()

    # Update software versions
    for name, adapter in adapters.items():
        version = adapter.get_version()
        if name == "carveme":
            manifest.software.carveme = version
        elif name == "gapseq":
            manifest.software.gapseq = version

    # Run pipelines
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        for name, adapter in adapters.items():
            task = progress.add_task(f"Running {name}...", total=None)
            logger.info(f"Starting {name} pipeline")

            pipeline_dir = run_dir / "models" / name
            pipeline_dir.mkdir(parents=True, exist_ok=True)

            try:
                result = adapter.run(
                    fasta=input_fasta,
                    output_dir=pipeline_dir,
                    media=media,
                    threads=threads or config.threads,
                    gram=gram,
                    taxonomy=taxonomy,
                    reproducible=reproducible,
                )

                if result.success:
                    progress.update(task, description=f"[green]✓[/green] {name}")
                    logger.info(f"{name} completed successfully")

                    # Automated Stochasticity Check (Mandatory for Reproducible Mode)
                    if reproducible:
                        progress.update(task, description=f"Verifying determinism for {name}...")
                        audit_dir = pipeline_dir / "audit_verification"
                        audit_dir.mkdir(parents=True, exist_ok=True)
                        
                        audit_result = adapter.run(
                            fasta=input_fasta,
                            output_dir=audit_dir,
                            media=media,
                            threads=threads or config.threads,
                            gram=gram,
                            taxonomy=taxonomy,
                            reproducible=True,
                        )
                        
                        if audit_result.success and result.model_path and audit_result.model_path:
                            h1 = compute_sha256(result.model_path)
                            h2 = compute_sha256(audit_result.model_path)
                            if h1 != h2:
                                error_msg = f"NON-DETERMINISM DETECTED in reproducible mode for {name}!"
                                logger.critical(error_msg)
                                console.print(f"[red]CRITICAL:[/red] {error_msg}")
                                console.print(f"  Run 1: {h1}")
                                console.print(f"  Run 2: {h2}")
                                raise typer.Exit(code=1)
                            else:
                                logger.info(f"Reproducibility verified for {name}")

                    # Export to JSON if requested
                    if not skip_export and result.model_path:
                        json_path = pipeline_dir / "model.json"
                        export_model(result.model_path, json_path, "json")

                    # Calculate model metrics
                    metrics = None
                    if result.model_path:
                        try:
                            import cobra
                            model = cobra.io.read_sbml_model(str(result.model_path))

                            # Count reactions with GPR
                            reactions_with_gpr = sum(
                                1 for r in model.reactions
                                if r.gene_reaction_rule and r.gene_reaction_rule.strip()
                            )

                            # Count exchange reactions
                            exchange_rxns = len([r for r in model.reactions if r.id.startswith("EX_")])

                            # Run FBA
                            fba_objective = None
                            fba_status = None
                            try:
                                solution = model.optimize()
                                fba_objective = solution.objective_value
                                fba_status = solution.status
                            except Exception:
                                fba_status = "error"

                            total_rxns = len(model.reactions)
                            metrics = ModelMetrics(
                                num_reactions=total_rxns,
                                num_metabolites=len(model.metabolites),
                                num_genes=len(model.genes),
                                num_reactions_with_gpr=reactions_with_gpr,
                                gpr_coverage=reactions_with_gpr / total_rxns if total_rxns > 0 else 0.0,
                                num_exchange_reactions=exchange_rxns,
                                fba_objective=fba_objective,
                                fba_status=fba_status,
                            )

                            logger.info(
                                f"Model metrics for {name}: "
                                f"{metrics.num_reactions} rxns, "
                                f"{metrics.num_genes} genes, "
                                f"GPR coverage {metrics.gpr_coverage:.1%}"
                            )
                        except Exception as e:
                            logger.warning(f"Failed to calculate model metrics: {e}")

                    # Create output record
                    output = ManifestOutput(
                        pipeline=name,
                        model_sbml=str(result.model_path) if result.model_path else None,
                        model_json=str(pipeline_dir / "model.json") if not skip_export else None,
                        model_sha256=compute_sha256(result.model_path) if result.model_path else None,
                        metrics=metrics,
                    )

                    # Mandatory MEMOTE Quality Control
                    if result.model_path:
                        qc_dir = run_dir / "qc" / name
                        qc_dir.mkdir(parents=True, exist_ok=True)

                        progress.update(task, description=f"Running mandatory MEMOTE for {name}...")
                        runner = MemoteRunner()
                        
                        # Verify tool availability first
                        if not runner.is_available():
                            error_msg = "MEMOTE not found. QC is mandatory for publication-grade models."
                            logger.critical(error_msg)
                            console.print(f"[red]CRITICAL:[/red] {error_msg}")
                            raise typer.Exit(code=1)

                        memote_result = runner.run(result.model_path, qc_dir)

                        if memote_result.success:
                            output.memote_html = str(memote_result.html_path)
                            output.memote_json = str(memote_result.json_path)
                            output.memote_score = memote_result.total_score
                            logger.info(f"MEMOTE score for {name}: {memote_result.total_score:.2f}")

                            if memote_result.total_score < MEMOTE_THRESHOLD:
                                error_msg = (
                                    f"MEMOTE score {memote_result.total_score:.2f} "
                                    f"is below threshold {MEMOTE_THRESHOLD}"
                                )
                                logger.error(error_msg)
                                console.print(f"[red]Pipeline {name} failed QC:[/red] {error_msg}")
                                raise typer.Exit(code=1)
                        else:
                            error_msg = f"MEMOTE failed: {memote_result.error}"
                            logger.error(error_msg)
                            console.print(f"[red]CRITICAL:[/red] {error_msg}")
                            raise typer.Exit(code=1)

                    manifest.add_output(output)
                else:
                    progress.update(task, description=f"[red]✗[/red] {name}")
                    logger.error(f"{name} failed: {result.error}")
                    console.print(f"[red]Pipeline {name} failed:[/red] {result.error}")

            except Exception as e:
                # Re-raise exit exceptions to ensure proper CLI exit codes
                if isinstance(e, (typer.Exit, typer.Abort)):
                    raise e

                progress.update(task, description=f"[red]✗[/red] {name}")
                logger.exception(f"Error running {name}")
                console.print(f"[red]Pipeline {name} error:[/red] {e}")

    # Save manifest
    manifest_path = run_dir / "manifest.yml"
    manifest.save(manifest_path)
    logger.info(f"Manifest saved to {manifest_path}")

    # Summary
    console.print()
    console.print(Panel(
        f"[bold]Run completed:[/bold] {run_id}\n"
        f"[bold]Outputs:[/bold] {run_dir}\n"
        f"[bold]Manifest:[/bold] {manifest_path}\n"
        f"[bold]Logs:[/bold] {log_file}",
        title="Build Complete",
        border_style="green",
    ))

    # Print next steps
    console.print()
    console.print("[dim]Next steps:[/dim]")
    console.print(f"  View QC:       localgem qc --run {run_id}")
    if len(pipeline_names) > 1:
        console.print(f"  Compare:       localgem compare --run {run_id}")
    console.print(f"  Export:        localgem export --run {run_id}")
