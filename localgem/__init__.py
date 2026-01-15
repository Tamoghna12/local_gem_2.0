"""LocalGEM: Stochasticity-Aware Genome-Scale Metabolic Model Reconstruction

This package provides production-ready tools for generating genome-scale metabolic models
(GEMs) from protein FASTA inputs, with built-in stochasticity detection and
reproducibility auditing.
"""

__version__ = "2.0.0"
__author__ = "LocalGEM Contributors"

from localgem.core.config import LocalGEMConfig, get_config
import localgem.audit
import localgem.benchmark
import localgem.compare
import localgem.validation
import localgem.pipelines

__all__ = [
    "__version__",
    "__author__",
    "get_config",
    "LocalGEMConfig",
    "audit",
    "benchmark",
    "compare",
    "validation",
    "pipelines",
]
