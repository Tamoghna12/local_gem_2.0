"""Manifest schema for reproducibility and provenance tracking."""

from __future__ import annotations

import os
import platform
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator


class HostInfo(BaseModel):
    """Host system information for reproducibility."""

    os: str = Field(description="Operating system name")
    os_version: str = Field(description="OS kernel/version")
    cpu: str = Field(description="CPU model")
    cores: int = Field(description="Number of CPU cores")
    ram_gb: float = Field(description="Total RAM in GB")

    @classmethod
    def capture(cls) -> HostInfo:
        """Capture current host information."""

        # Get CPU info
        cpu = "unknown"
        try:
            with open("/proc/cpuinfo") as f:
                for line in f:
                    if line.startswith("model name"):
                        cpu = line.split(":")[1].strip()
                        break
        except (FileNotFoundError, PermissionError):
            pass

        # Get RAM info
        ram_gb = 0.0
        try:
            with open("/proc/meminfo") as f:
                for line in f:
                    if line.startswith("MemTotal"):
                        kb = int(line.split()[1])
                        ram_gb = round(kb / 1024 / 1024, 1)
                        break
        except (FileNotFoundError, PermissionError):
            pass

        return cls(
            os=platform.system().lower(),
            os_version=platform.release(),
            cpu=cpu,
            cores=os.cpu_count() or 1,
            ram_gb=ram_gb,
        )


class ManifestInput(BaseModel):
    """Input file information."""

    path: str = Field(description="Path to input file")
    sha256: str = Field(description="SHA256 checksum with prefix")
    type: Literal["fasta_nucleotide", "fasta_protein", "metadata", "media"] = Field(
        default="fasta_nucleotide",
        description="Input file type",
    )

    @field_validator("sha256")
    @classmethod
    def validate_checksum(cls, v: str) -> str:
        if not v.startswith("sha256:"):
            return f"sha256:{v}"
        return v


class ManifestParams(BaseModel):
    """Pipeline parameters."""

    pipelines: list[str] = Field(description="Pipelines to run")
    threads: int = Field(default=4, description="Number of threads")
    media: str | None = Field(default=None, description="Media preset or file")
    gram: Literal["positive", "negative", "unknown"] | None = Field(
        default=None,
        description="Gram staining status",
    )
    taxonomy: str | None = Field(default=None, description="Taxonomy string")


class SoftwareVersions(BaseModel):
    """Software version information."""

    localgem: str = Field(description="LocalGEM version")
    carveme: str | None = Field(default=None, description="CarveMe version")
    gapseq: str | None = Field(default=None, description="gapseq version")
    memote: str | None = Field(default=None, description="MEMOTE version")
    cobrapy: str | None = Field(default=None, description="COBRApy version")
    python: str = Field(description="Python version")

    @classmethod
    def capture(cls, pipelines: list[str] | None = None) -> SoftwareVersions:
        """Capture current software versions."""
        import sys

        from localgem import __version__

        versions: dict[str, str | None] = {
            "localgem": __version__,
            "python": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "carveme": None,
            "gapseq": None,
            "memote": None,
            "cobrapy": None,
        }

        # Try to get cobra version
        try:
            import cobra
            versions["cobrapy"] = cobra.__version__
        except ImportError:
            pass

        # Try to get memote version
        try:
            import memote
            versions["memote"] = memote.__version__
        except ImportError:
            pass

        return cls(**versions)


class SolverInfo(BaseModel):
    """Solver information."""

    name: Literal["scip", "glpk", "cbc", "cplex", "gurobi"] = Field(
        description="Solver name"
    )
    version: str | None = Field(default=None, description="Solver version")


class DatabaseInfo(BaseModel):
    """Database version and checksum information."""

    name: str = Field(description="Database name")
    version: str | None = Field(default=None, description="Database version")
    sha256: str = Field(description="Database checksum")
    path: str | None = Field(default=None, description="Local path")


class ModelMetrics(BaseModel):
    """Model quality metrics for GPR and network analysis."""

    num_reactions: int = Field(description="Total number of reactions")
    num_metabolites: int = Field(description="Total number of metabolites")
    num_genes: int = Field(description="Total number of genes in model")
    num_reactions_with_gpr: int = Field(description="Reactions with GPR rules")
    gpr_coverage: float = Field(description="Fraction of reactions with GPR (0-1)")
    num_exchange_reactions: int = Field(default=0, description="Exchange reactions")
    fba_objective: float | None = Field(default=None, description="FBA objective value")
    fba_status: str | None = Field(default=None, description="FBA solution status")


