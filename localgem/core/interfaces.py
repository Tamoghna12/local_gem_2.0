"""Core interfaces for decoupling modules and preventing circular dependencies."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Protocol, Type, runtime_checkable


@runtime_checkable
class PipelineResult(Protocol):
    """Protocol for pipeline execution results."""
    success: bool
    model_path: Path | None
    error: str | None
    duration_seconds: float


class PipelineAdapter(ABC):
    """Abstract base class for all metabolic reconstruction pipelines."""

    @property
    @abstractmethod
    def name(self) -> str:
        """The unique name of the pipeline."""
        pass

    @abstractmethod
    def run(
        self,
        fasta: Path,
        output_dir: Path,
        **kwargs: Any,
    ) -> Any:  # Returns PipelineResult
        """Run the reconstruction pipeline."""
        pass

    @abstractmethod
    def get_version(self) -> str:
        """Get the version of the underlying tool."""
        pass


class IPipelineRegistry(ABC):
    """Interface for pipeline registration and lookup."""

    @abstractmethod
    def get_pipeline_class(self, name: str) -> Type[PipelineAdapter]:
        """Get pipeline class by name."""
        pass

    @abstractmethod
    def list_pipelines(self) -> list[str]:
        """List available pipeline names."""
        pass
