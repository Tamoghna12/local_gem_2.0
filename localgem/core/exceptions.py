"""Domain-specific exception hierarchy for LocalGEM.

This module provides a structured exception hierarchy that categorizes errors
into domain-specific types, enabling proper error handling and clear error
messages throughout the codebase.

Exception hierarchy:
    LocalGEMError (base)
    ├── ModelError
    │   ├── ModelLoadError
    │   ├── ModelSaveError
    │   └── ModelValidationError
    ├── PatchError
    │   ├── PatchApplicationError
    │   ├── PatchValidationError
    │   └── PatchParseError
    ├── PipelineError
    │   ├── PipelineExecutionError
    │   ├── PipelineTimeoutError
    │   └── PipelineNotAvailableError
    ├── EvaluationError
    │   ├── MetricsComputationError
    │   └── SafetyCheckError
    └── ConfigurationError
"""

from __future__ import annotations

from typing import Any


class LocalGEMError(Exception):
    """Base exception for all LocalGEM errors.

    All domain-specific exceptions inherit from this class,
    allowing for broad exception handling when needed.
    """

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}

    def __str__(self) -> str:
        if self.details:
            detail_str = ", ".join(f"{k}={v}" for k, v in self.details.items())
            return f"{self.message} [{detail_str}]"
        return self.message


# =============================================================================
# Model Errors
# =============================================================================


class ModelError(LocalGEMError):
    """Base exception for model-related errors."""

    pass


class ModelLoadError(ModelError):
    """Raised when a model cannot be loaded from file.

    Common causes:
    - File not found
    - Invalid SBML/JSON format
    - Corrupted file
    """

    def __init__(self, path: str, reason: str, original_error: Exception | None = None):
        details = {"path": path}
        if original_error:
            details["original_error"] = str(original_error)
        super().__init__(f"Failed to load model from {path}: {reason}", details)
        self.path = path
        self.reason = reason
        self.original_error = original_error


class ModelSaveError(ModelError):
    """Raised when a model cannot be saved to file.

    Common causes:
    - Permission denied
    - Invalid path
    - Disk full
    """

    def __init__(self, path: str, reason: str, original_error: Exception | None = None):
        details = {"path": path}
        if original_error:
            details["original_error"] = str(original_error)
        super().__init__(f"Failed to save model to {path}: {reason}", details)
        self.path = path
        self.reason = reason
        self.original_error = original_error


class ModelValidationError(ModelError):
    """Raised when model validation fails.

    Common causes:
    - Missing required components (objective, exchange reactions)
    - Invalid stoichiometry
    - Orphan metabolites
    """

    def __init__(self, model_id: str, violations: list[str]):
        details = {"model_id": model_id, "violation_count": len(violations)}
        super().__init__(
            f"Model '{model_id}' validation failed: {len(violations)} violations",
            details,
        )
        self.model_id = model_id
        self.violations = violations


# =============================================================================
# Patch Errors
# =============================================================================


class PatchError(LocalGEMError):
    """Base exception for patch-related errors."""

    pass


class PatchApplicationError(PatchError):
    """Raised when a patch cannot be applied to a model.

    Common causes:
    - Target entity not found
    - Conflicting changes
    - Invalid operation
    """

    def __init__(
        self,
        operation: str,
        change_index: int,
        reason: str,
        original_error: Exception | None = None,
    ):
        details = {
            "operation": operation,
            "change_index": change_index,
        }
        if original_error:
            details["original_error"] = str(original_error)
        super().__init__(
            f"Failed to apply patch change {change_index} ({operation}): {reason}",
            details,
        )
        self.operation = operation
        self.change_index = change_index
        self.reason = reason
        self.original_error = original_error


class PatchValidationError(PatchError):
    """Raised when patch validation fails.

    Common causes:
    - Invalid schema
    - Missing required fields
    - Invalid operation type
    """

    def __init__(self, errors: list[str]):
        details = {"error_count": len(errors)}
        super().__init__(
            f"Patch validation failed: {len(errors)} errors",
            details,
        )
        self.errors = errors


