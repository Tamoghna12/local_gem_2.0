"""Reproducibility bundle for publication-quality benchmarks.

This module creates self-contained benchmark bundles that capture:
- All input checksums (proteome, genome, configs)
- All reference data checksums (databases used)
- Complete output artifacts with checksums
- Evaluation records for agent contributions
- Full version information

Follows MEMOTE's emphasis on precisely defined conditions (Lieven et al., 2020).
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import yaml

from localgem import __version__
from localgem.core.checksums import compute_sha256


@dataclass
class InputChecksums:
    """Checksums for all input files."""

    proteome_fasta: str | None = None
    genome_fasta: str | None = None
    config_yaml: str | None = None
    media_definition: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        return {
            "proteome_fasta": self.proteome_fasta,
            "genome_fasta": self.genome_fasta,
            "config_yaml": self.config_yaml,
            "media_definition": self.media_definition,
        }


@dataclass
class ReferenceChecksums:
    """Checksums for reference databases used."""

    # CarveMe databases
    carveme_universe: str | None = None
    carveme_bigg_models: str | None = None

    # gapseq databases
    gapseq_reactions: str | None = None
    gapseq_sequences: str | None = None

    # LocalGEM agent reference data
    formula_charge_reference: str | None = None
    formula_charge_version: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        return {
            "carveme_universe": self.carveme_universe,
            "carveme_bigg_models": self.carveme_bigg_models,
            "gapseq_reactions": self.gapseq_reactions,
            "gapseq_sequences": self.gapseq_sequences,
            "formula_charge_reference": self.formula_charge_reference,
            "formula_charge_version": self.formula_charge_version,
        }


@dataclass
class OutputChecksums:
    """Checksums for output artifacts."""

    # Models
    model_sbml_pre: str | None = None  # Before agent patches
    model_sbml_post: str | None = None  # After agent patches

    # QC outputs
    memote_json_pre: str | None = None
    memote_json_post: str | None = None

    # Evaluation records
    evaluation_record: str | None = None

    # Patch file
    patch_json: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        return {
            "model_sbml_pre": self.model_sbml_pre,
            "model_sbml_post": self.model_sbml_post,
            "memote_json_pre": self.memote_json_pre,
            "memote_json_post": self.memote_json_post,
            "evaluation_record": self.evaluation_record,
            "patch_json": self.patch_json,
        }


@dataclass
class SoftwareEnvironment:
    """Complete software environment for reproducibility."""

    localgem_version: str
    python_version: str
    cobrapy_version: str | None = None
    memote_version: str | None = None
    carveme_version: str | None = None
    gapseq_version: str | None = None

    # System info
    os_name: str | None = None
    os_version: str | None = None
    cpu_model: str | None = None
    cpu_cores: int | None = None
    ram_gb: float | None = None

    # Solver info
    solver_name: str | None = None
    solver_version: str | None = None

    @classmethod
    def capture(cls) -> SoftwareEnvironment:
        """Capture current environment."""
        import os
        import platform
        import sys

        env = cls(
            localgem_version=__version__,
            python_version=f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            os_name=platform.system().lower(),
            os_version=platform.release(),
            cpu_cores=os.cpu_count(),
        )

        # Try to get versions
        try:
            import cobra
            env.cobrapy_version = cobra.__version__
        except ImportError:
            pass

        try:
            import memote
            env.memote_version = memote.__version__
        except ImportError:
            pass

        # CPU info (Linux)
        try:
            with open("/proc/cpuinfo") as f:
                for line in f:
                    if line.startswith("model name"):
                        env.cpu_model = line.split(":")[1].strip()
                        break
        except (FileNotFoundError, PermissionError):
            pass

        # RAM info (Linux)
        try:
            with open("/proc/meminfo") as f:
                for line in f:
                    if line.startswith("MemTotal"):
                        kb = int(line.split()[1])
                        env.ram_gb = round(kb / 1024 / 1024, 1)
                        break
        except (FileNotFoundError, PermissionError):
            pass

        return env

    def to_dict(self) -> dict[str, Any]:
        return {
            "localgem_version": self.localgem_version,
            "python_version": self.python_version,
            "cobrapy_version": self.cobrapy_version,
            "memote_version": self.memote_version,
            "carveme_version": self.carveme_version,
            "gapseq_version": self.gapseq_version,
            "os_name": self.os_name,
            "os_version": self.os_version,
            "cpu_model": self.cpu_model,
            "cpu_cores": self.cpu_cores,
            "ram_gb": self.ram_gb,
            "solver_name": self.solver_name,
            "solver_version": self.solver_version,
        }


@dataclass
class ExperimentConfig:
    """Configuration for baseline vs agent experiment."""

    organism_name: str
    pipeline: Literal["carveme", "gapseq"]
    medium: str = "M9"
    gram: Literal["positive", "negative", "unknown"] = "unknown"

    # Agent configuration
    agent_families: list[str] = field(default_factory=lambda: ["exchange_bounds", "formula_charge"])
    max_changes_per_family: int | None = None

    # QC configuration
    run_memote: bool = True
    memote_skip_tests: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "organism_name": self.organism_name,
            "pipeline": self.pipeline,
            "medium": self.medium,
            "gram": self.gram,
            "agent_families": self.agent_families,
            "max_changes_per_family": self.max_changes_per_family,
            "run_memote": self.run_memote,
            "memote_skip_tests": self.memote_skip_tests,
        }


@dataclass
class BenchmarkBundle:
    """Complete reproducibility bundle for a benchmark run.

    Structure:
        bundle_dir/
        ├── manifest.json          # This bundle's metadata
        ├── config.yaml            # Experiment configuration
        ├── inputs/
        │   ├── proteome.faa       # Input proteome (copied)
        │   └── checksums.json     # Input checksums
        ├── reference_data/
        │   └── checksums.json     # Database checksums
        ├── outputs/
        │   ├── baseline/
        │   │   ├── model.xml      # Pre-patch model
        │   │   └── memote.json    # Pre-patch QC
        │   ├── agent/
        │   │   ├── model.xml      # Post-patch model
        │   │   ├── memote.json    # Post-patch QC
        │   │   └── patches/       # Applied patches
        │   ├── evaluation_records/
        │   │   └── *.json         # Per-family evaluation records
        │   └── checksums.json     # Output checksums
        └── README.md              # Human-readable summary
    """

    bundle_id: str
    created_at: str
    config: ExperimentConfig
    environment: SoftwareEnvironment

    input_checksums: InputChecksums = field(default_factory=InputChecksums)
    reference_checksums: ReferenceChecksums = field(default_factory=ReferenceChecksums)
    output_checksums: OutputChecksums = field(default_factory=OutputChecksums)

    # Results summary
    baseline_fba_objective: float | None = None
    agent_fba_objective: float | None = None
    baseline_memote_score: float | None = None
    agent_memote_score: float | None = None
    total_patches_applied: int = 0
    patches_by_family: dict[str, int] = field(default_factory=dict)

    # Runtime info
    total_runtime_seconds: float = 0.0
    build_time_seconds: float = 0.0
    qc_time_seconds: float = 0.0
    agent_time_seconds: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "bundle_version": "1.0",
            "bundle_id": self.bundle_id,
            "created_at": self.created_at,
            "config": self.config.to_dict(),
            "environment": self.environment.to_dict(),
            "checksums": {
                "inputs": self.input_checksums.to_dict(),
                "reference_data": self.reference_checksums.to_dict(),
                "outputs": self.output_checksums.to_dict(),
            },
            "results": {
                "baseline": {
                    "fba_objective": self.baseline_fba_objective,
                    "memote_score": self.baseline_memote_score,
                },
                "agent": {
                    "fba_objective": self.agent_fba_objective,
                    "memote_score": self.agent_memote_score,
                    "total_patches": self.total_patches_applied,
                    "patches_by_family": self.patches_by_family,
                },
                "delta": {
                    "fba_objective": (
                        self.agent_fba_objective - self.baseline_fba_objective
                        if self.agent_fba_objective is not None and self.baseline_fba_objective is not None
                        else None
                    ),
                    "memote_score": (
                        self.agent_memote_score - self.baseline_memote_score
                        if self.agent_memote_score is not None and self.baseline_memote_score is not None
                        else None
                    ),
                },
            },
            "runtime": {
                "total_seconds": self.total_runtime_seconds,
                "build_seconds": self.build_time_seconds,
                "qc_seconds": self.qc_time_seconds,
                "agent_seconds": self.agent_time_seconds,
            },
        }

    def save(self, bundle_dir: Path) -> None:
        """Save bundle manifest to directory."""
        manifest_path = bundle_dir / "manifest.json"
        manifest_path.write_text(json.dumps(self.to_dict(), indent=2))

        # Also save config as YAML for human readability
        config_path = bundle_dir / "config.yaml"
        config_path.write_text(yaml.dump(self.config.to_dict(), default_flow_style=False))

        # Generate README
        self._generate_readme(bundle_dir)

    def _generate_readme(self, bundle_dir: Path) -> None:
        """Generate human-readable README."""
        readme = f"""# Benchmark Bundle: {self.bundle_id}

