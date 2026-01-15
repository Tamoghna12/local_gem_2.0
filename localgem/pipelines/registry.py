"""Pipeline registry for dependency injection."""

from __future__ import annotations

from typing import Type

from localgem.pipelines.base import PipelineAdapter
from localgem.pipelines.carveme import CarveMe
from localgem.pipelines.gapseq import Gapseq

_PIPELINES: dict[str, Type[PipelineAdapter]] = {
    "carveme": CarveMe,
    "gapseq": Gapseq,
}

def get_pipeline_class(name: str) -> Type[PipelineAdapter]:
    """Get pipeline class by name."""
    name = name.lower()
    if name not in _PIPELINES:
        raise ValueError(f"Unknown pipeline: {name}")
    return _PIPELINES[name]

def get_available_pipelines() -> list[str]:
    """Get list of available pipeline names."""
    return list(_PIPELINES.keys())
