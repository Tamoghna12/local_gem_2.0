"""Model export utilities for format conversion."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import cobra
from cobra import Model

from localgem.core.logging import get_logger

logger = get_logger(__name__)


def export_sbml(
    model: Model | Path,
    output_path: Path,
    *,
    use_fbc_package: bool = True,
) -> None:
    """Export model to SBML format.

    Args:
        model: COBRApy model or path to model file.
        output_path: Output path for SBML file.
        use_fbc_package: Use SBML FBC package (recommended).
    """
    if isinstance(model, Path):
        model = _load_model(model)

    output_path.parent.mkdir(parents=True, exist_ok=True)

    logger.info(f"Exporting SBML to {output_path}")
    cobra.io.write_sbml_model(model, str(output_path))


def export_json(
    model: Model | Path,
    output_path: Path,
) -> None:
    """Export model to COBRA JSON format.

    Args:
        model: COBRApy model or path to model file.
        output_path: Output path for JSON file.
    """
    if isinstance(model, Path):
        model = _load_model(model)

    output_path.parent.mkdir(parents=True, exist_ok=True)

    logger.info(f"Exporting JSON to {output_path}")
    cobra.io.save_json_model(model, str(output_path))


def export_model(
    model: Model | Path,
    output_path: Path,
    format: Literal["sbml", "json", "both"] = "both",
) -> list[Path]:
    """Export model to specified format(s).

    Args:
        model: COBRApy model or path to model file.
        output_path: Output path (file or directory).
        format: Export format.

    Returns:
        List of paths to exported files.
    """
    if isinstance(model, Path):
        model = _load_model(model)

    output_path = Path(output_path)
    exported: list[Path] = []

    if format == "sbml":
        if output_path.suffix.lower() not in (".xml", ".sbml"):
            output_path = output_path.with_suffix(".xml")
        export_sbml(model, output_path)
        exported.append(output_path)

    elif format == "json":
        if output_path.suffix.lower() != ".json":
            output_path = output_path.with_suffix(".json")
        export_json(model, output_path)
        exported.append(output_path)

    elif format == "both":
        # If output_path is a file, use its stem for both exports
        if output_path.suffix:
            base = output_path.with_suffix("")
        else:
            # It's a directory or stem
            base = output_path

        sbml_path = base.with_suffix(".xml")
        json_path = base.with_suffix(".json")

        export_sbml(model, sbml_path)
        export_json(model, json_path)

        exported.extend([sbml_path, json_path])

    return exported


def convert_format(
    input_path: Path,
    output_path: Path,
) -> None:
    """Convert model between formats.

    Automatically detects input format from extension and outputs
    to the format indicated by output extension.

    Args:
        input_path: Path to input model.
        output_path: Path for output model.
    """
    model = _load_model(input_path)

    output_ext = output_path.suffix.lower()

    if output_ext in (".xml", ".sbml"):
        export_sbml(model, output_path)
    elif output_ext == ".json":
        export_json(model, output_path)
    else:
        raise ValueError(f"Unknown output format: {output_ext}")


def _load_model(path: Path) -> Model:
    """Load a model from file.

    Args:
        path: Path to model file.

    Returns:
        Loaded COBRApy model.

    Raises:
        ValueError: If format is not recognized.
        FileNotFoundError: If file doesn't exist.
    """
    if not path.exists():
        raise FileNotFoundError(f"Model file not found: {path}")

    ext = path.suffix.lower()

    if ext in (".xml", ".sbml"):
        return cobra.io.read_sbml_model(str(path))
    elif ext == ".json":
        return cobra.io.load_json_model(str(path))
    else:
        # Try SBML first, then JSON
        try:
            return cobra.io.read_sbml_model(str(path))
        except Exception:
            try:
                return cobra.io.load_json_model(str(path))
            except Exception:
                raise ValueError(
                    f"Could not load model from {path}. "
                    "Supported formats: SBML (.xml, .sbml), JSON (.json)"
                )


def get_model_info(model: Model | Path) -> dict:
    """Get basic information about a model.

    Args:
        model: COBRApy model or path.

    Returns:
        Dictionary with model information.
    """
    if isinstance(model, Path):
        model = _load_model(model)

    return {
        "id": model.id,
        "name": model.name,
        "reactions": len(model.reactions),
        "metabolites": len(model.metabolites),
        "genes": len(model.genes),
        "exchanges": len(model.exchanges),
        "compartments": list(model.compartments.keys()),
        "objective": str(model.objective.expression) if model.objective else None,
    }
