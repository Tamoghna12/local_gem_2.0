"""Global configuration for LocalGEM."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class LocalGEMConfig(BaseSettings):
    """Configuration settings for LocalGEM.

    Settings are loaded from environment variables with LOCALGEM_ prefix,
    or from a .env file if present.
    """

    model_config = SettingsConfigDict(
        env_prefix="LOCALGEM_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Directories
    data_dir: Path = Field(
        default_factory=lambda: Path.home() / ".local" / "share" / "localgem",
        description="Base directory for LocalGEM data (databases, runs)",
    )
    runs_dir: Path | None = Field(
        default=None,
        description="Directory for run outputs. Defaults to data_dir/runs",
    )
    db_dir: Path | None = Field(
        default=None,
        description="Directory for databases. Defaults to data_dir/databases",
    )
    cache_dir: Path | None = Field(
        default=None,
        description="Directory for cache. Defaults to data_dir/cache",
    )

    # Execution
    threads: int = Field(
        default=4,
        ge=1,
        description="Default number of threads for parallel operations",
    )
    solver: Literal["scip", "glpk", "cbc", "cplex", "gurobi"] = Field(
        default="glpk",
        description="LP/MILP solver to use",
    )

    # Agent
    llm_model_path: Path | None = Field(
        default=None,
        description="Path to the local LLM model file (GGUF format)",
    )
    llm_context_size: int = Field(
        default=4096,
        description="Context window size for the local LLM",
    )
    llm_max_tokens: int = Field(
        default=2048,
        description="Maximum tokens for LLM generation",
    )

    # Logging
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO",
        description="Logging level",
    )
    log_format: Literal["text", "json"] = Field(
        default="text",
        description="Log output format",
    )

    @property
    def effective_data_dir(self) -> Path:
        """Get the effective data directory."""
        return self.data_dir

    @property
    def effective_runs_dir(self) -> Path:
        """Get the effective runs directory."""
        return self.runs_dir or (self.data_dir / "runs")

    @property
    def effective_db_dir(self) -> Path:
        """Get the effective database directory."""
        return self.db_dir or (self.data_dir / "databases")

    @property
    def effective_cache_dir(self) -> Path:
        """Get the effective cache directory."""
        return self.cache_dir or (self.data_dir / "cache")

    def ensure_directories(self) -> None:
        """Create all required directories if they don't exist."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.effective_runs_dir.mkdir(parents=True, exist_ok=True)
        self.effective_db_dir.mkdir(parents=True, exist_ok=True)
        self.effective_cache_dir.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_config() -> LocalGEMConfig:
    """Get the global LocalGEM configuration (cached)."""
    return LocalGEMConfig()


def get_run_dir(run_id: str) -> Path:
    """Get the directory for a specific run."""
    config = get_config()
    return config.effective_runs_dir / run_id


def generate_run_id(sample_id: str | None = None) -> str:
    """Generate a unique run ID based on timestamp and optional sample ID.

    Format: YYYY-MM-DDTHH-MM-SS_<sample_id or 'run'>
    """
    from datetime import datetime, timezone

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S")
    suffix = sample_id or "run"
    # Sanitize suffix to be filesystem-safe
    suffix = "".join(c if c.isalnum() or c in "-_" else "_" for c in suffix)
    return f"{timestamp}_{suffix}"


# Media presets for model reconstruction
MEDIA_PRESETS: dict[str, str] = {
    "minimal": "M9 minimal medium",
    "complete": "Complete/rich medium with all nutrients",
    "lb": "Lysogeny broth (LB)",
    "m9": "M9 minimal medium with glucose",
    "defined": "Defined minimal medium",
}
