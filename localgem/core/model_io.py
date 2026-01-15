"""Model I/O utilities for loading and saving metabolic models.

This module provides centralized utilities for loading and saving
COBRApy metabolic models in various formats (SBML, JSON).

Consolidates duplicate model loading logic found across the codebase.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import cobra

from localgem.core.logging import get_logger

if TYPE_CHECKING:
    from cobra import Model

logger = get_logger(__name__)


class ModelLoadError(Exception):
    """Raised when model loading fails."""

    pass


class ModelSaveError(Exception):
    """Raised when model saving fails."""

    pass


def load_model(path: Path, *, validate: bool = False) -> Model:
    """Load a metabolic model from file.

    Supports SBML (.xml, .sbml) and JSON (.json) formats.
    If format cannot be determined from extension, tries both.

    Args:
        path: Path to model file.
        validate: If True, perform basic model validation after loading.

    Returns:
        Loaded COBRApy model.

    Raises:
        FileNotFoundError: If file doesn't exist.
        ModelLoadError: If model cannot be loaded.

    Example:
        >>> model = load_model(Path("model.xml"))
        >>> print(f"Loaded: {len(model.reactions)} reactions")
    """
    if not path.exists():
        raise FileNotFoundError(f"Model file not found: {path}")

    ext = path.suffix.lower()
    model = None
    errors = []

    # Try format based on extension
    if ext in (".xml", ".sbml"):
        try:
            model = cobra.io.read_sbml_model(str(path))
        except Exception as e:
            errors.append(f"SBML load failed: {e}")

    elif ext == ".json":
        try:
            model = cobra.io.load_json_model(str(path))
        except Exception as e:
            errors.append(f"JSON load failed: {e}")

    else:
        # Unknown extension - try SBML first, then JSON
        try:
            model = cobra.io.read_sbml_model(str(path))
        except Exception as e:
            errors.append(f"SBML load failed: {e}")
            try:
                model = cobra.io.load_json_model(str(path))
            except Exception as e2:
                errors.append(f"JSON load failed: {e2}")

    if model is None:
        raise ModelLoadError(
            f"Could not load model from {path}. "
            f"Errors: {'; '.join(errors)}"
        )

    logger.debug(
        f"Loaded model '{model.id}' from {path}: "
        f"{len(model.reactions)} reactions, {len(model.metabolites)} metabolites"
    )

    if validate:
        validation_errors = validate_model_basic(model)
        if validation_errors:
            logger.warning(f"Model validation warnings: {validation_errors}")

    return model


def save_model(
    model: Model,
    path: Path,
    *,
    format: str | None = None,
    overwrite: bool = True,
) -> None:
    """Save a metabolic model to file.

    Args:
        model: COBRApy model to save.
        path: Output path.
        format: Output format ("sbml", "json"). If None, inferred from extension.
        overwrite: If False, raise error if file exists.

    Raises:
        FileExistsError: If overwrite=False and file exists.
        ModelSaveError: If model cannot be saved.
    """
    if not overwrite and path.exists():
        raise FileExistsError(f"File already exists: {path}")

    # Create parent directories
    path.parent.mkdir(parents=True, exist_ok=True)

    # Determine format
    if format is None:
        ext = path.suffix.lower()
        if ext in (".xml", ".sbml"):
            format = "sbml"
        elif ext == ".json":
            format = "json"
        else:
            format = "sbml"  # Default to SBML

    try:
        if format == "sbml":
            cobra.io.write_sbml_model(model, str(path))
        elif format == "json":
            cobra.io.save_json_model(model, str(path))
        else:
            raise ModelSaveError(f"Unknown format: {format}")

        logger.debug(f"Saved model '{model.id}' to {path}")

    except Exception as e:
        raise ModelSaveError(f"Failed to save model to {path}: {e}")


def validate_model_basic(model: Model) -> list[str]:
    """Perform basic validation on a model.

    Args:
        model: COBRApy model to validate.

    Returns:
        List of validation warnings/errors (empty if valid).
    """
    issues = []

    if not model.id:
        issues.append("Model has no ID")

    if not model.reactions:
        issues.append("Model has no reactions")

    if not model.metabolites:
        issues.append("Model has no metabolites")

    # Check for objective
    if not model.objective or not model.objective.expression:
        issues.append("Model has no objective function")

    # Check for exchange reactions
    if not model.exchanges:
        issues.append("Model has no exchange reactions")

    return issues


def get_model_format(path: Path) -> str | None:
    """Determine the format of a model file.

    Args:
        path: Path to model file.

    Returns:
        Format string ("sbml" or "json"), or None if unknown.
    """
    ext = path.suffix.lower()

    if ext in (".xml", ".sbml"):
        return "sbml"
    elif ext == ".json":
        return "json"

    return None


def model_exists(path: Path) -> bool:
    """Check if a model file exists and is readable.

    Args:
        path: Path to check.

    Returns:
        True if file exists and appears to be a model.
    """
    if not path.exists():
        return False

    if not path.is_file():
        return False

    # Check extension
    ext = path.suffix.lower()
    return ext in (".xml", ".sbml", ".json")
