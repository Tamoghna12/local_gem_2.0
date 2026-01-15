"""Model comparison and diff generation."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cobra
from cobra import Model

from localgem.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class ModelDiff:
    """Difference between two metabolic models."""

    # Counts
    reactions_a: int = 0
    reactions_b: int = 0
    metabolites_a: int = 0
    metabolites_b: int = 0
    genes_a: int = 0
    genes_b: int = 0

    # Shared elements
    shared_reactions: set[str] = field(default_factory=set)
    shared_metabolites: set[str] = field(default_factory=set)
    shared_genes: set[str] = field(default_factory=set)

    # Unique elements
    unique_reactions_a: set[str] = field(default_factory=set)
    unique_reactions_b: set[str] = field(default_factory=set)
    unique_metabolites_a: set[str] = field(default_factory=set)
    unique_metabolites_b: set[str] = field(default_factory=set)
    unique_genes_a: set[str] = field(default_factory=set)
    unique_genes_b: set[str] = field(default_factory=set)

    # Detailed differences
    reaction_diffs: list[dict[str, Any]] = field(default_factory=list)
    metabolite_diffs: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert diff to dictionary for JSON serialization."""
        return {
            "summary": {
                "reactions": {
                    "model_a": self.reactions_a,
                    "model_b": self.reactions_b,
                    "shared": len(self.shared_reactions),
                    "unique_a": len(self.unique_reactions_a),
                    "unique_b": len(self.unique_reactions_b),
                },
                "metabolites": {
                    "model_a": self.metabolites_a,
                    "model_b": self.metabolites_b,
                    "shared": len(self.shared_metabolites),
                    "unique_a": len(self.unique_metabolites_a),
                    "unique_b": len(self.unique_metabolites_b),
                },
                "genes": {
                    "model_a": self.genes_a,
                    "model_b": self.genes_b,
                    "shared": len(self.shared_genes),
                    "unique_a": len(self.unique_genes_a),
                    "unique_b": len(self.unique_genes_b),
                },
            },
            "unique_reactions_a": sorted(self.unique_reactions_a),
            "unique_reactions_b": sorted(self.unique_reactions_b),
            "unique_metabolites_a": sorted(self.unique_metabolites_a),
            "unique_metabolites_b": sorted(self.unique_metabolites_b),
            "unique_genes_a": sorted(self.unique_genes_a),
            "unique_genes_b": sorted(self.unique_genes_b),
            "reaction_diffs": self.reaction_diffs,
            "metabolite_diffs": self.metabolite_diffs,
        }

    @property
    def jaccard_reactions(self) -> float:
        """Jaccard similarity coefficient for reactions."""
        if not self.shared_reactions and not self.unique_reactions_a and not self.unique_reactions_b:
            return 0.0
        total = len(self.shared_reactions) + len(self.unique_reactions_a) + len(self.unique_reactions_b)
        return len(self.shared_reactions) / total if total > 0 else 0.0

    @property
    def jaccard_metabolites(self) -> float:
        """Jaccard similarity coefficient for metabolites."""
        if not self.shared_metabolites and not self.unique_metabolites_a and not self.unique_metabolites_b:
            return 0.0
        total = len(self.shared_metabolites) + len(self.unique_metabolites_a) + len(self.unique_metabolites_b)
        return len(self.shared_metabolites) / total if total > 0 else 0.0

    @property
    def jaccard_genes(self) -> float:
        """Jaccard similarity coefficient for genes."""
        if not self.shared_genes and not self.unique_genes_a and not self.unique_genes_b:
            return 0.0
        total = len(self.shared_genes) + len(self.unique_genes_a) + len(self.unique_genes_b)
        return len(self.shared_genes) / total if total > 0 else 0.0