Created: {self.created_at}
LocalGEM Version: {self.environment.localgem_version}

## Configuration

- Organism: {self.config.organism_name}
- Pipeline: {self.config.pipeline}
- Medium: {self.config.medium}
- Agent Families: {', '.join(self.config.agent_families)}

## Results Summary

### Baseline (No Patches)
- FBA Objective: {self.baseline_fba_objective:.4f if self.baseline_fba_objective else 'N/A'}
- MEMOTE Score: {self.baseline_memote_score:.2f if self.baseline_memote_score else 'N/A'}

### After Agent Patches
- FBA Objective: {self.agent_fba_objective:.4f if self.agent_fba_objective else 'N/A'}
- MEMOTE Score: {self.agent_memote_score:.2f if self.agent_memote_score else 'N/A'}
- Total Patches Applied: {self.total_patches_applied}

### Delta (Agent - Baseline)
- ΔFBA: {(self.agent_fba_objective - self.baseline_fba_objective):.4f if self.agent_fba_objective and self.baseline_fba_objective else 'N/A'}
- ΔMEMOTE: {(self.agent_memote_score - self.baseline_memote_score):.2f if self.agent_memote_score and self.baseline_memote_score else 'N/A'}

## Checksums

### Inputs
- Proteome: {self.input_checksums.proteome_fasta or 'N/A'}

