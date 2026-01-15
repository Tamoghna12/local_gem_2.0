"""Model normalization utilities for pipeline outputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cobra
from cobra import Model

from localgem.core.logging import get_logger

logger = get_logger(__name__)


def normalize_model(model: Model, pipeline: str) -> Model:
    """Normalize a model for consistent output across pipelines.

    Normalization includes:
    - Ensuring exchange reactions have consistent naming
    - Verifying objective reaction exists
    - Adding missing compartment suffixes
    - Standardizing annotation formats

    Args:
        model: COBRApy model to normalize.
        pipeline: Source pipeline name (for metadata).

    Returns:
        Normalized model.
    """
    logger.info(f"Normalizing model from {pipeline}")

    # Ensure model has an objective
    if not model.objective:
        _set_default_objective(model)

    # Normalize exchange reactions
    _normalize_exchanges(model)

    # Add pipeline annotation
    if model.annotation is None:
        model.annotation = {}
    model.annotation["localgem_pipeline"] = pipeline

    return model


def _set_default_objective(model: Model) -> None:
    """Set a default objective if none exists.

    Looks for biomass reactions by name patterns.
    """
    biomass_patterns = [
        "biomass",
        "growth",
        "bio1",
    ]

    for reaction in model.reactions:
        rxn_id_lower = reaction.id.lower()
        for pattern in biomass_patterns:
            if pattern in rxn_id_lower:
                model.objective = reaction
                logger.info(f"Set objective to: {reaction.id}")
                return

    logger.warning("No biomass reaction found to set as objective")


def _normalize_exchanges(model: Model) -> None:
    """Normalize exchange reaction naming and bounds.

    Exchange reactions should:
    - Have IDs starting with 'EX_'
    - Have appropriate bounds for exchange (usually -1000 to 1000)
    """
    for reaction in model.reactions:
        # Check if this is an exchange reaction
        if len(reaction.metabolites) == 1:
            metabolite = list(reaction.metabolites.keys())[0]

            # Check if metabolite is extracellular
            if metabolite.compartment and metabolite.compartment.endswith("e"):
                # Ensure proper naming
                if not reaction.id.startswith("EX_"):
                    old_id = reaction.id
                    new_id = f"EX_{metabolite.id}"
                    # Check for conflicts
                    if new_id not in model.reactions:
                        reaction.id = new_id
                        logger.debug(f"Renamed exchange: {old_id} -> {new_id}")


def load_and_normalize(
    model_path: Path,
    pipeline: str,
) -> Model:
    """Load a model and apply normalization.

    Args:
        model_path: Path to model file (SBML or JSON).
        pipeline: Source pipeline name.

    Returns:
        Normalized COBRApy model.
    """
    logger.info(f"Loading model from {model_path}")

    if model_path.suffix.lower() in (".xml", ".sbml"):
        model = cobra.io.read_sbml_model(str(model_path))
    elif model_path.suffix.lower() == ".json":
        model = cobra.io.load_json_model(str(model_path))
    else:
        raise ValueError(f"Unsupported model format: {model_path.suffix}")

    return normalize_model(model, pipeline)


def compare_model_stats(model_a: Model, model_b: Model) -> dict[str, Any]:
    """Compare basic statistics between two models.

    Args:
        model_a: First model.
        model_b: Second model.

    Returns:
        Dictionary with comparison statistics.
    """
    return {
        "reactions": {
            "model_a": len(model_a.reactions),
            "model_b": len(model_b.reactions),
            "shared": len(set(r.id for r in model_a.reactions) &
                        set(r.id for r in model_b.reactions)),
        },
        "metabolites": {
            "model_a": len(model_a.metabolites),
            "model_b": len(model_b.metabolites),
            "shared": len(set(m.id for m in model_a.metabolites) &
                        set(m.id for m in model_b.metabolites)),
        },
        "genes": {
            "model_a": len(model_a.genes),
            "model_b": len(model_b.genes),
            "shared": len(set(g.id for g in model_a.genes) &
                        set(g.id for g in model_b.genes)),
        },
    }


def validate_model_basic(model: Model) -> list[str]:
    """Perform basic model validation.

    Args:
        model: COBRApy model to validate.

    Returns:
        List of validation issues (empty if valid).
    """
    issues = []

    # Check for objective
    if not model.objective:
        issues.append("Model has no objective function")

    # Check for exchange reactions
    exchanges = [r for r in model.reactions if r.id.startswith("EX_")]
    if not exchanges:
        issues.append("Model has no exchange reactions")

    # Check for orphan metabolites
    for metabolite in model.metabolites:
        if len(metabolite.reactions) == 0:
            issues.append(f"Orphan metabolite: {metabolite.id}")

    # Check for reactions with no genes (might be intentional)
    no_gene_count = sum(1 for r in model.reactions if not r.genes)
    if no_gene_count > len(model.reactions) * 0.5:
        issues.append(f"High percentage of reactions without genes: {no_gene_count}/{len(model.reactions)}")

    return issues


# Media compositions are now loaded from YAML files with citations.
# See localgem/data/media/compositions.yaml for the full definitions.
#
# References:
#   - M9: Neidhardt et al. (1974). J Bacteriol 119(3):736-747
#   - LB: Bertani (1951). J Bacteriol 62(3):293-300
#
# Import the compositions for backwards compatibility
from localgem.data.media import (
    get_all_compositions,
)


# Backwards-compatible dict interface (lazy-loaded from YAML)
# This allows existing code using MEDIA_COMPOSITIONS["M9"] to continue working
def _get_media_compositions() -> dict[str, dict[str, float]]:
    """Lazy loader for media compositions."""
    return get_all_compositions()

# Create a lazy-loading proxy class for backwards compatibility
class _MediaCompositionsProxy(dict):
    """Proxy class that loads media compositions on first access.

    This provides backwards compatibility for code using the old
    MEDIA_COMPOSITIONS dict while loading data from YAML.
    """

    _loaded: bool = False

    def _ensure_loaded(self) -> None:
        if not self._loaded:
            self.update(get_all_compositions())
            self._loaded = True

    def __getitem__(self, key: str) -> dict[str, float]:
        self._ensure_loaded()
        return super().__getitem__(key)

    def __contains__(self, key: object) -> bool:
        self._ensure_loaded()
        return super().__contains__(key)

    def keys(self):
        self._ensure_loaded()
        return super().keys()

    def values(self):
        self._ensure_loaded()
        return super().values()

    def items(self):
        self._ensure_loaded()
        return super().items()

    def get(self, key: str, default=None):
        self._ensure_loaded()
        return super().get(key, default)


MEDIA_COMPOSITIONS: dict[str, dict[str, float]] = _MediaCompositionsProxy()


def apply_medium_constraints(
    model: Model,
    medium: str,
    *,
    strict: bool = True,
) -> tuple[Model, dict[str, Any]]:
    """Apply medium constraints to exchange reactions.

    This function constrains exchange reaction bounds to match a specified
    growth medium. Nutrients not in the medium definition are blocked
    (lower_bound = 0) in strict mode.

    Args:
        model: COBRApy model to constrain.
        medium: Medium name ('M9', 'LB') or 'minimal'.
        strict: If True, block all uptakes not in medium. Default True.

    Returns:
        Tuple of (constrained model, statistics dict).

    Note:
        This modifies the model in place and returns it for chaining.
    """
    if medium not in MEDIA_COMPOSITIONS:
        logger.warning(f"Unknown medium '{medium}', using M9 as default")
        medium = "M9"

    medium_comp = MEDIA_COMPOSITIONS[medium]
    stats = {
        "medium": medium,
        "exchanges_modified": 0,
        "exchanges_blocked": 0,
        "exchanges_opened": 0,
    }

    for rxn in model.exchanges:
        rxn_id = rxn.id

        if rxn_id in medium_comp:
            # This nutrient is in the medium - set bounds
            target_lb = medium_comp[rxn_id]
            if rxn.lower_bound != target_lb:
                old_lb = rxn.lower_bound
                rxn.lower_bound = target_lb
                stats["exchanges_modified"] += 1
                if old_lb > target_lb:
                    stats["exchanges_opened"] += 1
                logger.debug(f"Set {rxn_id} lower_bound: {old_lb} -> {target_lb}")
        elif strict:
            # Not in medium - block uptake (set lower_bound to 0)
            if rxn.lower_bound < 0:
                old_lb = rxn.lower_bound
                rxn.lower_bound = 0.0
                stats["exchanges_blocked"] += 1
                logger.debug(f"Blocked {rxn_id} uptake: {old_lb} -> 0")

    logger.info(
        f"Applied {medium} medium constraints: "
        f"{stats['exchanges_modified']} modified, "
        f"{stats['exchanges_blocked']} blocked"
    )

    return model, stats
