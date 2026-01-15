"""FASTA validation command."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()


def app(
    proteins: Annotated[
        Path,
        typer.Argument(
            help="Protein FASTA file to validate",
            exists=True,
            readable=True,
        ),
    ],
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help="Fail on any validation warnings",
        ),
    ] = False,
) -> None:
    """Validate a protein FASTA file for LocalGEM compatibility.

    Checks for:
    - Valid FASTA format
    - Unique sequence IDs
    - Stable identifier patterns (locus tags, RefSeq IDs)
    - Illegal characters
    - Header format consistency

    [bold]Examples:[/bold]

        localgem validate-fasta proteome.faa
        localgem validate-fasta proteome.faa --strict
    """
    console.print(f"[bold]Validating:[/bold] {proteins}")
    console.print()

    errors: list[str] = []
    warnings: list[str] = []

    # Parse FASTA
    sequences: list[tuple[str, str, str]] = []  # (full_header, seq_id, sequence)
    current_header = ""
    current_seq = ""
    line_num = 0

    try:
        with open(proteins) as f:
            for line in f:
                line_num += 1
                line = line.rstrip("\n\r")

                if line.startswith(">"):
                    # Save previous sequence
                    if current_header:
                        seq_id = _extract_id(current_header)
                        sequences.append((current_header, seq_id, current_seq))

                    current_header = line[1:]  # Remove >
                    current_seq = ""

                    if not current_header.strip():
                        errors.append(f"Line {line_num}: Empty header")
                elif current_header:
                    # Sequence line
                    current_seq += line.upper()
                elif line.strip():
                    errors.append(f"Line {line_num}: Sequence data before header")

            # Save last sequence
            if current_header:
                seq_id = _extract_id(current_header)
                sequences.append((current_header, seq_id, current_seq))

    except Exception as e:
        console.print(f"[red]✗[/red] Failed to read file: {e}")
        raise typer.Exit(1)

    num_sequences = len(sequences)
    console.print(f"[bold]Sequences:[/bold] {num_sequences}")

    if num_sequences == 0:
        errors.append("No sequences found in file")

    # Check for duplicate IDs
    seq_ids = [s[1] for s in sequences]
    id_counts = Counter(seq_ids)
    duplicates = {k: v for k, v in id_counts.items() if v > 1}

    if duplicates:
        for dup_id, count in list(duplicates.items())[:5]:
            errors.append(f"Duplicate ID '{dup_id}' appears {count} times")
        if len(duplicates) > 5:
            errors.append(f"... and {len(duplicates) - 5} more duplicate IDs")

    # Check ID patterns
    id_patterns = _analyze_id_patterns(seq_ids)

    # Check for illegal characters in sequences
    # Standard 20 AA + U (selenocysteine) + O (pyrrolysine) + X (unknown) + * (stop) + - (gap)
    protein_alphabet = set("ACDEFGHIKLMNOPQRSTUVWYX*-")
    illegal_chars: dict[str, set[str]] = {}

    for header, seq_id, seq in sequences:
        bad_chars = set(seq) - protein_alphabet
        if bad_chars:
            if seq_id not in illegal_chars:
                illegal_chars[seq_id] = set()
            illegal_chars[seq_id].update(bad_chars)

    if illegal_chars:
        for seq_id, chars in list(illegal_chars.items())[:3]:
            warnings.append(f"Sequence '{seq_id}' contains non-standard characters: {chars}")
        if len(illegal_chars) > 3:
            warnings.append(f"... and {len(illegal_chars) - 3} more sequences with illegal characters")

    # Check for very short sequences
    short_seqs = [s for s in sequences if len(s[2]) < 30]
    if short_seqs:
        warnings.append(f"{len(short_seqs)} sequences shorter than 30 amino acids")

    # Check header whitespace issues
    whitespace_issues = 0
    for header, _, _ in sequences:
        if "  " in header or header != header.strip():
            whitespace_issues += 1
    if whitespace_issues:
        warnings.append(f"{whitespace_issues} headers with whitespace issues")

    # Display results
    console.print()

    # ID pattern analysis
    table = Table(title="ID Pattern Analysis")
    table.add_column("Pattern", style="cyan")
    table.add_column("Count", justify="right")
    table.add_column("Example")

    for pattern, count, example in id_patterns:
        table.add_row(pattern, str(count), example[:40] if example else "-")

    console.print(table)
    console.print()

    # Sequence statistics
    if sequences:
        lengths = [len(s[2]) for s in sequences]
        console.print("[bold]Sequence lengths:[/bold]")
        console.print(f"  Min: {min(lengths)} aa")
        console.print(f"  Max: {max(lengths)} aa")
        console.print(f"  Mean: {sum(lengths) / len(lengths):.1f} aa")
        console.print()

    # Errors and warnings
    if errors:
        console.print(Panel(
            "\n".join(f"• {e}" for e in errors),
            title="[red]Errors[/red]",
            border_style="red",
        ))

    if warnings:
        console.print(Panel(
            "\n".join(f"• {w}" for w in warnings),
            title="[yellow]Warnings[/yellow]",
            border_style="yellow",
        ))

    # Final verdict
    console.print()
    if errors:
        console.print("[red]✗ FAILED[/red] - File has validation errors")
        raise typer.Exit(1)
    elif warnings and strict:
        console.print("[yellow]✗ FAILED[/yellow] - Warnings treated as errors in strict mode")
        raise typer.Exit(1)
    elif warnings:
        console.print("[yellow]⚠ PASSED with warnings[/yellow]")
        console.print("[dim]Use --strict to treat warnings as errors[/dim]")
    else:
        console.print("[green]✓ PASSED[/green] - File is valid for LocalGEM")

    # Recommendations
    if id_patterns and id_patterns[0][0] not in ("RefSeq (WP_)", "Locus tag", "UniProt"):
        console.print()
        console.print("[dim]Recommendation: For best GPR traceability, use protein FASTAs")
        console.print("from Prodigal, Prokka, or RefSeq with stable locus tags.[/dim]")


def _extract_id(header: str) -> str:
    """Extract sequence ID from FASTA header.

    Handles common formats:
    - RefSeq: WP_003156543.1 description
    - UniProt: sp|P12345|NAME_SPECIES
    - Prokka: PROKKA_00001 description
    - Prodigal: >gene_1 # start # end # strand # ...
    """
    # Split on first whitespace
    parts = header.split(None, 1)
    if not parts:
        return ""

    first_part = parts[0]

    # Handle UniProt format
    if "|" in first_part:
        uparts = first_part.split("|")
        if len(uparts) >= 2:
            return uparts[1]

    return first_part


def _analyze_id_patterns(seq_ids: list[str]) -> list[tuple[str, int, str]]:
    """Analyze ID patterns in the sequence list."""
    patterns: dict[str, tuple[int, str]] = {}

    pattern_regexes = [
        ("RefSeq (WP_)", r"^WP_\d+\.\d+$"),
        ("RefSeq (NP_)", r"^NP_\d+\.\d+$"),
        ("RefSeq (YP_)", r"^YP_\d+\.\d+$"),
        ("UniProt", r"^[A-Z]\d[A-Z0-9]{3}\d$"),
        ("Locus tag", r"^[A-Za-z]{2,6}_\d{4,6}$"),
        ("Prokka", r"^PROKKA_\d+$"),
        ("Prodigal", r"^.+_\d+$"),
        ("Numeric", r"^\d+$"),
        ("Other", r".*"),
    ]

    for seq_id in seq_ids:
        matched = False
        for name, regex in pattern_regexes:
            if re.match(regex, seq_id):
                if name not in patterns:
                    patterns[name] = (0, seq_id)
                patterns[name] = (patterns[name][0] + 1, patterns[name][1])
                matched = True
                break

    # Sort by count descending
    result = [(name, count, example) for name, (count, example) in patterns.items()]
    result.sort(key=lambda x: -x[1])

    return result
