"""Output formatters for stochasticity audit results.

This module provides classes for generating different output formats:
- MarkdownReporter: Publication-quality markdown for supplementary materials
- CSVReporter: Tabular data for analysis
- JSONReporter: Structured data for programmatic access
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from localgem.audit.results import AuditResult


class MarkdownReporter:
    """Generate markdown reports for publication supplementary materials."""

    @staticmethod
    def generate(result: AuditResult) -> str:
        """Generate a comprehensive markdown report.

        Args:
            result: Complete audit results

        Returns:
            Markdown-formatted string
        """
        lines = [
            "# Stochasticity Audit Report",
            "",
            f"**Pipeline**: {result.pipeline}",
            f"**Input**: `{result.input_file}`",
            f"**Number of Runs**: {result.num_runs}",
            f"**Successful Runs**: {result.num_successful}",
            f"**Date**: {result.started_at}",
            "",
            "## Executive Summary",
            "",
        ]

        if result.is_deterministic:
            lines.append(
                "**DETERMINISTIC**: All runs produced identical models "
                "(same content hash)."
            )
        else:
            lines.extend([
                f"**NON-DETERMINISTIC**: {result.unique_hashes} unique models "
                f"produced from {result.num_successful} runs.",
                "",
                "This demonstrates hidden stochasticity in the reconstruction pipeline.",
            ])

        lines.extend([
            "",
            "## Reaction Set Analysis",
            "",
            "| Metric | Value |",
            "|--------|-------|",
            f"| Total unique reactions | {len(result.all_reactions)} |",
            f"| Core reactions (in ALL runs) | {len(result.core_reactions)} |",
            f"| Flickering reactions (in SOME runs) | {len(result.flickering_reactions)} |",
        ])

        if result.all_reactions:
            lines.append(f"| Flickering percentage | {result.flickering_percentage:.2f}% |")

        lines.append("")

        # Biological Impact Section
        lines.extend([
            "## Biological Impact Analysis",
            "",
            "This section determines if structural differences (reaction flickering) result in",
            "observable phenotypic differences (growth predictions).",
            "",
        ])

        if result.phenotype_impact:
            lines.extend([
                "### CRITICAL: Phenotypic Instability Detected",
                "",
                "**The stochasticity in this pipeline alters biological conclusions.**",
                "Growth predictions vary across runs for the following media:",
                "",
                "| Media | Variation |",
                "|-------|-----------|",
            ])
            for media in sorted(result.flickering_phenotypes):
                lines.append(f"| {media} | **Flickers** (Growth/No-Growth) |")
            lines.append("")
        elif result.unique_hashes > 1:
            lines.extend([
                "### Structural Variance is Biologically Neutral",
                "",
                "While the model structure varies (flickering reactions), these differences",
                "**did not** affect growth predictions on the tested media panel.",
                "The variation is likely in redundant pathways or isoenzymes.",
                "",
            ])
        else:
            lines.extend([
                "### No Biological Variance",
                "",
                "Since the models are deterministic, there is no phenotypic variance.",
                "",
            ])

        if result.flickering_reactions:
            lines.extend([
                "### Flickering Reactions",
                "",
                "These reactions appear in some but not all runs, indicating ",
                "non-deterministic selection by the upstream pipeline:",
                "",
                "```",
                *sorted(result.flickering_reactions),
                "```",
                "",
            ])

        lines.extend([
            "## Pairwise Similarity Statistics",
            "",
            "Jaccard similarity measures the overlap between reaction sets:",
            "",
            "| Statistic | Value |",
            "|-----------|-------|",
        ])

        if result.jaccard_mean is not None:
            lines.append(f"| Mean | {result.jaccard_mean:.6f} |")
        if result.jaccard_std is not None:
            lines.append(f"| Std Dev | {result.jaccard_std:.6f} |")
        if result.jaccard_ci95 is not None:
            low, high = result.jaccard_ci95
            lines.append(f"| 95% CI | [{low:.6f}, {high:.6f}] |")
        if result.jaccard_min is not None:
            lines.append(f"| Min | {result.jaccard_min:.6f} |")
        if result.jaccard_max is not None:
            lines.append(f"| Max | {result.jaccard_max:.6f} |")

        lines.extend([
            "",
            "## Interpretation",
            "",
        ])

        if result.jaccard_mean is not None:
            if result.jaccard_mean >= 0.999:
                lines.append("- Jaccard >= 0.999: **Excellent** reproducibility")
            elif result.jaccard_mean >= 0.99:
                lines.append("- Jaccard >= 0.99: **Good** reproducibility, minor variation")
            elif result.jaccard_mean >= 0.95:
                lines.append("- Jaccard >= 0.95: **Moderate** reproducibility, notable variation")
            else:
                lines.append("- Jaccard < 0.95: **Poor** reproducibility, significant variation")

        lines.extend([
            "",
            "## Hash Distribution",
            "",
            "| Content Hash | Count |",
            "|--------------|-------|",
        ])

        for hash_val, count in sorted(result.hash_counts.items(), key=lambda x: -x[1]):
            lines.append(f"| `{hash_val[:24]}...` | {count} |")

        lines.extend([
            "",
            "## Individual Run Details",
            "",
            "| Run | Reactions | Runtime | Hash |",
            "|-----|-----------|---------|------|",
        ])

        for run in result.runs:
            if run.success:
                hash_short = run.content_hash[:16] + "..." if run.content_hash else "N/A"
                lines.append(
                    f"| {run.run_id} | {run.reaction_count} | {run.runtime_seconds:.1f}s | `{hash_short}` |"
                )
            else:
                lines.append(f"| {run.run_id} | FAILED | - | - |")

        lines.extend([
            "",
            "---",
            "",
            "*Generated by LocalGEM stochasticity audit*",
        ])

        return "\n".join(lines)

    @staticmethod
    def save(result: AuditResult, path: Path) -> None:
        """Save markdown report to file."""
        path.write_text(MarkdownReporter.generate(result))


class CSVReporter:
    """Generate CSV summaries for paper tables."""

    @staticmethod
    def generate(result: AuditResult) -> str:
        """Generate CSV summary of individual runs.

        Args:
            result: Complete audit results

        Returns:
            CSV-formatted string
        """
        lines = [
            "run_id,success,reaction_count,metabolite_count,gene_count,content_hash,runtime_seconds"
        ]

        for run in result.runs:
            lines.append(
                f"{run.run_id},{run.success},{run.reaction_count},"
                f"{run.metabolite_count},{run.gene_count},"
                f"{run.content_hash or 'NA'},{run.runtime_seconds:.2f}"
            )

        return "\n".join(lines)

    @staticmethod
    def save(result: AuditResult, path: Path) -> None:
        """Save CSV summary to file."""
        path.write_text(CSVReporter.generate(result))


class JSONReporter:
    """Generate JSON output for programmatic access."""

    @staticmethod
    def generate(result: AuditResult, indent: int = 2) -> str:
        """Generate JSON representation of audit results.

        Args:
            result: Complete audit results
            indent: JSON indentation level

        Returns:
            JSON-formatted string
        """
        return json.dumps(result.to_dict(), indent=indent)

    @staticmethod
    def save(result: AuditResult, path: Path, indent: int = 2) -> None:
        """Save JSON results to file."""
        path.write_text(JSONReporter.generate(result, indent=indent))
