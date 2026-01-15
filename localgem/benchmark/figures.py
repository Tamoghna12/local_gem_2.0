"""Figure generation from evaluation records for publication.

This module generates publication-quality figures from benchmark
experiment results and evaluation records. Designed for methods
papers following standards from:
- MEMOTE (Lieven et al., 2020)
- Nature Methods / Nature Biotechnology

Figures include:
1. Distribution of ΔMEMOTE scores (pre vs post)
2. Δobjective (FBA) under fixed medium (boxplots/scatter)
3. Patch acceptance rate by family
4. Runtime overhead analysis
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Note: matplotlib/seaborn are optional dependencies
# Figures can also be exported as CSV/JSON for external plotting


@dataclass
class FigureData:
    """Data structure for a single figure."""

    title: str
    figure_type: str  # "boxplot", "scatter", "bar", "histogram"
    x_label: str
    y_label: str
    data: dict[str, list[float | None]]
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Export as dictionary for JSON serialization."""
        return {
            "title": self.title,
            "figure_type": self.figure_type,
            "x_label": self.x_label,
            "y_label": self.y_label,
            "data": self.data,
            "metadata": self.metadata,
        }

    def to_csv_data(self) -> list[dict[str, Any]]:
        """Export as flat list for CSV."""
        rows = []
        # Transpose data for CSV
        keys = list(self.data.keys())
        if not keys:
            return rows

        max_len = max(len(v) for v in self.data.values())
        for i in range(max_len):
            row = {"index": i}
            for key in keys:
                values = self.data[key]
                row[key] = values[i] if i < len(values) else None
            rows.append(row)
        return rows


@dataclass
class PublicationFigures:
    """Collection of figures for publication.

    Contains all data needed to generate publication figures,
    exportable to JSON/CSV for plotting in R, Python, or other tools.
    """

    # Core comparison figures
    delta_memote_distribution: FigureData | None = None
    delta_objective_by_model: FigureData | None = None
    acceptance_rate_by_family: FigureData | None = None
    runtime_by_family: FigureData | None = None

    # Detailed metric figures
    formula_coverage_delta: FigureData | None = None
    gpr_coverage_delta: FigureData | None = None
    operations_by_family: FigureData | None = None

    # Summary statistics
    summary_stats: dict[str, Any] = field(default_factory=dict)

    def save_all(self, output_dir: Path, prefix: str = "fig") -> list[Path]:
        """Save all figures as JSON for external plotting."""
        output_dir.mkdir(parents=True, exist_ok=True)
        saved_paths = []

        figures = [
            ("delta_memote", self.delta_memote_distribution),
            ("delta_objective", self.delta_objective_by_model),
            ("acceptance_rate", self.acceptance_rate_by_family),
            ("runtime", self.runtime_by_family),
            ("formula_coverage", self.formula_coverage_delta),
            ("gpr_coverage", self.gpr_coverage_delta),
            ("operations", self.operations_by_family),
        ]

        for name, fig_data in figures:
            if fig_data:
                path = output_dir / f"{prefix}_{name}.json"
                path.write_text(json.dumps(fig_data.to_dict(), indent=2))
                saved_paths.append(path)

        # Save summary stats
        stats_path = output_dir / f"{prefix}_summary_stats.json"
        stats_path.write_text(json.dumps(self.summary_stats, indent=2))
        saved_paths.append(stats_path)

        return saved_paths


