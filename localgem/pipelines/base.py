"""Base class for pipeline adapters.

This module provides the abstract base class for pipeline adapters that wrap
external reconstruction tools. All adapters perform input validation including
security checks to prevent command injection.

Security:
    - All paths are validated before use in subprocess calls
    - No shell metacharacters allowed in paths
    - Paths are resolved to prevent symlink attacks
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from localgem.core.security import (
    PathValidationError,
    validate_path_for_subprocess,
)


@dataclass
class PipelineResult:
    """Result of a pipeline run."""

    success: bool
    model_path: Path | None = None
    error: str | None = None
    warnings: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    stdout: str = ""
    stderr: str = ""
    return_code: int | None = None
    duration_seconds: float = 0.0


class PipelineAdapter(ABC):
    """Abstract base class for pipeline adapters.

    Pipeline adapters wrap external reconstruction tools (CarveMe, gapseq)
    and provide a consistent interface for running reconstructions.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the pipeline name."""
        ...

    @abstractmethod
    def run(
        self,
        fasta: Path,
        output_dir: Path,
        *,
        media: str | None = None,
        threads: int = 4,
        gram: str | None = None,
        taxonomy: str | None = None,
        **kwargs: Any,
    ) -> PipelineResult:
        """Run the reconstruction pipeline.

        Args:
            fasta: Path to input FASTA file.
            output_dir: Directory for output files.
            media: Media preset or file path.
            threads: Number of threads to use.
            gram: Gram staining status (positive/negative/unknown).
            taxonomy: Taxonomy string for the organism.
            **kwargs: Additional pipeline-specific options.

        Returns:
            PipelineResult with success status and output paths.
        """
        ...

    @abstractmethod
    def get_version(self) -> str:
        """Get the version of the underlying tool.

        Returns:
            Version string, or "unknown" if not available.
        """
        ...

    @abstractmethod
    def get_db_requirements(self) -> list[str]:
        """Get required database names.

        Returns:
            List of database names required by this pipeline.
        """
        ...

    @abstractmethod
    def is_available(self) -> bool:
        """Check if the pipeline tool is available.

        Returns:
            True if the tool is installed and runnable.
        """
        ...

    def validate_input(self, fasta: Path) -> list[str]:
        """Validate the input FASTA file including security checks.

        Performs both logical validation (file exists, correct extension)
        and security validation (no shell metacharacters, safe for subprocess).

        Args:
            fasta: Path to FASTA file.

        Returns:
            List of validation error messages (empty if valid).

        Security:
            This method validates paths for safe use in subprocess calls.
            Paths containing shell metacharacters (;|&$`etc) are rejected.
        """
        errors = []

        # Security validation first - prevents command injection
        valid_extensions = {".fna", ".fa", ".fasta", ".faa"}
        try:
            validate_path_for_subprocess(
                fasta,
                must_exist=True,
                allowed_extensions=valid_extensions,
            )
        except PathValidationError as e:
            errors.append(f"Security validation failed: {e}")
            return errors
        except FileNotFoundError:
            errors.append(f"FASTA file not found: {fasta}")
            return errors

        if not fasta.is_file():
            errors.append(f"FASTA path is not a file: {fasta}")
            return errors

        # Check file is not empty
        if fasta.stat().st_size == 0:
            errors.append("FASTA file is empty")

        return errors

    def prepare_output_dir(self, output_dir: Path) -> None:
        """Prepare the output directory.

        Args:
            output_dir: Directory for output files.
        """
        output_dir.mkdir(parents=True, exist_ok=True)