def compare_models(
    model_a: Model | Path,
    model_b: Model | Path,
    *,
    detailed: bool = False,
) -> ModelDiff:
    """Compare two metabolic models.

    Args:
        model_a: First model (COBRApy model or path).
        model_b: Second model (COBRApy model or path).
        detailed: Include detailed per-element differences.

    Returns:
        ModelDiff object with comparison results.
    """
    # Load models if paths provided
    if isinstance(model_a, Path):
        model_a = _load_model(model_a)
    if isinstance(model_b, Path):
        model_b = _load_model(model_b)

    diff = ModelDiff()

    # Basic counts
    diff.reactions_a = len(model_a.reactions)
    diff.reactions_b = len(model_b.reactions)
    diff.metabolites_a = len(model_a.metabolites)
    diff.metabolites_b = len(model_b.metabolites)
    diff.genes_a = len(model_a.genes)
    diff.genes_b = len(model_b.genes)

    # Reaction comparison
    rxn_ids_a = set(r.id for r in model_a.reactions)
    rxn_ids_b = set(r.id for r in model_b.reactions)

    diff.shared_reactions = rxn_ids_a & rxn_ids_b
    diff.unique_reactions_a = rxn_ids_a - rxn_ids_b
    diff.unique_reactions_b = rxn_ids_b - rxn_ids_a

    # Metabolite comparison
    met_ids_a = set(m.id for m in model_a.metabolites)
    met_ids_b = set(m.id for m in model_b.metabolites)

    diff.shared_metabolites = met_ids_a & met_ids_b
    diff.unique_metabolites_a = met_ids_a - met_ids_b
    diff.unique_metabolites_b = met_ids_b - met_ids_a

    # Gene comparison
    gene_ids_a = set(g.id for g in model_a.genes)
    gene_ids_b = set(g.id for g in model_b.genes)

    diff.shared_genes = gene_ids_a & gene_ids_b
    diff.unique_genes_a = gene_ids_a - gene_ids_b
    diff.unique_genes_b = gene_ids_b - gene_ids_a

    # Detailed comparison of shared elements
    if detailed:
        diff.reaction_diffs = _compare_shared_reactions(
            model_a, model_b, diff.shared_reactions
        )
        diff.metabolite_diffs = _compare_shared_metabolites(
            model_a, model_b, diff.shared_metabolites
        )

    return diff


def _load_model(path: Path) -> Model:
    """Load a model from file."""
    if path.suffix.lower() in (".xml", ".sbml"):
        return cobra.io.read_sbml_model(str(path))
    elif path.suffix.lower() == ".json":
        return cobra.io.load_json_model(str(path))
    else:
        raise ValueError(f"Unsupported model format: {path.suffix}")


def _compare_reaction_bounds(rxn_a: Any, rxn_b: Any) -> list[dict[str, Any]]:
    """Compare reaction bounds between two reactions.

    Args:
        rxn_a: First reaction (cobra.Reaction).
        rxn_b: Second reaction (cobra.Reaction).

    Returns:
        List of bound differences.
    """
    diffs = []
    if rxn_a.lower_bound != rxn_b.lower_bound:
        diffs.append({
            "property": "lower_bound",
            "a": rxn_a.lower_bound,
            "b": rxn_b.lower_bound,
        })
    if rxn_a.upper_bound != rxn_b.upper_bound:
        diffs.append({
            "property": "upper_bound",
            "a": rxn_a.upper_bound,
            "b": rxn_b.upper_bound,
        })
    return diffs


def _compare_reaction_stoichiometry(rxn_a: Any, rxn_b: Any) -> list[dict[str, Any]]:
    """Compare reaction stoichiometry between two reactions.

    Args:
        rxn_a: First reaction (cobra.Reaction).
        rxn_b: Second reaction (cobra.Reaction).

    Returns:
        List of stoichiometry differences.
    """
    mets_a = {m.id: coef for m, coef in rxn_a.metabolites.items()}
    mets_b = {m.id: coef for m, coef in rxn_b.metabolites.items()}

    if mets_a != mets_b:
        return [{
            "property": "stoichiometry",
            "a": mets_a,
            "b": mets_b,
        }]
    return []