def generate_figures_from_experiments(
    experiment_results: list[dict[str, Any]],
) -> PublicationFigures:
    """Generate publication figures from experiment results.

    Args:
        experiment_results: List of ExperimentResult.to_dict() outputs

    Returns:
        PublicationFigures with all data for plotting
    """
    figures = PublicationFigures()

    # Extract data series
    organisms = []
    pipelines = []
    baseline_fba = []
    agent_fba = []
    delta_fba = []
    baseline_memote = []
    agent_memote = []
    delta_memote = []
    baseline_formula_cov = []
    agent_formula_cov = []
    delta_formula_cov = []
    baseline_gpr_cov = []
    agent_gpr_cov = []
    delta_gpr_cov = []
    total_operations = []
    runtimes = []

    # Track by family
    family_acceptance: dict[str, dict[str, int]] = {}  # family -> {accepted, rejected}
    family_operations: dict[str, list[int]] = {}
    family_runtime: dict[str, list[float]] = {}

    for result in experiment_results:
        organisms.append(result.get("organism_name", "unknown"))
        pipelines.append(result.get("pipeline", "unknown"))

        baseline = result.get("baseline", {})
        agent = result.get("agent", {})
        deltas = result.get("deltas", {})
        patches = result.get("patches", {})
        runtime = result.get("runtime", {})

        # FBA
        baseline_fba.append(baseline.get("fba_objective"))
        agent_fba.append(agent.get("fba_objective"))
        delta_fba.append(deltas.get("delta_fba_objective"))

        # MEMOTE
        baseline_memote.append(baseline.get("memote_total"))
        agent_memote.append(agent.get("memote_total"))
        delta_memote.append(deltas.get("delta_memote_total"))

        # Formula coverage
        baseline_formula_cov.append(baseline.get("formula_coverage"))
        agent_formula_cov.append(agent.get("formula_coverage"))
        delta_formula_cov.append(deltas.get("delta_formula_coverage"))

        # GPR coverage
        baseline_gpr_cov.append(baseline.get("gpr_coverage"))
        agent_gpr_cov.append(agent.get("gpr_coverage"))
        delta_gpr_cov.append(deltas.get("delta_gpr_coverage"))

        # Operations
        total_operations.append(patches.get("total_operations", 0))
        runtimes.append(runtime.get("total_seconds", 0))

        # Track family-level stats
        for family in patches.get("accepted_families", []):
            if family not in family_acceptance:
                family_acceptance[family] = {"accepted": 0, "rejected": 0}
            family_acceptance[family]["accepted"] += 1

            ops = patches.get("operations_by_family", {}).get(family, 0)
            if family not in family_operations:
                family_operations[family] = []
            family_operations[family].append(ops)

        for family in patches.get("rejected_families", []):
            # Handle error strings like "family:error:message"
            clean_family = family.split(":")[0] if ":" in family else family
            if clean_family not in family_acceptance:
                family_acceptance[clean_family] = {"accepted": 0, "rejected": 0}
            family_acceptance[clean_family]["rejected"] += 1

    # =========================================================================
    # Figure 1: ΔMEMOTE Distribution
    # =========================================================================
    valid_delta_memote = [d for d in delta_memote if d is not None]
    if valid_delta_memote:
        figures.delta_memote_distribution = FigureData(
            title="Distribution of ΔMEMOTE Score (Agent - Baseline)",
            figure_type="histogram",
            x_label="ΔMEMOTE Score",
            y_label="Count",
            data={
                "delta_memote": valid_delta_memote,
                "baseline_memote": [m for m in baseline_memote if m is not None],
                "agent_memote": [m for m in agent_memote if m is not None],
            },
            metadata={
                "n": len(valid_delta_memote),
                "mean": sum(valid_delta_memote) / len(valid_delta_memote) if valid_delta_memote else 0,
                "positive_count": sum(1 for d in valid_delta_memote if d > 0),
                "negative_count": sum(1 for d in valid_delta_memote if d < 0),
                "zero_count": sum(1 for d in valid_delta_memote if d == 0),
            },
        )

    # =========================================================================
    # Figure 2: ΔFBA Objective by Model (paired scatter/boxplot)
    # =========================================================================
    valid_pairs = [
        (organisms[i], baseline_fba[i], agent_fba[i], delta_fba[i])
        for i in range(len(organisms))
        if baseline_fba[i] is not None and agent_fba[i] is not None
    ]
    if valid_pairs:
        figures.delta_objective_by_model = FigureData(
            title="FBA Objective: Baseline vs Agent",
            figure_type="paired_scatter",
            x_label="Baseline FBA Objective",
            y_label="Agent FBA Objective",
            data={
                "organism": [p[0] for p in valid_pairs],
                "baseline": [p[1] for p in valid_pairs],
                "agent": [p[2] for p in valid_pairs],
                "delta": [p[3] for p in valid_pairs],
            },
            metadata={
                "n": len(valid_pairs),
                "improved_count": sum(1 for p in valid_pairs if p[3] and p[3] > 0),
                "degraded_count": sum(1 for p in valid_pairs if p[3] and p[3] < 0),
                "growth_restored": sum(
                    1 for p in valid_pairs
                    if p[1] is not None and p[2] is not None
                    and p[1] < 1e-6 and p[2] > 1e-6
                ),
            },
        )

    # =========================================================================
    # Figure 3: Acceptance Rate by Family
    # =========================================================================
    if family_acceptance:
        families = list(family_acceptance.keys())
        accepted = [family_acceptance[f]["accepted"] for f in families]
        rejected = [family_acceptance[f]["rejected"] for f in families]
        total = [a + r for a, r in zip(accepted, rejected)]
        rates = [a / t if t > 0 else 0 for a, t in zip(accepted, total)]

        figures.acceptance_rate_by_family = FigureData(
            title="Patch Acceptance Rate by Family",
            figure_type="bar",
            x_label="Patch Family",
            y_label="Acceptance Rate",
            data={
                "family": families,
                "accepted": accepted,
                "rejected": rejected,
                "total": total,
                "acceptance_rate": rates,
            },
            metadata={
                "overall_acceptance_rate": sum(accepted) / sum(total) if sum(total) > 0 else 0,
            },
        )

    # =========================================================================
    # Figure 4: Runtime by Family
    # =========================================================================
    if runtimes:
        figures.runtime_by_family = FigureData(
            title="Runtime Distribution",
            figure_type="boxplot",
            x_label="Pipeline",
            y_label="Runtime (seconds)",
            data={
                "total_runtime": [r for r in runtimes if r is not None],
            },
            metadata={
                "mean_runtime": sum(r for r in runtimes if r) / len([r for r in runtimes if r]) if runtimes else 0,
                "n": len([r for r in runtimes if r]),
            },
        )

    # =========================================================================
    # Figure 5: Formula Coverage Delta
    # =========================================================================
    valid_formula_delta = [d for d in delta_formula_cov if d is not None]
    if valid_formula_delta:
        figures.formula_coverage_delta = FigureData(
            title="Formula Coverage Change",
            figure_type="histogram",
            x_label="Δ Formula Coverage",
            y_label="Count",
            data={
                "delta": valid_formula_delta,
                "baseline": [c for c in baseline_formula_cov if c is not None],
                "agent": [c for c in agent_formula_cov if c is not None],
            },
            metadata={
                "n": len(valid_formula_delta),
                "mean_delta": sum(valid_formula_delta) / len(valid_formula_delta) if valid_formula_delta else 0,
            },
        )

    # =========================================================================
    # Figure 6: GPR Coverage Delta
    # =========================================================================
    valid_gpr_delta = [d for d in delta_gpr_cov if d is not None]
    if valid_gpr_delta:
        figures.gpr_coverage_delta = FigureData(
            title="GPR Coverage Change",
            figure_type="histogram",
            x_label="Δ GPR Coverage",
            y_label="Count",
            data={
                "delta": valid_gpr_delta,
                "baseline": [c for c in baseline_gpr_cov if c is not None],
                "agent": [c for c in agent_gpr_cov if c is not None],
            },
            metadata={
                "n": len(valid_gpr_delta),
                "mean_delta": sum(valid_gpr_delta) / len(valid_gpr_delta) if valid_gpr_delta else 0,
            },
        )

    # =========================================================================
    # Figure 7: Operations by Family
    # =========================================================================
    if family_operations:
        figures.operations_by_family = FigureData(
            title="Operations Applied by Family",
            figure_type="boxplot",
            x_label="Patch Family",
            y_label="Operations Count",
            data={
                f: ops for f, ops in family_operations.items()
            },
            metadata={
                "total_operations": sum(total_operations),
                "mean_operations_per_model": sum(total_operations) / len(total_operations) if total_operations else 0,
            },
        )

    # =========================================================================
    # Summary Statistics
    # =========================================================================
    figures.summary_stats = {
        "n_experiments": len(experiment_results),
        "n_successful": sum(1 for r in experiment_results if r.get("success", False)),
        "pipelines": list(set(pipelines)),
        "families_tested": list(family_acceptance.keys()),
        "total_operations_applied": sum(total_operations),
        "mean_operations_per_model": sum(total_operations) / len(total_operations) if total_operations else 0,
        "fba": {
            "n_improved": sum(1 for d in delta_fba if d and d > 1e-6),
            "n_degraded": sum(1 for d in delta_fba if d and d < -1e-6),
            "n_unchanged": sum(1 for d in delta_fba if d is not None and abs(d) < 1e-6),
            "growth_restored_count": sum(
                1 for i in range(len(baseline_fba))
                if baseline_fba[i] is not None and agent_fba[i] is not None
                and baseline_fba[i] < 1e-6 and agent_fba[i] > 1e-6
            ),
        },
        "memote": {
            "n_improved": sum(1 for d in delta_memote if d and d > 0),
            "n_degraded": sum(1 for d in delta_memote if d and d < 0),
            "mean_delta": sum(d for d in delta_memote if d) / len([d for d in delta_memote if d]) if any(d for d in delta_memote if d) else 0,
        },
        "acceptance_rates": {
            f: family_acceptance[f]["accepted"] / (family_acceptance[f]["accepted"] + family_acceptance[f]["rejected"])
            if (family_acceptance[f]["accepted"] + family_acceptance[f]["rejected"]) > 0 else 0
            for f in family_acceptance
        },
    }

    return figures


