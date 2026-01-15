"""Agent CLI commands for patch proposal generation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from localgem.agent.patch_families import PATCH_FAMILY_SPECS, PatchFamily, get_available_families
from localgem.agent.proposer import ConstrainedProposer, PatchProposer, ProposalResult
from localgem.core.config import get_config
from localgem.core.manifest import Manifest, find_manifest

app = typer.Typer(
    name="agent",
    help="Agent commands for patch proposals",
    no_args_is_help=True,
)

console = Console()


@app.command()
def propose(
    run: Annotated[
        str | None,
        typer.Option(
            "--run",
            "-r",
            help="Run ID to analyze",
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
        str,
        typer.Option(
            "--pipeline",
            help="Pipeline to analyze (carveme or gapseq)",
        ),
    ] = "carveme",
    goal: Annotated[
        str,
        typer.Option(
            "--goal",
            "-g",
            help="Goal for the agent (e.g., 'fix blocked biomass')",
        ),
    ] = "fix blocked biomass",
    budget: Annotated[
        int,
        typer.Option(
            "--budget",
            "-b",
            help="Maximum number of changes to propose",
        ),
    ] = 5,
    output: Annotated[
        Path | None,
        typer.Option(
            "--out",
            "-o",
            help="Output path for patch file",
        ),
    ] = None,
    llm_model: Annotated[
        Path | None,
        typer.Option(
            "--llm-model",
            help="Path to LLM model file (GGUF format)",
        ),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run",
            help="Show what would be proposed without writing files",
        ),
    ] = False,
) -> None:
    """Generate patch proposals using the offline agent (legacy mode).

    For publication-quality proposals with metrics, use `localgem agent fix` instead.

    [bold]Examples:[/bold]

        # Propose fixes for a run
        localgem agent propose --run <run_id> --goal "fix blocked biomass"

        # Propose fixes for a specific model
        localgem agent propose --model model.xml --goal "add missing exchanges"

        # Limit number of proposed changes
        localgem agent propose --run <run_id> --budget 3
    """
    config = get_config()

    # Resolve model and QC paths
    model_path: Path | None = None
    memote_path: Path | None = None
    run_dir: Path | None = None

    if model:
        model_path = model
    elif run:
        run_dir = config.effective_runs_dir / run
        if not run_dir.exists():
            console.print(f"[red]x[/red] Run not found: {run}")
            raise typer.Exit(1)

        manifest_path = find_manifest(run_dir)
        if not manifest_path:
            console.print("[red]x[/red] No manifest found in run directory")
            raise typer.Exit(1)

        manifest = Manifest.load(manifest_path)

        # Find model for specified pipeline
        output_entry = next(
            (o for o in manifest.outputs if o.pipeline == pipeline), None
        )
        if not output_entry or not output_entry.model_sbml:
            console.print(f"[red]x[/red] No model found for pipeline: {pipeline}")
            raise typer.Exit(1)

        model_path = Path(output_entry.model_sbml)
        if not model_path.is_absolute():
            model_path = run_dir / model_path

        # Find MEMOTE results
        if output_entry.memote_json:
            memote_path = Path(output_entry.memote_json)
            if not memote_path.is_absolute():
                memote_path = run_dir / memote_path
    else:
        console.print("[red]x[/red] Must specify either --run or --model")
        raise typer.Exit(1)

    if not model_path.exists():
        console.print(f"[red]x[/red] Model file not found: {model_path}")
        raise typer.Exit(1)

    console.print(Panel(
        f"[bold]Model:[/bold] {model_path}\n"
        f"[bold]Goal:[/bold] {goal}\n"
        f"[bold]Budget:[/bold] {budget} changes\n"
        f"[bold]MEMOTE:[/bold] {memote_path or 'Not available'}",
        title="Agent Proposal (Legacy)",
        border_style="blue",
    ))

    # Check LLM availability
    llm_path = llm_model or config.llm_model_path
    if not llm_path:
        console.print("[yellow]Warning:[/yellow] No LLM model configured.")
        console.print("Set LOCALGEM_LLM_MODEL_PATH or use --llm-model")
        console.print("Falling back to rule-based proposals...")
        use_llm = False
    elif not llm_path.exists():
        console.print(f"[yellow]Warning:[/yellow] LLM model not found: {llm_path}")
        console.print("Falling back to rule-based proposals...")
        use_llm = False
    else:
        use_llm = True

    # Create proposer
    proposer = PatchProposer(
        use_llm=use_llm,
        llm_model_path=llm_path if use_llm else None,
        context_size=config.llm_context_size,
        max_tokens=config.llm_max_tokens,
    )

    # Generate proposals
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Analyzing model and generating proposals...", total=None)

        try:
            patch = proposer.propose(
                model_path=model_path,
                goal=goal,
                budget=budget,
                memote_path=memote_path,
            )
        except Exception as e:
            progress.update(task, description="[red]x[/red] Failed")
            console.print(f"\n[red]Error:[/red] {e}")
            raise typer.Exit(1)

        progress.update(task, description="[green]v[/green] Proposals generated")

    # Display results
    if not patch.changes:
        console.print("\n[yellow]No changes proposed.[/yellow]")
        console.print("The agent could not identify safe modifications for the given goal.")
        console.print(f"\n[dim]Uncertainty: {patch.uncertainty.overall:.0%}[/dim]")
        if patch.uncertainty.notes:
            console.print(f"[dim]Notes: {patch.uncertainty.notes}[/dim]")
        return

    console.print(f"\n[bold]Proposed {len(patch.changes)} change(s):[/bold]")
    for i, change in enumerate(patch.changes, 1):
        console.print(f"\n  {i}. [cyan]{change.op}[/cyan]")
        console.print(f"     {change.justification}")

    console.print(f"\n[bold]Uncertainty:[/bold] {patch.uncertainty.overall:.0%}")
    if patch.uncertainty.notes:
        console.print(f"[dim]{patch.uncertainty.notes}[/dim]")

    # Save patch file
    if not dry_run:
        if output:
            patch_path = output
        elif run_dir:
            patches_dir = run_dir / "patches"
            patches_dir.mkdir(parents=True, exist_ok=True)
            patch_path = patches_dir / f"{pipeline}_patch.json"
        else:
            patch_path = model_path.parent / "patch.json"

        patch_json = patch.model_dump_json(indent=2)
        patch_path.write_text(patch_json)
        console.print(f"\n[green]v[/green] Patch saved to: {patch_path}")

        console.print("\n[dim]Next steps:[/dim]")
        console.print(f"  1. Review: localgem patch show {patch_path}")
        console.print(f"  2. Validate: localgem patch validate --model {model_path} --patch {patch_path}")
        console.print(f"  3. Apply: localgem patch apply --model {model_path} --patch {patch_path} --out <output>")


@app.command()
def fix(
    model: Annotated[
        Path,
        typer.Argument(
            help="Path to model file (SBML)",
            exists=True,
        ),
    ],
    family: Annotated[
        str,
        typer.Option(
            "--family",
            "-f",
            help="Patch family: exchange_bounds, formula_charge, gpr_repair, or 'all'",
        ),
    ] = "all",
    medium: Annotated[
        str,
        typer.Option(
            "--medium",
            help="Target medium for exchange bounds (M9, LB)",
        ),
    ] = "M9",
    output: Annotated[
        Path | None,
        typer.Option(
            "--out",
            "-o",
            help="Output path for patch file (JSON)",
        ),
    ] = None,
    report: Annotated[
        Path | None,
        typer.Option(
            "--report",
            help="Output path for evaluation report (JSON) - legacy format",
        ),
    ] = None,
    record: Annotated[
        Path | None,
        typer.Option(
            "--record",
            help="Output path for standardized evaluation record (publication-quality JSON)",
        ),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run",
            help="Show evaluation without writing files",
        ),
    ] = False,
) -> None:
    """Generate evaluated patch proposals using constrained families.

    This command generates publication-quality patch proposals with:
    - Pre/post model checksums
    - All metric deltas (FBA, MEMOTE, formula/charge coverage)
    - Safety check validation with severity levels
    - Reference data provenance (for reproducibility)
    - Runtime information

    [bold]Patch Families:[/bold]
        exchange_bounds  - Adjust exchange bounds for medium (low risk)
        formula_charge   - Fix metabolite formulas and charges (low risk)
        gpr_repair       - Conservative GPR rule fixes (medium risk)

    [bold]Examples:[/bold]

        # Fix exchange bounds for M9 medium
        localgem agent fix model.xml --family exchange_bounds --medium M9

        # Run all patch families with standardized record output
        localgem agent fix model.xml --family all --record eval_record.json

        # Generate both legacy report and standardized record
        localgem agent fix model.xml --report legacy.json --record record.json
    """
    console.print(Panel(
        f"[bold]Model:[/bold] {model}\n"
        f"[bold]Family:[/bold] {family}\n"
        f"[bold]Medium:[/bold] {medium}",
        title="Constrained Patch Proposal",
        border_style="green",
    ))

    proposer = ConstrainedProposer(run_memote=False)

    # Generate proposals
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Analyzing model...", total=None)

        try:
            if family == "all":
                results = proposer.propose_all_families(
                    model,
                    medium=medium,
                )
            else:
                try:
                    family_enum = PatchFamily(family)
                except ValueError:
                    console.print(f"[red]x[/red] Unknown family: {family}")
                    console.print(f"Valid families: {', '.join(f.value for f in PatchFamily)}")
                    raise typer.Exit(1)

                result = proposer.propose(
                    model,
                    family_enum,
                    medium=medium,
                )
                results = [result]

        except Exception as e:
            progress.update(task, description="[red]x[/red] Failed")
            console.print(f"\n[red]Error:[/red] {e}")
            raise typer.Exit(1)

        progress.update(task, description="[green]v[/green] Analysis complete")

    # Display results
    console.print()
    _display_results(results)

    # Save outputs
    if not dry_run:
        # Save accepted patches
        accepted = [r for r in results if r.accepted and r.patch.changes]
        if accepted and output:
            # Combine accepted patches
            all_changes = []
            for r in accepted:
                all_changes.extend(r.patch.changes)

            if all_changes:
                combined_patch = accepted[0].patch.model_copy()
                combined_patch.changes = all_changes
                combined_patch.intent.goal = "Combined fixes from multiple families"

                patch_json = combined_patch.model_dump_json(indent=2)
                output.write_text(patch_json)
                console.print(f"\n[green]v[/green] Patch saved to: {output}")

        # Save legacy evaluation report
        if report:
            report_data = {
                "model": str(model),
                "medium": medium,
                "results": [r.to_dict() for r in results],
                "summary": {
                    "total_families": len(results),
                    "accepted": sum(1 for r in results if r.accepted),
                    "rejected": sum(1 for r in results if not r.accepted),
                    "total_changes": sum(len(r.patch.changes) for r in results if r.accepted),
                },
            }
            report.write_text(json.dumps(report_data, indent=2))
            console.print(f"[green]v[/green] Legacy report saved to: {report}")

        # Save standardized evaluation records (publication-quality)
        if record:
            _save_evaluation_records(proposer, model, family, medium, record, console)


def _display_results(results: list[ProposalResult]) -> None:
    """Display proposal results with metrics."""
    for result in results:
        spec = PATCH_FAMILY_SPECS[result.family]

        # Header
        status = "[green]ACCEPTED[/green]" if result.accepted else "[red]REJECTED[/red]"
        console.print(f"[bold]{result.family.value}[/bold] - {status}")
        console.print(f"  {spec.description}")
        console.print()

        # Changes
        if result.patch.changes:
            console.print(f"  [bold]Proposed changes:[/bold] {len(result.patch.changes)}")
            for change in result.patch.changes[:3]:  # Show first 3
                console.print(f"    - {change.op}: {change.reaction_id or change.metabolite_id}")
            if len(result.patch.changes) > 3:
                console.print(f"    ... and {len(result.patch.changes) - 3} more")
        else:
            console.print("  [dim]No changes needed[/dim]")
        console.print()

        # Metrics
        eval_result = result.evaluation
        console.print("  [bold]Metrics:[/bold]")

        # FBA delta
        if eval_result.delta.fba_objective_delta is not None:
            direction = "+" if eval_result.delta.fba_objective_delta > 0 else ""
            color = "green" if eval_result.delta.fba_improved else "yellow"
            console.print(
                f"    FBA objective: {eval_result.pre_metrics.fba_objective:.4f} -> "
                f"{eval_result.post_metrics.fba_objective:.4f} "
                f"([{color}]{direction}{eval_result.delta.fba_objective_delta:.4f}[/{color}])"
            )

        # GPR coverage delta
        if eval_result.delta.gpr_coverage_delta != 0:
            direction = "+" if eval_result.delta.gpr_coverage_delta > 0 else ""
            color = "green" if eval_result.delta.gpr_coverage_delta > 0 else "yellow"
            console.print(
                f"    GPR coverage: {eval_result.pre_metrics.gpr_coverage:.1%} -> "
                f"{eval_result.post_metrics.gpr_coverage:.1%} "
                f"([{color}]{direction}{eval_result.delta.gpr_coverage_delta:.1%}[/{color}])"
            )

        console.print()

        # Safety checks
        console.print("  [bold]Safety checks:[/bold]")
        for check in eval_result.safety_checks:
            status_icon = "[green]v[/green]" if check.passed else "[red]x[/red]"
            console.print(f"    {status_icon} {check.name}: {check.message}")

        console.print()

        # Summary
        console.print(f"  [bold]Verdict:[/bold] {eval_result.summary.split(chr(10))[0]}")
        console.print()
        console.print("-" * 60)
        console.print()


def _save_evaluation_records(
    proposer: ConstrainedProposer,
    model_path: Path,
    family: str,
    medium: str,
    record_path: Path,
    console: Console,
) -> None:
    """Generate and save standardized evaluation records.

    This function produces publication-quality JSON records with:
    - Pre/post model checksums
    - All metric deltas (FBA, MEMOTE, formula/charge coverage)
    - Safety check results with severity levels
    - Reference data provenance
    - Runtime information
    """

    console.print("\n[bold]Generating standardized evaluation records...[/bold]")

    try:
        if family == "all":
            # Generate records for all families
            records = proposer.propose_all_with_records(model_path, medium=medium)

            # Save combined records
            records_data = {
                "record_version": "1.0",
                "model_path": str(model_path),
                "medium": medium,
                "families_evaluated": len(records),
                "records": [r.model_dump() for r in records],
                "summary": {
                    "accepted": sum(1 for r in records if r.accepted),
                    "rejected": sum(1 for r in records if not r.accepted),
                    "total_operations": sum(r.operation_count for r in records if r.accepted),
                    "total_runtime_seconds": sum(r.runtime_seconds for r in records),
                },
            }
            record_path.write_text(json.dumps(records_data, indent=2))
            console.print(f"[green]v[/green] Evaluation records saved to: {record_path}")

            # Display summary
            _display_record_summary(records, console)

        else:
            # Generate record for single family
            try:
                family_enum = PatchFamily(family)
            except ValueError:
                console.print(f"[red]x[/red] Unknown family: {family}")
                return

            record = proposer.propose_with_record(model_path, family_enum, medium=medium)
            record.save_json(record_path)
            console.print(f"[green]v[/green] Evaluation record saved to: {record_path}")

            # Display summary
            _display_record_summary([record], console)

    except Exception as e:
        console.print(f"[red]x[/red] Failed to generate evaluation records: {e}")


def _display_record_summary(records: list, console: Console) -> None:
    """Display summary of evaluation records."""

    console.print("\n[bold]Evaluation Record Summary[/bold]")

    table = Table(show_header=True, header_style="bold")
    table.add_column("Family")
    table.add_column("Status")
    table.add_column("Operations")
    table.add_column("Δ Objective")
    table.add_column("Δ Formula%")
    table.add_column("Runtime")

    for record in records:
        status = "[green]ACCEPTED[/green]" if record.accepted else "[red]REJECTED[/red]"

        # Format deltas
        delta_obj = (
            f"{record.deltas.delta_objective:+.4f}"
            if record.deltas.delta_objective is not None
            else "-"
        )
        delta_formula = (
            f"{record.deltas.delta_formula_coverage:+.1%}"
            if record.deltas.delta_formula_coverage != 0
            else "-"
        )

        table.add_row(
            record.patch_family,
            status,
            str(record.operation_count),
            delta_obj,
            delta_formula,
            f"{record.runtime_seconds:.2f}s",
        )

    console.print(table)

    # Show checksums for reproducibility
    if records:
        console.print(f"\n[dim]Pre-checksum: {records[0].pre_state.checksum[:16]}...[/dim]")
        if records[0].reference_data:
            console.print(
                f"[dim]Reference data: {records[0].reference_data.source} "
                f"v{records[0].reference_data.version}[/dim]"
            )


@app.command()
def families(
    include_experimental: Annotated[
        bool,
        typer.Option(
            "--include-experimental",
            help="Show experimental families (not recommended for publication)",
        ),
    ] = False,
) -> None:
    """List available patch families with descriptions."""
    from localgem.agent.patch_families import EXPERIMENTAL_FAMILIES, PRODUCTION_FAMILIES

    console.print("[bold]Available Patch Families[/bold]")
    console.print()
    console.print("The agent supports constrained patch families with known semantics")
    console.print("and measurable outcomes. Use `localgem agent fix` to apply them.")
    console.print()

    table = Table(show_header=True, header_style="bold")
    table.add_column("Family")
    table.add_column("Status")
    table.add_column("Risk")
    table.add_column("Max Changes")
    table.add_column("Description")

    # Production families
    for family in PRODUCTION_FAMILIES:
        spec = PATCH_FAMILY_SPECS[family]
        risk_color = {
            "low": "green",
            "medium": "yellow",
            "high": "red",
        }.get(spec.risk_level, "white")

        table.add_row(
            family.value,
            "[green]Production[/green]",
            f"[{risk_color}]{spec.risk_level}[/{risk_color}]",
            str(spec.max_changes_per_proposal),
            spec.description,
        )

    # Experimental families (if requested)
    if include_experimental:
        for family in EXPERIMENTAL_FAMILIES:
            spec = PATCH_FAMILY_SPECS[family]
            risk_color = {
                "low": "green",
                "medium": "yellow",
                "high": "red",
            }.get(spec.risk_level, "white")

            table.add_row(
                family.value,
                "[yellow]Experimental[/yellow]",
                f"[{risk_color}]{spec.risk_level}[/{risk_color}]",
                str(spec.max_changes_per_proposal),
                spec.description,
            )

    console.print(table)
    console.print()

    if not include_experimental:
        console.print("[dim]Use --include-experimental to see experimental families.[/dim]")
        console.print()

    console.print("[bold]Production families[/bold] are suitable for publication:")
    console.print("  - Clear semantics and provenance")
    console.print("  - Low risk (annotation cleanup, boundary conditions)")
    console.print("  - Reference data versioned and checksummed")
    console.print()
    console.print("[bold yellow]Experimental families[/bold yellow] require additional validation:")
    console.print("  - May be criticized as 'inventing biology' without evidence")
    console.print("  - Require annotation/orthology evidence for each change")
    console.print("  - Not included in default 'all' family runs")
    console.print()
    console.print("[dim]Example: localgem agent fix model.xml --family exchange_bounds[/dim]")


@app.command()
def status() -> None:
    """Show agent status and LLM availability."""
    config = get_config()

    console.print("[bold]Agent Status[/bold]")
    console.print()

    # Constrained proposer (always available)
    console.print("[green]v[/green] Constrained Proposer: Available")
    console.print(f"  Patch families: {len(get_available_families())}")
    for family in get_available_families():
        spec = PATCH_FAMILY_SPECS[family]
        console.print(f"    - {family.value} ({spec.risk_level} risk)")
    console.print()

    # LLM configuration
    llm_path = config.llm_model_path
    if llm_path:
        if llm_path.exists():
            size_mb = llm_path.stat().st_size / (1024 * 1024)
            console.print(f"[green]v[/green] LLM Model: {llm_path}")
            console.print(f"  Size: {size_mb:.1f} MB")
            console.print(f"  Context: {config.llm_context_size} tokens")
            console.print(f"  Max tokens: {config.llm_max_tokens}")
        else:
            console.print(f"[red]x[/red] LLM Model not found: {llm_path}")
    else:
        console.print("[yellow]![/yellow] LLM Model: Not configured")
        console.print("  Set LOCALGEM_LLM_MODEL_PATH environment variable")
        console.print("  or use --llm-model when running agent commands")

    console.print()
    console.print("[dim]Use `localgem agent fix` for evaluated proposals (no LLM required)[/dim]")
    console.print("[dim]Use `localgem agent propose` for LLM-based proposals[/dim]")


@app.command()
def models() -> None:
    """List recommended LLM models for the agent."""
    console.print("[bold]Recommended LLM Models[/bold]")
    console.print()
    console.print("The agent works best with instruction-tuned models in GGUF format.")
    console.print("Recommended models (in order of quality/size tradeoff):")
    console.print()

    models_info = [
        ("Mistral 7B Instruct", "~4GB", "Good balance of quality and speed"),
        ("Llama 3.2 8B", "~5GB", "Strong reasoning, good for complex fixes"),
        ("Phi-3 Mini", "~2GB", "Smaller, faster, still capable"),
        ("Qwen2 7B", "~4GB", "Good multilingual support"),
    ]

    for name, size, desc in models_info:
        console.print(f"  - [cyan]{name}[/cyan] ({size})")
        console.print(f"    {desc}")
        console.print()

    console.print("[dim]Download GGUF models from https://huggingface.co/[/dim]")
    console.print("[dim]Use Q4_K_M or Q5_K_M quantization for best results.[/dim]")
