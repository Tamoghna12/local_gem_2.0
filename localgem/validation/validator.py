"""Structural overlap analysis for GEM reconstructions.

IMPORTANT: This module computes STRUCTURAL OVERLAP metrics, not biological
validation. Cross-species comparisons (e.g., Clostridium vs E. coli) measure
only reaction ID overlap and should NOT be interpreted as reconstruction
quality metrics.

For publication-grade validation, use:
1. Phenotype prediction (growth/no-growth on defined media) - see phenotype.py
2. MEMOTE scoring - see memote_runner.py
3. Same-organism reference comparisons only

Metrics computed:
- Reaction overlap (Jaccard similarity)
- Metabolite overlap
- Gene overlap (meaningful only for same-organism comparisons)
- Subsystem coverage (structural, not functional)

References:
- Machado D, et al. (2018). Fast automated reconstruction of genome-scale
  metabolic models for microbial species and communities. Nucleic Acids Res.
- Zimmermann J, et al. (2021). gapseq: informed prediction of bacterial
  metabolic pathways and reconstruction of accurate metabolic models.
  Genome Biol.
- Lieven C, et al. (2020). MEMOTE for standardized genome-scale metabolic
  model testing. Nat Biotechnol.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cobra
from cobra import Model

from localgem.compare.diff import compare_models
from localgem.core.logging import get_logger
from localgem.validation.reference import ReferenceModel

logger = get_logger(__name__)


@dataclass
class StructuralOverlapResult:
    """Results of structural overlap analysis between two models.

    WARNING: These metrics measure reaction ID overlap only. They are NOT
    a measure of biological accuracy unless comparing same-organism models.

    For cross-species comparisons, interpret as "sanity check" only.
    """

    # Model identifiers
    draft_model_id: str
    reference_model_id: str
    reference_organism: str

    # Comparison metadata
    is_same_organism: bool = False  # Critical for interpretation
    comparison_type: str = "cross_species"  # "same_organism" or "cross_species"

    # Timestamps
    analyzed_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    # Overlap metrics (Jaccard: intersection / union)
    reaction_jaccard: float = 0.0
    metabolite_jaccard: float = 0.0
    gene_jaccard: float = 0.0

    # Directional overlap (for reference, but use Jaccard for reporting)
    # These are NOT precision/recall - they're just overlap fractions
    reaction_overlap_of_reference: float = 0.0  # shared / reference
    reaction_overlap_of_draft: float = 0.0  # shared / draft

    metabolite_overlap_of_reference: float = 0.0
    metabolite_overlap_of_draft: float = 0.0

    gene_overlap_of_reference: float = 0.0
    gene_overlap_of_draft: float = 0.0

    # Absolute counts
    draft_reactions: int = 0
    reference_reactions: int = 0
    shared_reactions: int = 0

    draft_metabolites: int = 0
    reference_metabolites: int = 0
    shared_metabolites: int = 0

    draft_genes: int = 0
    reference_genes: int = 0
    shared_genes: int = 0

    # Subsystem coverage (structural only)
    subsystems_covered: int = 0
    subsystems_total: int = 0
    subsystem_coverage: float = 0.0
    subsystem_details: dict[str, dict[str, Any]] = field(default_factory=dict)

    # Growth feasibility (basic sanity check)
    draft_growth_feasible: bool | None = None
    reference_growth_feasible: bool | None = None
    draft_objective_value: float | None = None
    reference_objective_value: float | None = None

    # Details for analysis
    reactions_only_in_reference: list[str] = field(default_factory=list)
    reactions_only_in_draft: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "metadata": {
                "draft_model_id": self.draft_model_id,
                "reference_model_id": self.reference_model_id,
                "reference_organism": self.reference_organism,
                "is_same_organism": self.is_same_organism,
                "comparison_type": self.comparison_type,
                "analyzed_at": self.analyzed_at,
                "warning": (
                    "Cross-species comparison - metrics reflect structural "
                    "overlap only, NOT biological accuracy"
                    if not self.is_same_organism
                    else "Same-organism comparison"
                ),
            },
            "overlap_metrics": {
                "reaction_jaccard": round(self.reaction_jaccard, 4),
                "metabolite_jaccard": round(self.metabolite_jaccard, 4),
                "gene_jaccard": round(self.gene_jaccard, 4),
                "reaction_counts": {
                    "draft": self.draft_reactions,
                    "reference": self.reference_reactions,
                    "shared": self.shared_reactions,
                },
                "metabolite_counts": {
                    "draft": self.draft_metabolites,
                    "reference": self.reference_metabolites,
                    "shared": self.shared_metabolites,
                },
                "gene_counts": {
                    "draft": self.draft_genes,
                    "reference": self.reference_genes,
                    "shared": self.shared_genes,
                },
            },
            "subsystem_coverage": {
                "covered": self.subsystems_covered,
                "total": self.subsystems_total,
                "coverage": round(self.subsystem_coverage, 4),
            },
            "growth_feasibility": {
                "draft_feasible": self.draft_growth_feasible,
                "reference_feasible": self.reference_growth_feasible,
                "draft_objective": (
                    round(self.draft_objective_value, 6)
                    if self.draft_objective_value is not None
                    else None
                ),
                "reference_objective": (
                    round(self.reference_objective_value, 6)
                    if self.reference_objective_value is not None
                    else None
                ),
            },
            "details": {
                "reactions_only_in_reference_sample": self.reactions_only_in_reference[:20],
                "reactions_only_in_draft_sample": self.reactions_only_in_draft[:20],
                "subsystem_details": self.subsystem_details,
            },
        }

    def to_csv_row(self) -> dict[str, Any]:
        """Convert to flat row for CSV output."""
        return {
            "draft_model": self.draft_model_id,
            "reference_model": self.reference_model_id,
            "comparison_type": self.comparison_type,
            "rxn_jaccard": round(self.reaction_jaccard, 4),
            "met_jaccard": round(self.metabolite_jaccard, 4),
            "gene_jaccard": round(self.gene_jaccard, 4),
            "draft_rxns": self.draft_reactions,
            "ref_rxns": self.reference_reactions,
            "shared_rxns": self.shared_reactions,
            "subsystem_coverage": round(self.subsystem_coverage, 4),
            "draft_growth_feasible": self.draft_growth_feasible,
            "ref_growth_feasible": self.reference_growth_feasible,
        }

    def save(self, path: Path) -> None:
        """Save result to JSON."""
        path.write_text(json.dumps(self.to_dict(), indent=2))

    @classmethod
    def load(cls, path: Path) -> StructuralOverlapResult:
        """Load result from JSON."""
        data = json.loads(path.read_text())

        result = cls(
            draft_model_id=data["metadata"]["draft_model_id"],
            reference_model_id=data["metadata"]["reference_model_id"],
            reference_organism=data["metadata"]["reference_organism"],
            is_same_organism=data["metadata"].get("is_same_organism", False),
            comparison_type=data["metadata"].get("comparison_type", "cross_species"),
            analyzed_at=data["metadata"]["analyzed_at"],
        )

        # Overlap metrics
        overlap = data.get("overlap_metrics", {})
        result.reaction_jaccard = overlap.get("reaction_jaccard", 0)
        result.metabolite_jaccard = overlap.get("metabolite_jaccard", 0)
        result.gene_jaccard = overlap.get("gene_jaccard", 0)

        counts = overlap.get("reaction_counts", {})
        result.draft_reactions = counts.get("draft", 0)
        result.reference_reactions = counts.get("reference", 0)
        result.shared_reactions = counts.get("shared", 0)

        # Subsystem coverage
        subsys = data.get("subsystem_coverage", {})
        result.subsystems_covered = subsys.get("covered", 0)
        result.subsystems_total = subsys.get("total", 0)
        result.subsystem_coverage = subsys.get("coverage", 0)

        return result


# Backward compatibility alias
ValidationResult = StructuralOverlapResult


def compute_structural_overlap(
    draft_model: Model | Path,
    reference: ReferenceModel | Model | Path,
    *,
    draft_organism: str = "",
    check_growth: bool = True,
    compute_subsystems: bool = True,
) -> StructuralOverlapResult:
    """Compute structural overlap between draft and reference models.

    WARNING: This computes reaction ID overlap only. Cross-species comparisons
    should be interpreted as sanity checks, not validation metrics.

    For biological validation, use phenotype prediction or MEMOTE scoring.

    Args:
        draft_model: Draft model (COBRApy model or path).
        reference: Reference model (ReferenceModel, COBRApy model, or path).
        draft_organism: Organism of draft model (for same-organism detection).
        check_growth: Check growth feasibility via FBA.
        compute_subsystems: Compute subsystem coverage metrics.

    Returns:
        StructuralOverlapResult with overlap metrics.
    """
    # Load draft model
    if isinstance(draft_model, Path):
        draft = cobra.io.read_sbml_model(str(draft_model))
    else:
        draft = draft_model

    # Load reference model
    ref_organism = "Unknown"
    ref_id = "unknown"

    if isinstance(reference, ReferenceModel):
        if reference.local_path is None:
            raise ValueError(f"Reference model {reference.model_id} has no local path")
        ref_path = reference.local_path
        ref_organism = reference.organism
        ref_id = reference.model_id
    elif isinstance(reference, Path):
        ref_path = reference
        ref_id = reference.stem
    else:
        ref_path = None  # Already a Model

    if ref_path is not None:
        if ref_path.suffix.lower() == ".json":
            ref = cobra.io.load_json_model(str(ref_path))
        else:
            ref = cobra.io.read_sbml_model(str(ref_path))
    else:
        ref = reference

    # Detect same-organism comparison
    is_same_organism = _detect_same_organism(draft_organism, ref_organism)

    # Compare models
    diff = compare_models(draft, ref)

    # Initialize result
    result = StructuralOverlapResult(
        draft_model_id=draft.id or "draft",
        reference_model_id=ref_id,
        reference_organism=ref_organism,
        is_same_organism=is_same_organism,
        comparison_type="same_organism" if is_same_organism else "cross_species",
    )

    # Counts
    result.draft_reactions = diff.reactions_a
    result.reference_reactions = diff.reactions_b
    result.shared_reactions = len(diff.shared_reactions)

    result.draft_metabolites = diff.metabolites_a
    result.reference_metabolites = diff.metabolites_b
    result.shared_metabolites = len(diff.shared_metabolites)

    result.draft_genes = diff.genes_a
    result.reference_genes = diff.genes_b
    result.shared_genes = len(diff.shared_genes)

    # Jaccard similarities (preferred metric)
    result.reaction_jaccard = diff.jaccard_reactions
    result.metabolite_jaccard = diff.jaccard_metabolites
    result.gene_jaccard = diff.jaccard_genes

    # Directional overlaps (for internal use, not primary reporting)
    if result.reference_reactions > 0:
        result.reaction_overlap_of_reference = (
            result.shared_reactions / result.reference_reactions
        )
    if result.draft_reactions > 0:
        result.reaction_overlap_of_draft = (
            result.shared_reactions / result.draft_reactions
        )

    if result.reference_metabolites > 0:
        result.metabolite_overlap_of_reference = (
            result.shared_metabolites / result.reference_metabolites
        )
    if result.draft_metabolites > 0:
        result.metabolite_overlap_of_draft = (
            result.shared_metabolites / result.draft_metabolites
        )

    if result.reference_genes > 0:
        result.gene_overlap_of_reference = (
            result.shared_genes / result.reference_genes
        )
    if result.draft_genes > 0:
        result.gene_overlap_of_draft = (
            result.shared_genes / result.draft_genes
        )

    # Store details (limited for efficiency)
    result.reactions_only_in_reference = sorted(diff.unique_reactions_b)[:100]
    result.reactions_only_in_draft = sorted(diff.unique_reactions_a)[:100]

    # Subsystem coverage
    if compute_subsystems:
        subsys_result = compute_subsystem_coverage(draft, ref)
        result.subsystems_covered = subsys_result["covered"]
        result.subsystems_total = subsys_result["total"]
        result.subsystem_coverage = subsys_result["coverage"]
        result.subsystem_details = subsys_result["details"]

    # Growth feasibility check
    if check_growth:
        try:
            draft_sol = draft.optimize()
            result.draft_objective_value = (
                draft_sol.objective_value if draft_sol.status == "optimal" else 0.0
            )
            result.draft_growth_feasible = result.draft_objective_value > 1e-6
        except Exception:
            result.draft_growth_feasible = None
            result.draft_objective_value = None

        try:
            ref_sol = ref.optimize()
            result.reference_objective_value = (
                ref_sol.objective_value if ref_sol.status == "optimal" else 0.0
            )
            result.reference_growth_feasible = result.reference_objective_value > 1e-6
        except Exception:
            result.reference_growth_feasible = None
            result.reference_objective_value = None

    if not is_same_organism:
        logger.warning(
            f"Cross-species comparison: {draft.id} vs {ref_id} ({ref_organism}). "
            "Metrics reflect structural overlap only, not biological accuracy."
        )

    return result


def _detect_same_organism(draft_organism: str, ref_organism: str) -> bool:
    """Detect if two organisms are the same species."""
    if not draft_organism or not ref_organism:
        return False

    draft_lower = draft_organism.lower()
    ref_lower = ref_organism.lower()

    # Extract genus and species
    draft_parts = draft_lower.split()[:2]
    ref_parts = ref_lower.split()[:2]

    if len(draft_parts) >= 2 and len(ref_parts) >= 2:
        # Same genus and species
        return draft_parts[0] == ref_parts[0] and draft_parts[1] == ref_parts[1]

    return False


def compute_subsystem_coverage(
    draft: Model,
    reference: Model,
) -> dict[str, Any]:
    """Compute subsystem/pathway coverage metrics.

    Note: This measures structural coverage based on reaction ID overlap,
    not functional pathway completeness.

    Args:
        draft: Draft model.
        reference: Reference model.

    Returns:
        Dictionary with subsystem coverage metrics.
    """
    # Get subsystems from reference model
    ref_subsystems: dict[str, set[str]] = {}
    for rxn in reference.reactions:
        if rxn.subsystem:
            subsystem = rxn.subsystem.strip()
            if subsystem:
                if subsystem not in ref_subsystems:
                    ref_subsystems[subsystem] = set()
                ref_subsystems[subsystem].add(rxn.id)

    if not ref_subsystems:
        return {
            "covered": 0,
            "total": 0,
            "coverage": 0.0,
            "details": {},
        }

    # Get draft reaction IDs
    draft_rxn_ids = set(r.id for r in draft.reactions)

    # Calculate coverage per subsystem
    details = {}
    covered_count = 0

    for subsystem, ref_rxns in ref_subsystems.items():
        shared = ref_rxns & draft_rxn_ids
        coverage = len(shared) / len(ref_rxns) if ref_rxns else 0.0

        details[subsystem] = {
            "reference_reactions": len(ref_rxns),
            "overlapping_reactions": len(shared),
            "overlap_fraction": round(coverage, 4),
        }

        # Consider subsystem "covered" if >50% of reactions overlap
        if coverage >= 0.5:
            covered_count += 1

    total_subsystems = len(ref_subsystems)
    overall_coverage = covered_count / total_subsystems if total_subsystems > 0 else 0.0

    return {
        "covered": covered_count,
        "total": total_subsystems,
        "coverage": overall_coverage,
        "details": details,
    }


# Backward compatibility aliases
validate_against_reference = compute_structural_overlap
compute_pathway_coverage = compute_subsystem_coverage


def generate_overlap_report(
    results: list[StructuralOverlapResult],
    output_path: Path,
) -> None:
    """Generate a markdown report for structural overlap analysis.

    Args:
        results: List of overlap results.
        output_path: Path to save the report.
    """
    lines = [
        "# Structural Overlap Analysis Report",
        "",
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        "",
        "## Important Notice",
        "",
        "**This report shows STRUCTURAL OVERLAP metrics based on reaction ID matching.**",
        "",
        "- Cross-species comparisons measure naming convention overlap, NOT biological accuracy",
        "- For publication-grade validation, use phenotype prediction or MEMOTE scoring",
        "- Jaccard similarity is the primary metric (intersection / union)",
        "",
        "## Summary",
        "",
        "| Draft | Reference | Type | Rxn Jaccard | Met Jaccard | Subsystem Coverage | Growth |",
        "|-------|-----------|------|-------------|-------------|-------------------|--------|",
    ]

    for r in results:
        comp_type = "Same" if r.is_same_organism else "Cross"
        growth = "Both" if r.draft_growth_feasible and r.reference_growth_feasible else "Varies"
        lines.append(
            f"| {r.draft_model_id} | {r.reference_model_id} | {comp_type} | "
            f"{r.reaction_jaccard:.3f} | {r.metabolite_jaccard:.3f} | "
            f"{r.subsystem_coverage:.1%} | {growth} |"
        )

    lines.extend([
        "",
        "## Metric Definitions",
        "",
        "### Jaccard Similarity",
        "- `|A ∩ B| / |A ∪ B|` where A = draft reactions, B = reference reactions",
        "- Range: 0.0 (no overlap) to 1.0 (identical sets)",
        "- Preferred metric as it's symmetric and unbiased",
        "",
        "### Subsystem Coverage",
        "- Fraction of reference subsystems with >50% reaction overlap",
        "- Based on BiGG subsystem annotations in reference model",
        "",
        "### Comparison Types",
        "- **Same**: Same genus/species - metrics may reflect reconstruction quality",
        "- **Cross**: Different organisms - metrics are sanity checks only",
        "",
    ])

    # Detailed results
    for r in results:
        warning = (
            "\n> **WARNING**: Cross-species comparison. "
            "Metrics reflect reaction ID overlap only, not biological accuracy.\n"
            if not r.is_same_organism
            else ""
        )

        lines.extend([
            f"## {r.draft_model_id} vs {r.reference_model_id}",
            "",
            f"**Reference organism**: {r.reference_organism}",
            f"**Comparison type**: {r.comparison_type}",
            warning,
            "### Overlap Metrics",
            "",
            "| Component | Draft | Reference | Shared | Jaccard |",
            "|-----------|-------|-----------|--------|---------|",
            f"| Reactions | {r.draft_reactions} | {r.reference_reactions} | "
            f"{r.shared_reactions} | {r.reaction_jaccard:.3f} |",
            f"| Metabolites | {r.draft_metabolites} | {r.reference_metabolites} | "
            f"{r.shared_metabolites} | {r.metabolite_jaccard:.3f} |",
            f"| Genes | {r.draft_genes} | {r.reference_genes} | "
            f"{r.shared_genes} | {r.gene_jaccard:.3f} |",
            "",
        ])

        if r.draft_growth_feasible is not None:
            lines.extend([
                "### Growth Feasibility",
                "",
                f"- Draft: {'Feasible' if r.draft_growth_feasible else 'Infeasible'} "
                f"(objective: {r.draft_objective_value:.4f})" if r.draft_objective_value else "",
                f"- Reference: {'Feasible' if r.reference_growth_feasible else 'Infeasible'} "
                f"(objective: {r.reference_objective_value:.4f})" if r.reference_objective_value else "",
                "",
            ])

        if r.reactions_only_in_reference:
            lines.extend([
                "### Sample Reactions Only in Reference",
                "",
                "```",
                ", ".join(r.reactions_only_in_reference[:10]),
                "```",
                "",
            ])

    output_path.write_text("\n".join(lines))
    logger.info(f"Overlap report saved to {output_path}")


# Backward compatibility alias
generate_validation_report = generate_overlap_report