def _compare_reaction_gpr(rxn_a: Any, rxn_b: Any) -> list[dict[str, Any]]:
    """Compare gene-protein-reaction rules between two reactions.

    Args:
        rxn_a: First reaction (cobra.Reaction).
        rxn_b: Second reaction (cobra.Reaction).

    Returns:
        List of GPR differences.
    """
    gpr_a = str(rxn_a.gene_reaction_rule) if rxn_a.gene_reaction_rule else ""
    gpr_b = str(rxn_b.gene_reaction_rule) if rxn_b.gene_reaction_rule else ""

    if gpr_a != gpr_b:
        return [{
            "property": "gene_reaction_rule",
            "a": gpr_a,
            "b": gpr_b,
        }]
    return []


def _compare_shared_reactions(
    model_a: Model,
    model_b: Model,
    shared_ids: set[str],
) -> list[dict[str, Any]]:
    """Compare shared reactions for differences in properties.

    Uses single-responsibility helper functions for each comparison type:
    - _compare_reaction_bounds: Lower/upper bound comparison
    - _compare_reaction_stoichiometry: Metabolite coefficient comparison
    - _compare_reaction_gpr: Gene-protein-reaction rule comparison

    Args:
        model_a: First model.
        model_b: Second model.
        shared_ids: Set of reaction IDs present in both models.

    Returns:
        List of reaction difference records.
    """
    diffs = []

    for rxn_id in shared_ids:
        rxn_a = model_a.reactions.get_by_id(rxn_id)
        rxn_b = model_b.reactions.get_by_id(rxn_id)

        # Collect differences from each comparison function
        differences: list[dict[str, Any]] = []
        differences.extend(_compare_reaction_bounds(rxn_a, rxn_b))
        differences.extend(_compare_reaction_stoichiometry(rxn_a, rxn_b))
        differences.extend(_compare_reaction_gpr(rxn_a, rxn_b))

        if differences:
            diffs.append({
                "reaction_id": rxn_id,
                "differences": differences,
            })

    return diffs


def _compare_shared_metabolites(
    model_a: Model,
    model_b: Model,
    shared_ids: set[str],
) -> list[dict[str, Any]]:
    """Compare shared metabolites for differences in properties."""
    diffs = []

    for met_id in shared_ids:
        met_a = model_a.metabolites.get_by_id(met_id)
        met_b = model_b.metabolites.get_by_id(met_id)

        differences = []

        # Check formula
        if met_a.formula != met_b.formula:
            differences.append({
                "property": "formula",
                "a": met_a.formula,
                "b": met_b.formula,
            })

        # Check charge
        if met_a.charge != met_b.charge:
            differences.append({
                "property": "charge",
                "a": met_a.charge,
                "b": met_b.charge,
            })

        # Check compartment
        if met_a.compartment != met_b.compartment:
            differences.append({
                "property": "compartment",
                "a": met_a.compartment,
                "b": met_b.compartment,
            })

        if differences:
            diffs.append({
                "metabolite_id": met_id,
                "differences": differences,
            })

    return diffs


def get_reaction_details(model: Model, reaction_ids: set[str]) -> list[dict[str, Any]]:
    """Get detailed information about reactions.

    Args:
        model: COBRApy model.
        reaction_ids: Set of reaction IDs to get details for.

    Returns:
        List of reaction detail dictionaries.
    """
    details = []

    for rxn_id in reaction_ids:
        if rxn_id in model.reactions:
            rxn = model.reactions.get_by_id(rxn_id)
            details.append({
                "id": rxn.id,
                "name": rxn.name,
                "reaction": rxn.reaction,
                "bounds": (rxn.lower_bound, rxn.upper_bound),
                "gpr": str(rxn.gene_reaction_rule) if rxn.gene_reaction_rule else None,
                "subsystem": rxn.subsystem,
            })

    return details