class PatchParseError(PatchError):
    """Raised when patch parsing fails.

    Common causes:
    - Invalid YAML/JSON syntax
    - Unknown operation type
    - Type conversion error
    """

    def __init__(self, source: str, reason: str, original_error: Exception | None = None):
        details = {"source": source}
        if original_error:
            details["original_error"] = str(original_error)
        super().__init__(f"Failed to parse patch from {source}: {reason}", details)
        self.source = source
        self.reason = reason
        self.original_error = original_error


# =============================================================================
# Pipeline Errors
# =============================================================================


class PipelineError(LocalGEMError):
    """Base exception for pipeline-related errors."""

    pass


class PipelineExecutionError(PipelineError):
    """Raised when pipeline execution fails.

    Common causes:
    - External tool returned non-zero exit code
    - Missing dependencies
    - Invalid input files
    """

    def __init__(
        self,
        pipeline: str,
        stage: str,
        reason: str,
        returncode: int | None = None,
        stdout: str = "",
        stderr: str = "",
    ):
        details = {
            "pipeline": pipeline,
            "stage": stage,
        }
        if returncode is not None:
            details["returncode"] = returncode
        super().__init__(f"Pipeline {pipeline} failed at {stage}: {reason}", details)
        self.pipeline = pipeline
        self.stage = stage
        self.reason = reason
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class PipelineTimeoutError(PipelineError):
    """Raised when pipeline execution times out.

    Common causes:
    - Long-running operation
    - Infinite loop in external tool
    - System resource exhaustion
    """

    def __init__(self, pipeline: str, stage: str, timeout_seconds: int):
        details = {
            "pipeline": pipeline,
            "stage": stage,
            "timeout_seconds": timeout_seconds,
        }
        super().__init__(
            f"Pipeline {pipeline} timed out at {stage} after {timeout_seconds}s",
            details,
        )
        self.pipeline = pipeline
        self.stage = stage
        self.timeout_seconds = timeout_seconds


class PipelineNotAvailableError(PipelineError):
    """Raised when a pipeline tool is not installed.

    Common causes:
    - Tool not in PATH
    - Missing dependencies
    - Incompatible version
    """

    def __init__(self, pipeline: str, tool: str, suggestion: str = ""):
        details = {"pipeline": pipeline, "tool": tool}
        message = f"Pipeline {pipeline} not available: {tool} not found"
        if suggestion:
            message += f". {suggestion}"
            details["suggestion"] = suggestion
        super().__init__(message, details)
        self.pipeline = pipeline
        self.tool = tool
        self.suggestion = suggestion


# =============================================================================
# Evaluation Errors
# =============================================================================


class EvaluationError(LocalGEMError):
    """Base exception for evaluation-related errors."""

    pass


class MetricsComputationError(EvaluationError):
    """Raised when model metrics cannot be computed.

    Common causes:
    - FBA solver error
    - MEMOTE failure
    - Invalid model state
    """

    def __init__(
        self,
        metric: str,
        reason: str,
        original_error: Exception | None = None,
    ):
        details = {"metric": metric}
        if original_error:
            details["original_error"] = str(original_error)
        super().__init__(f"Failed to compute metric '{metric}': {reason}", details)
        self.metric = metric
        self.reason = reason
        self.original_error = original_error


class SafetyCheckError(EvaluationError):
    """Raised when a safety check cannot be performed.

    Common causes:
    - Required data not available
    - Computation error
    - Invalid model state
    """

    def __init__(
        self,
        check_name: str,
        reason: str,
        original_error: Exception | None = None,
    ):
        details = {"check_name": check_name}
        if original_error:
            details["original_error"] = str(original_error)
        super().__init__(f"Safety check '{check_name}' failed: {reason}", details)
        self.check_name = check_name
        self.reason = reason
        self.original_error = original_error


# =============================================================================
# Configuration Errors
# =============================================================================


class ConfigurationError(LocalGEMError):
    """Raised when configuration is invalid or missing.

    Common causes:
    - Missing required configuration
    - Invalid configuration value
    - Incompatible configuration combination
    """

    def __init__(self, config_key: str, reason: str, suggestion: str = ""):
        details = {"config_key": config_key}
        message = f"Configuration error for '{config_key}': {reason}"
        if suggestion:
            message += f". {suggestion}"
            details["suggestion"] = suggestion
        super().__init__(message, details)
        self.config_key = config_key
        self.reason = reason
        self.suggestion = suggestion