def generate_figures_from_records(
    record_paths: list[Path],
) -> PublicationFigures:
    """Generate figures from EvaluationRecord JSON files.

    Args:
        record_paths: Paths to EvaluationRecord JSON files

    Returns:
        PublicationFigures with all data for plotting
    """
    from localgem.agent.evaluation_record import EvaluationRecord

    figures = PublicationFigures()

    # Load all records
    records = []
    for path in record_paths:
        try:
            record = EvaluationRecord.load_json(path)
            records.append(record)
        except Exception:
            pass

    if not records:
        return figures

    # Extract data
    families = []
    operations = []
    accepted = []
    runtimes = []
    delta_objective = []
    delta_formula = []
    delta_gpr = []
    pre_fba = []
    post_fba = []

    for record in records:
        families.append(record.patch_family)
        operations.append(record.operation_count)
        accepted.append(record.accepted)
        runtimes.append(record.runtime_seconds)
        delta_objective.append(record.deltas.delta_objective)
        delta_formula.append(record.deltas.delta_formula_coverage)
        delta_gpr.append(record.deltas.delta_gpr_coverage)
        pre_fba.append(record.pre_state.fba_objective)
        post_fba.append(record.post_state.fba_objective)

    # Track by family
    family_stats: dict[str, dict[str, Any]] = {}
    for i, family in enumerate(families):
        if family not in family_stats:
            family_stats[family] = {
                "accepted": 0,
                "rejected": 0,
                "operations": [],
                "runtimes": [],
            }
        if accepted[i]:
            family_stats[family]["accepted"] += 1
        else:
            family_stats[family]["rejected"] += 1
        family_stats[family]["operations"].append(operations[i])
        family_stats[family]["runtimes"].append(runtimes[i])

    # Acceptance rate figure
    if family_stats:
        family_names = list(family_stats.keys())
        rates = [
            fs["accepted"] / (fs["accepted"] + fs["rejected"])
            if (fs["accepted"] + fs["rejected"]) > 0 else 0
            for fs in family_stats.values()
        ]
        figures.acceptance_rate_by_family = FigureData(
            title="Patch Acceptance Rate by Family",
            figure_type="bar",
            x_label="Patch Family",
            y_label="Acceptance Rate",
            data={
                "family": family_names,
                "acceptance_rate": rates,
                "accepted_count": [fs["accepted"] for fs in family_stats.values()],
                "rejected_count": [fs["rejected"] for fs in family_stats.values()],
            },
        )

    # Operations by family
    if family_stats:
        figures.operations_by_family = FigureData(
            title="Operations per Family",
            figure_type="boxplot",
            x_label="Patch Family",
            y_label="Operations",
            data={f: fs["operations"] for f, fs in family_stats.items()},
        )

    # Runtime by family
    if family_stats:
        figures.runtime_by_family = FigureData(
            title="Runtime per Family",
            figure_type="boxplot",
            x_label="Patch Family",
            y_label="Runtime (seconds)",
            data={f: fs["runtimes"] for f, fs in family_stats.items()},
        )

    # Delta objective distribution
    valid_delta = [d for d in delta_objective if d is not None]
    if valid_delta:
        figures.delta_objective_by_model = FigureData(
            title="FBA Objective Change Distribution",
            figure_type="histogram",
            x_label="Δ FBA Objective",
            y_label="Count",
            data={"delta_objective": valid_delta},
            metadata={
                "n": len(valid_delta),
                "mean": sum(valid_delta) / len(valid_delta),
                "improved": sum(1 for d in valid_delta if d > 1e-6),
            },
        )

    # Summary
    figures.summary_stats = {
        "n_records": len(records),
        "n_accepted": sum(1 for a in accepted if a),
        "n_rejected": sum(1 for a in accepted if not a),
        "total_operations": sum(operations),
        "mean_runtime": sum(runtimes) / len(runtimes) if runtimes else 0,
        "families": list(family_stats.keys()),
    }

    return figures


def export_for_r(figures: PublicationFigures, output_dir: Path) -> Path:
    """Export figure data in R-friendly format (CSV files).

    Args:
        figures: PublicationFigures object
        output_dir: Output directory for CSV files

    Returns:
        Path to directory containing CSV files
    """
    import csv

    output_dir.mkdir(parents=True, exist_ok=True)

    # Export each figure's data as CSV
    figure_attrs = [
        "delta_memote_distribution",
        "delta_objective_by_model",
        "acceptance_rate_by_family",
        "runtime_by_family",
        "formula_coverage_delta",
        "gpr_coverage_delta",
        "operations_by_family",
    ]

    for attr_name in figure_attrs:
        fig_data = getattr(figures, attr_name, None)
        if fig_data:
            csv_path = output_dir / f"{attr_name}.csv"
            rows = fig_data.to_csv_data()
            if rows:
                with open(csv_path, "w", newline="") as f:
                    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
                    writer.writeheader()
                    writer.writerows(rows)

    return output_dir