### Reference Data
- Formula/Charge: {self.reference_checksums.formula_charge_reference or 'N/A'} (v{self.reference_checksums.formula_charge_version or 'N/A'})

### Outputs
- Model (pre): {self.output_checksums.model_sbml_pre or 'N/A'}
- Model (post): {self.output_checksums.model_sbml_post or 'N/A'}

## Reproduction

To reproduce this benchmark:

```bash
localgem benchmark run --bundle {bundle_dir}
```

Or manually:

```bash
# 1. Build model with {self.config.pipeline}
localgem run --input inputs/proteome.faa --pipeline {self.config.pipeline} --medium {self.config.medium}

# 2. Run QC (baseline)
localgem qc --model outputs/baseline/model.xml

# 3. Apply agent patches
localgem agent fix outputs/baseline/model.xml --family all --record outputs/evaluation_records/

# 4. Run QC (post-agent)
localgem qc --model outputs/agent/model.xml
```

## Files

```
{bundle_dir.name}/
├── manifest.json          # Machine-readable metadata
├── config.yaml            # Experiment configuration
├── inputs/
│   └── proteome.faa       # Input proteome
├── outputs/
│   ├── baseline/          # Pre-patch outputs
│   ├── agent/             # Post-patch outputs
│   └── evaluation_records/ # Agent evaluation JSONs
└── README.md              # This file
```
"""
        (bundle_dir / "README.md").write_text(readme)

    @classmethod
    def load(cls, bundle_dir: Path) -> BenchmarkBundle:
        """Load bundle from directory."""
        manifest_path = bundle_dir / "manifest.json"
        data = json.loads(manifest_path.read_text())

        config = ExperimentConfig(**data["config"])
        env_data = data["environment"]
        environment = SoftwareEnvironment(
            localgem_version=env_data["localgem_version"],
            python_version=env_data["python_version"],
            cobrapy_version=env_data.get("cobrapy_version"),
            memote_version=env_data.get("memote_version"),
            carveme_version=env_data.get("carveme_version"),
            gapseq_version=env_data.get("gapseq_version"),
            os_name=env_data.get("os_name"),
            os_version=env_data.get("os_version"),
            cpu_model=env_data.get("cpu_model"),
            cpu_cores=env_data.get("cpu_cores"),
            ram_gb=env_data.get("ram_gb"),
            solver_name=env_data.get("solver_name"),
            solver_version=env_data.get("solver_version"),
        )

        bundle = cls(
            bundle_id=data["bundle_id"],
            created_at=data["created_at"],
            config=config,
            environment=environment,
        )

        # Load checksums
        checksums = data.get("checksums", {})
        if "inputs" in checksums:
            bundle.input_checksums = InputChecksums(**checksums["inputs"])
        if "reference_data" in checksums:
            bundle.reference_checksums = ReferenceChecksums(**checksums["reference_data"])
        if "outputs" in checksums:
            bundle.output_checksums = OutputChecksums(**checksums["outputs"])

        # Load results
        results = data.get("results", {})
        baseline = results.get("baseline", {})
        bundle.baseline_fba_objective = baseline.get("fba_objective")
        bundle.baseline_memote_score = baseline.get("memote_score")

        agent = results.get("agent", {})
        bundle.agent_fba_objective = agent.get("fba_objective")
        bundle.agent_memote_score = agent.get("memote_score")
        bundle.total_patches_applied = agent.get("total_patches", 0)
        bundle.patches_by_family = agent.get("patches_by_family", {})

        # Load runtime
        runtime = data.get("runtime", {})
        bundle.total_runtime_seconds = runtime.get("total_seconds", 0)
        bundle.build_time_seconds = runtime.get("build_seconds", 0)
        bundle.qc_time_seconds = runtime.get("qc_seconds", 0)
        bundle.agent_time_seconds = runtime.get("agent_seconds", 0)

        return bundle


def create_bundle(
    output_dir: Path,
    config: ExperimentConfig,
    proteome_path: Path,
    bundle_id: str | None = None,
) -> tuple[BenchmarkBundle, Path]:
    """Create a new benchmark bundle directory structure.

    Args:
        output_dir: Parent directory for bundles
        config: Experiment configuration
        proteome_path: Path to input proteome FASTA
        bundle_id: Optional bundle ID (auto-generated if not provided)

    Returns:
        Tuple of (BenchmarkBundle, bundle_directory_path)
    """
    # Generate bundle ID
    if bundle_id is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        organism_slug = config.organism_name.replace(" ", "_")[:20]
        bundle_id = f"{organism_slug}_{config.pipeline}_{timestamp}"

    bundle_dir = output_dir / bundle_id
    bundle_dir.mkdir(parents=True, exist_ok=True)

    # Create directory structure
    (bundle_dir / "inputs").mkdir(exist_ok=True)
    (bundle_dir / "reference_data").mkdir(exist_ok=True)
    (bundle_dir / "outputs" / "baseline").mkdir(parents=True, exist_ok=True)
    (bundle_dir / "outputs" / "agent" / "patches").mkdir(parents=True, exist_ok=True)
    (bundle_dir / "outputs" / "evaluation_records").mkdir(parents=True, exist_ok=True)

    # Copy input proteome
    input_proteome = bundle_dir / "inputs" / "proteome.faa"
    shutil.copy2(proteome_path, input_proteome)

    # Compute input checksums
    input_checksums = InputChecksums(
        proteome_fasta=compute_sha256(input_proteome),
    )

    # Create bundle
    bundle = BenchmarkBundle(
        bundle_id=bundle_id,
        created_at=datetime.now(timezone.utc).isoformat(),
        config=config,
        environment=SoftwareEnvironment.capture(),
        input_checksums=input_checksums,
    )

    return bundle, bundle_dir


def load_bundle(bundle_dir: Path) -> BenchmarkBundle:
    """Load an existing benchmark bundle.

    Args:
        bundle_dir: Path to bundle directory

    Returns:
        Loaded BenchmarkBundle
    """
    return BenchmarkBundle.load(bundle_dir)
