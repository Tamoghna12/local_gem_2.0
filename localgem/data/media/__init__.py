"""Media composition data for metabolic modeling.

This module provides access to standardized growth media compositions
with proper scientific citations. Media definitions are stored in YAML
format for maintainability and transparency.

Usage:
    from localgem.data.media import get_media_composition, list_available_media

    # Get M9 composition as dict[str, float]
    m9 = get_media_composition("M9")

    # List all available media
    media_names = list_available_media()

    # Get full media info including citations
    info = get_media_info("M9")
"""

from __future__ import annotations

import functools
from pathlib import Path
from typing import Any

import yaml

from localgem.core.logging import get_logger

logger = get_logger(__name__)

# Path to media compositions YAML file
_MEDIA_FILE = Path(__file__).parent / "compositions.yaml"


@functools.lru_cache(maxsize=1)
def _load_media_data() -> dict[str, Any]:
    """Load media compositions from YAML file.

    This function is cached to avoid repeated file reads.

    Returns:
        Parsed YAML data.

    Raises:
        FileNotFoundError: If compositions.yaml is missing.
        yaml.YAMLError: If YAML parsing fails.
    """
    if not _MEDIA_FILE.exists():
        raise FileNotFoundError(f"Media compositions file not found: {_MEDIA_FILE}")

    with open(_MEDIA_FILE) as f:
        data = yaml.safe_load(f)

    if not data or "media" not in data:
        raise ValueError("Invalid media compositions file: missing 'media' key")

    return data


def list_available_media() -> list[str]:
    """List all available media names.

    Returns:
        List of media identifiers (e.g., ["M9", "LB", "M9_anaerobic"]).
    """
    data = _load_media_data()
    return list(data["media"].keys())


def get_media_composition(medium: str) -> dict[str, float]:
    """Get media composition as exchange_id -> flux dictionary.

    This returns the format expected by apply_medium_constraints().

    Args:
        medium: Medium name (e.g., "M9", "LB").

    Returns:
        Dictionary mapping exchange reaction IDs to flux bounds.

    Raises:
        KeyError: If medium is not found.

    Example:
        >>> comp = get_media_composition("M9")
        >>> comp["EX_glc__D_e"]
        -10.0
    """
    data = _load_media_data()

    if medium not in data["media"]:
        available = list_available_media()
        raise KeyError(
            f"Unknown medium '{medium}'. Available: {', '.join(available)}"
        )

    media_def = data["media"][medium]
    composition: dict[str, float] = {}

    for component_name, component_data in media_def["components"].items():
        exchange_id = component_data["exchange_id"]
        flux = float(component_data["flux"])
        composition[exchange_id] = flux

    return composition


def get_media_info(medium: str) -> dict[str, Any]:
    """Get full media information including metadata and citations.

    Args:
        medium: Medium name.

    Returns:
        Dictionary with all media information including:
        - description: Human-readable description
        - type: "minimal" or "rich"
        - references: List of citation dictionaries
        - components: Full component data with notes

    Raises:
        KeyError: If medium is not found.
    """
    data = _load_media_data()

    if medium not in data["media"]:
        available = list_available_media()
        raise KeyError(
            f"Unknown medium '{medium}'. Available: {', '.join(available)}"
        )

    return data["media"][medium]


def get_media_references(medium: str) -> list[dict[str, str]]:
    """Get scientific references for a medium.

    Args:
        medium: Medium name.

    Returns:
        List of reference dictionaries with keys like 'citation', 'doi', 'note'.

    Raises:
        KeyError: If medium is not found.
    """
    info = get_media_info(medium)
    return info.get("references", [])


def get_all_compositions() -> dict[str, dict[str, float]]:
    """Get all media compositions.

    This is provided for backwards compatibility with code that
    expects a dictionary of all media.

    Returns:
        Dictionary mapping medium names to their exchange compositions.
    """
    compositions: dict[str, dict[str, float]] = {}
    for medium in list_available_media():
        compositions[medium] = get_media_composition(medium)
    return compositions


# Backwards compatibility alias
# This provides the same interface as the old MEDIA_COMPOSITIONS dict
# but loads from YAML
MEDIA_COMPOSITIONS = property(lambda self: get_all_compositions())


def reload_media_data() -> None:
    """Reload media compositions from disk.

    This clears the cache and forces a fresh read of the YAML file.
    Useful for testing or after modifying the compositions file.
    """
    _load_media_data.cache_clear()
    logger.debug("Media compositions cache cleared")
