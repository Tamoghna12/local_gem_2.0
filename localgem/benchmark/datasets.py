"""Benchmark dataset management."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import yaml


@dataclass
class BenchmarkOrganism:
    """Single organism in a benchmark dataset."""

    name: str
    taxonomy: str
    protein_fasta: Path
    genome_fasta: Path | None = None
    gram: Literal["positive", "negative", "unknown"] = "unknown"

    # Expected growth phenotypes for validation
    growth_conditions: dict[str, bool] = field(default_factory=dict)
    # e.g., {"M9_glucose": True, "M9_no_carbon": False}

    # Reference model if available
    reference_model: Path | None = None


@dataclass
class BenchmarkDataset:
    """Collection of organisms for benchmarking."""

    name: str
    description: str
    organisms: list[BenchmarkOrganism]
    version: str = "1.0"

    @classmethod
    def from_yaml(cls, path: Path) -> BenchmarkDataset:
        """Load dataset from YAML definition."""
        data = yaml.safe_load(path.read_text())

        organisms = []
        base_dir = path.parent

        for org_data in data.get("organisms", []):
            organisms.append(BenchmarkOrganism(
                name=org_data["name"],
                taxonomy=org_data.get("taxonomy", ""),
                protein_fasta=base_dir / org_data["protein_fasta"],
                genome_fasta=base_dir / org_data["genome_fasta"] if org_data.get("genome_fasta") else None,
                gram=org_data.get("gram", "unknown"),
                growth_conditions=org_data.get("growth_conditions", {}),
                reference_model=base_dir / org_data["reference_model"] if org_data.get("reference_model") else None,
            ))

        return cls(
            name=data["name"],
            description=data.get("description", ""),
            organisms=organisms,
            version=data.get("version", "1.0"),
        )

    def to_yaml(self, path: Path) -> None:
        """Save dataset definition to YAML."""
        data = {
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "organisms": [
                {
                    "name": org.name,
                    "taxonomy": org.taxonomy,
                    "protein_fasta": str(org.protein_fasta),
                    "genome_fasta": str(org.genome_fasta) if org.genome_fasta else None,
                    "gram": org.gram,
                    "growth_conditions": org.growth_conditions,
                    "reference_model": str(org.reference_model) if org.reference_model else None,
                }
                for org in self.organisms
            ],
        }
        path.write_text(yaml.dump(data, default_flow_style=False, sort_keys=False))


# Pre-defined benchmark sets
BENCHMARK_SETS = {
    "minimal": {
        "description": "5 well-characterized organisms for quick validation",
        "organisms": [
            "Escherichia coli K-12 MG1655",
            "Bacillus subtilis 168",
            "Pseudomonas putida KT2440",
            "Staphylococcus aureus NCTC 8325",
            "Clostridium acetobutylicum ATCC 824",
        ],
    },
    "standard": {
        "description": "20 organisms covering diverse metabolic strategies",
        "organisms": [],  # To be populated
    },
    "comprehensive": {
        "description": "100 organisms for publication-quality benchmarking",
        "organisms": [],  # To be populated
    },
}


def download_benchmark_set(
    name: str,
    output_dir: Path,
    include_references: bool = False,
) -> BenchmarkDataset:
    """Download a pre-defined benchmark set.

    Args:
        name: Benchmark set name (minimal, standard, comprehensive)
        output_dir: Directory to save downloaded files
        include_references: Whether to download reference models

    Returns:
        BenchmarkDataset ready for evaluation
    """
    if name not in BENCHMARK_SETS:
        raise ValueError(f"Unknown benchmark set: {name}. Available: {list(BENCHMARK_SETS.keys())}")

    output_dir.mkdir(parents=True, exist_ok=True)

    # TODO: Implement actual download from NCBI/UniProt
    # For now, return a placeholder

    raise NotImplementedError(
        f"Benchmark set '{name}' download not yet implemented. "
        "Create a custom dataset YAML or use local files."
    )