class ManifestOutput(BaseModel):
    """Output artifact information."""

    pipeline: str = Field(description="Pipeline that produced this output")
    model_sbml: str | None = Field(default=None, description="Path to SBML model")
    model_json: str | None = Field(default=None, description="Path to JSON model")
    model_sha256: str | None = Field(default=None, description="Model checksum")
    memote_html: str | None = Field(default=None, description="Path to MEMOTE HTML")
    memote_json: str | None = Field(default=None, description="Path to MEMOTE JSON")
    memote_score: float | None = Field(default=None, description="MEMOTE total score")
    metrics: ModelMetrics | None = Field(default=None, description="Model quality metrics")


class PatchRecord(BaseModel):
    """Record of an applied patch."""

    patch_file: str = Field(description="Path to the patch file")
    patch_sha256: str = Field(description="Patch file checksum")
    applied_at: str = Field(description="ISO-8601 timestamp")
    source_model_sha256: str = Field(description="Pre-patch model checksum")
    result_model_sha256: str = Field(description="Post-patch model checksum")


class LogsInfo(BaseModel):
    """Log file locations."""

    path: str = Field(default="logs/", description="Logs directory path")
    files: list[str] = Field(default_factory=list, description="Log file names")


class Manifest(BaseModel):
    """Complete run manifest for reproducibility."""

    run_id: str = Field(description="Unique run identifier")
    created_at: str = Field(description="ISO-8601 UTC timestamp")
    host: HostInfo = Field(description="Host system information")
    inputs: dict[str, ManifestInput] = Field(
        default_factory=dict,
        description="Input files",
    )
    params: ManifestParams = Field(description="Pipeline parameters")
    software: SoftwareVersions = Field(description="Software versions")
    solver: SolverInfo = Field(description="Solver information")
    databases: list[DatabaseInfo] = Field(
        default_factory=list,
        description="Databases used",
    )
    outputs: list[ManifestOutput] = Field(
        default_factory=list,
        description="Output artifacts",
    )
    patches: list[PatchRecord] = Field(
        default_factory=list,
        description="Applied patches",
    )
    logs: LogsInfo = Field(
        default_factory=LogsInfo,
        description="Log information",
    )

    @classmethod
    def create(
        cls,
        run_id: str,
        params: ManifestParams,
        solver_name: str = "glpk",
    ) -> Manifest:
        """Create a new manifest for a run."""
        return cls(
            run_id=run_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            host=HostInfo.capture(),
            params=params,
            software=SoftwareVersions.capture(params.pipelines),
            solver=SolverInfo(name=solver_name),  # type: ignore[arg-type]
        )

    def add_input(
        self,
        name: str,
        path: str,
        sha256: str,
        input_type: str = "fasta_nucleotide",
    ) -> None:
        """Add an input file to the manifest."""
        self.inputs[name] = ManifestInput(
            path=path,
            sha256=sha256,
            type=input_type,  # type: ignore[arg-type]
        )

    def add_output(self, output: ManifestOutput) -> None:
        """Add an output artifact to the manifest."""
        self.outputs.append(output)

    def add_database(self, db: DatabaseInfo) -> None:
        """Add a database to the manifest."""
        self.databases.append(db)

    def add_patch(self, patch: PatchRecord) -> None:
        """Record an applied patch."""
        self.patches.append(patch)

    def to_yaml(self) -> str:
        """Serialize manifest to YAML string."""
        data = self.model_dump(mode="json", exclude_none=True)
        return yaml.dump(data, default_flow_style=False, sort_keys=False, indent=2)

    def save(self, path: Path) -> None:
        """Save manifest to a YAML file."""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_yaml())

    @classmethod
    def load(cls, path: Path) -> Manifest:
        """Load manifest from a YAML file."""
        data = yaml.safe_load(path.read_text())
        return cls.model_validate(data)


def find_manifest(run_dir: Path) -> Path | None:
    """Find the manifest file in a run directory."""
    manifest_path = run_dir / "manifest.yml"
    if manifest_path.exists():
        return manifest_path

    # Also check for manifest.yaml
    manifest_path = run_dir / "manifest.yaml"
    if manifest_path.exists():
        return manifest_path

    return None
