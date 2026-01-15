"""Versioned reference data for LocalGEM.

This module provides access to versioned reference data files,
ensuring reproducibility by tracking data provenance as recommended
by MEMOTE guidelines.

All reference data used by the agent must be:
1. Versioned (with explicit version string)
2. Checksummed (for integrity verification)
3. Logged in evaluation records (for reproducibility)
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class ReferenceDataset(BaseModel):
    """A versioned reference dataset with provenance tracking."""

    name: str = Field(description="Dataset name")
    version: str = Field(description="Dataset version")
    source: str = Field(description="Data source (e.g., BiGG)")
    source_url: str | None = Field(default=None, description="Source URL")
    created: str = Field(description="Creation date")
    checksum: str = Field(description="SHA256 checksum of the data file")
    entry_count: int = Field(description="Number of entries")
    path: str = Field(description="Path to data file")

    def to_reference_info(self) -> dict[str, Any]:
        """Convert to reference info for evaluation records."""
        return {
            "source": self.source,
            "version": self.version,
            "checksum": self.checksum,
            "entry_count": self.entry_count,
            "path": self.path,
        }


class MetaboliteFormulaReference:
    """Versioned metabolite formula and charge reference.

    This class provides access to a curated, versioned dataset of
    metabolite formulas and charges. The version and checksum are
    tracked to ensure reproducibility.
    """

    def __init__(self, data_file: Path | None = None):
        """Initialize the reference.

        Args:
            data_file: Path to the JSON data file. If None, uses the
                      bundled default (metabolite_formulas_v1.json).
        """
        if data_file is None:
            data_file = Path(__file__).parent / "metabolite_formulas_v1.json"

        self.data_file = data_file
        self._data: dict[str, Any] | None = None
        self._metadata: dict[str, Any] | None = None
        self._checksum: str | None = None

    def _load(self) -> None:
        """Load the data file."""
        if self._data is not None:
            return

        if not self.data_file.exists():
            raise FileNotFoundError(f"Reference data not found: {self.data_file}")

        # Compute checksum before loading
        content = self.data_file.read_bytes()
        self._checksum = hashlib.sha256(content).hexdigest()

        # Parse JSON
        full_data = json.loads(content)
        self._metadata = full_data.get("_metadata", {})
        self._data = full_data.get("metabolites", {})

    @property
    def version(self) -> str:
        """Get the dataset version."""
        self._load()
        return self._metadata.get("version", "unknown")

    @property
    def source(self) -> str:
        """Get the data source."""
        self._load()
        return self._metadata.get("source", "unknown")

    @property
    def source_url(self) -> str | None:
        """Get the source URL."""
        self._load()
        return self._metadata.get("source_url")

    @property
    def created(self) -> str:
        """Get the creation date."""
        self._load()
        return self._metadata.get("created", "unknown")

    @property
    def checksum(self) -> str:
        """Get the SHA256 checksum of the data file."""
        self._load()
        return self._checksum

    @property
    def entry_count(self) -> int:
        """Get the number of metabolite entries."""
        self._load()
        return len(self._data)

    def get_dataset_info(self) -> ReferenceDataset:
        """Get dataset provenance information."""
        self._load()
        return ReferenceDataset(
            name="metabolite_formulas",
            version=self.version,
            source=self.source,
            source_url=self.source_url,
            created=self.created,
            checksum=self.checksum,
            entry_count=self.entry_count,
            path=str(self.data_file),
        )

    def get_formula_charge(self, metabolite_id: str) -> tuple[str, int] | None:
        """Get formula and charge for a metabolite.

        Args:
            metabolite_id: BiGG-style metabolite ID (e.g., 'atp_c').

        Returns:
            Tuple of (formula, charge) or None if not found.
        """
        self._load()
        entry = self._data.get(metabolite_id)
        if entry:
            return (entry["formula"], entry["charge"])
        return None

    def has_metabolite(self, metabolite_id: str) -> bool:
        """Check if a metabolite is in the reference."""
        self._load()
        return metabolite_id in self._data

    def get_all_metabolite_ids(self) -> list[str]:
        """Get all metabolite IDs in the reference."""
        self._load()
        return list(self._data.keys())

    def get_metabolite_info(self, metabolite_id: str) -> dict[str, Any] | None:
        """Get full info for a metabolite."""
        self._load()
        return self._data.get(metabolite_id)


# Global singleton for default reference
_default_formula_reference: MetaboliteFormulaReference | None = None


def get_formula_reference() -> MetaboliteFormulaReference:
    """Get the default metabolite formula reference."""
    global _default_formula_reference
    if _default_formula_reference is None:
        _default_formula_reference = MetaboliteFormulaReference()
    return _default_formula_reference
