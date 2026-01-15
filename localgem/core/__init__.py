"""Core utilities for LocalGEM."""

from localgem.core.checksums import compute_sha256, verify_checksum
from localgem.core.config import LocalGEMConfig, get_config
from localgem.core.manifest import Manifest, ManifestInput, ManifestOutput
from localgem.core.model_io import (
    ModelLoadError,
    ModelSaveError,
    load_model,
    save_model,
)
from localgem.core.security import (
    InputValidationError,
    PathValidationError,
    sanitize_command_argument,
    validate_filename,
    validate_path_within_base,
)
from localgem.core.subprocess_utils import (
    CommandExecutionError,
    CommandNotFoundError,
    CommandResult,
    CommandTimeoutError,
    check_command_available,
    get_command_version,
    run_command,
)

__all__ = [
    # Config
    "get_config",
    "LocalGEMConfig",
    # Checksums
    "compute_sha256",
    "verify_checksum",
    # Manifest
    "Manifest",
    "ManifestInput",
    "ManifestOutput",
    # Model I/O
    "load_model",
    "save_model",
    "ModelLoadError",
    "ModelSaveError",
    # Security
    "validate_path_within_base",
    "validate_filename",
    "sanitize_command_argument",
    "PathValidationError",
    "InputValidationError",
    # Subprocess utilities
    "run_command",
    "get_command_version",
    "check_command_available",
    "CommandResult",
    "CommandExecutionError",
    "CommandTimeoutError",
    "CommandNotFoundError",
]
