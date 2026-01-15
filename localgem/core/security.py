"""Security utilities for input validation and path handling.

This module provides utilities to prevent common security vulnerabilities:
- Path traversal attacks (CWE-22)
- Command injection (CWE-78)
- Improper input validation (CWE-20)

References:
    OWASP Path Traversal: https://owasp.org/www-community/attacks/Path_Traversal
    CWE-22: https://cwe.mitre.org/data/definitions/22.html
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TypeVar

from localgem.core.logging import get_logger

logger = get_logger(__name__)

PathLike = TypeVar("PathLike", str, Path)


class PathValidationError(ValueError):
    """Raised when path validation fails due to security concerns."""

    pass


class InputValidationError(ValueError):
    """Raised when input validation fails."""

    pass


def validate_path_within_base(
    path: Path,
    base_dir: Path,
    *,
    must_exist: bool = False,
    allow_symlinks: bool = False,
) -> Path:
    """Validate that a path is contained within a base directory.

    Prevents directory traversal attacks by ensuring the resolved path
    is a subdirectory of the base directory.

    Args:
        path: The path to validate (can be relative or absolute).
        base_dir: The base directory that path must be within.
        must_exist: If True, the path must exist.
        allow_symlinks: If True, allows symlinks (less secure).

    Returns:
        The resolved, validated path.

    Raises:
        PathValidationError: If path escapes base_dir or other validation fails.
        FileNotFoundError: If must_exist=True and path doesn't exist.

    Example:
        >>> base = Path("/home/user/data")
        >>> validate_path_within_base(Path("../etc/passwd"), base)
        PathValidationError: Path escapes base directory

        >>> validate_path_within_base(Path("models/model.xml"), base)
        PosixPath('/home/user/data/models/model.xml')
    """
    # Resolve base_dir to absolute path
    base_resolved = base_dir.resolve()

    # Handle relative paths by joining with base
    if not path.is_absolute():
        path = base_resolved / path

    # Resolve the path (follows symlinks unless we block them)
    if allow_symlinks:
        resolved = path.resolve()
    else:
        # Check for symlinks in the path
        try:
            # Use strict=False to not require existence for resolution
            resolved = path.resolve(strict=must_exist)

            # Check each component for symlinks
            current = Path("/")
            for part in resolved.parts[1:]:  # Skip root
                current = current / part
                if current.exists() and current.is_symlink():
                    raise PathValidationError(
                        f"Symlinks not allowed in path: {current}"
                    )
        except OSError as e:
            raise PathValidationError(f"Invalid path: {e}")

    # Verify the resolved path is within base_dir
    try:
        resolved.relative_to(base_resolved)
    except ValueError:
        raise PathValidationError(
            f"Path '{path}' escapes base directory '{base_dir}'. "
            f"Resolved path: '{resolved}'"
        )

    # Check existence if required
    if must_exist and not resolved.exists():
        raise FileNotFoundError(f"Path does not exist: {resolved}")

    logger.debug(f"Path validated: {resolved} (within {base_resolved})")
    return resolved


def validate_filename(
    filename: str,
    *,
    allowed_extensions: set[str] | None = None,
    max_length: int = 255,
) -> str:
    """Validate a filename for safety.

    Checks for:
    - Path separators (directory traversal)
    - Null bytes
    - Reserved characters
    - Allowed extensions

    Args:
        filename: The filename to validate.
        allowed_extensions: Set of allowed extensions (e.g., {".xml", ".json"}).
                          If None, all extensions are allowed.
        max_length: Maximum filename length.

    Returns:
        The validated filename.

    Raises:
        InputValidationError: If filename is invalid.

    Example:
        >>> validate_filename("model.xml", allowed_extensions={".xml", ".json"})
        'model.xml'

        >>> validate_filename("../etc/passwd")
        InputValidationError: Filename contains path separators
    """
    if not filename:
        raise InputValidationError("Filename cannot be empty")

    # Check for null bytes
    if "\0" in filename:
        raise InputValidationError("Filename contains null bytes")

    # Check for path separators
    if "/" in filename or "\\" in filename:
        raise InputValidationError(
            "Filename contains path separators - possible traversal attempt"
        )

    # Check length
    if len(filename) > max_length:
        raise InputValidationError(
            f"Filename exceeds maximum length ({len(filename)} > {max_length})"
        )

    # Check for reserved characters (Windows compatibility)
    reserved_chars = '<>:"|?*'
    if any(c in filename for c in reserved_chars):
        raise InputValidationError(
            f"Filename contains reserved characters: {reserved_chars}"
        )

    # Check for reserved names (Windows)
    reserved_names = {
        "CON", "PRN", "AUX", "NUL",
        "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
        "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
    }
    name_part = filename.split(".")[0].upper()
    if name_part in reserved_names:
        raise InputValidationError(f"Filename uses reserved name: {name_part}")

    # Validate extension if specified
    if allowed_extensions is not None:
        ext = Path(filename).suffix.lower()
        if ext not in allowed_extensions:
            raise InputValidationError(
                f"Extension '{ext}' not in allowed list: {allowed_extensions}"
            )

    return filename


def sanitize_command_argument(value: str, *, allow_flags: bool = False) -> str:
    """Sanitize a value for use as a command argument.

    While using list-based subprocess calls prevents shell injection,
    this provides defense-in-depth by validating argument values.

    Args:
        value: The argument value to sanitize.
        allow_flags: If True, allows arguments starting with '-'.

    Returns:
        The validated argument.

    Raises:
        InputValidationError: If value contains dangerous patterns.

    Note:
        This is defense-in-depth. The primary protection is using
        subprocess.run() with a list of arguments, not shell=True.
    """
    if not value:
        raise InputValidationError("Command argument cannot be empty")

    # Check for null bytes
    if "\0" in value:
        raise InputValidationError("Argument contains null bytes")

    # Check for shell metacharacters (defense-in-depth)
    dangerous_chars = set(";|&$`\\!#~{}[]<>")
    found_dangerous = dangerous_chars.intersection(value)
    if found_dangerous:
        raise InputValidationError(
            f"Argument contains potentially dangerous characters: {found_dangerous}"
        )

    # Check for command substitution patterns
    if "$(" in value or "`" in value:
        raise InputValidationError("Argument contains command substitution pattern")

    # Check for flag injection if not allowed
    if not allow_flags and value.startswith("-"):
        raise InputValidationError(
            "Argument starts with '-' (possible flag injection). "
            "Use allow_flags=True if flags are expected."
        )

    return value


def validate_integer_argument(
    value: str | int,
    *,
    min_value: int | None = None,
    max_value: int | None = None,
    param_name: str = "value",
) -> int:
    """Validate and convert an integer argument.

    Args:
        value: The value to validate.
        min_value: Minimum allowed value (inclusive).
        max_value: Maximum allowed value (inclusive).
        param_name: Parameter name for error messages.

    Returns:
        The validated integer.

    Raises:
        InputValidationError: If validation fails.
    """
    try:
        int_value = int(value)
    except (ValueError, TypeError):
        raise InputValidationError(
            f"Invalid integer for {param_name}: {value}"
        )

    if min_value is not None and int_value < min_value:
        raise InputValidationError(
            f"{param_name} must be >= {min_value}, got {int_value}"
        )

    if max_value is not None and int_value > max_value:
        raise InputValidationError(
            f"{param_name} must be <= {max_value}, got {int_value}"
        )

    return int_value


def validate_path_for_subprocess(
    path: Path,
    *,
    must_exist: bool = True,
    allowed_extensions: set[str] | None = None,
    base_dir: Path | None = None,
) -> Path:
    """Validate and sanitize a path for use in subprocess commands.

    This function provides security for paths passed to external tools like
    CarveMe, gapseq, MEMOTE, etc. It prevents command injection via malicious
    filenames and path traversal attacks.

    Checks:
    1. Path exists (if must_exist=True)
    2. Path is within base_dir (if provided)
    3. No shell metacharacters in path components
    4. Extension is allowed (if specified)
    5. Path is resolved (no symlink tricks)

    Args:
        path: Path to validate.
        must_exist: If True, path must exist.
        allowed_extensions: Set of allowed extensions (e.g., {".fna", ".faa"}).
        base_dir: If provided, path must be within this directory.

    Returns:
        Resolved, validated path.

    Raises:
        PathValidationError: If path fails security checks.
        FileNotFoundError: If must_exist=True and path doesn't exist.

    Example:
        >>> validate_path_for_subprocess(Path("genome.fna"), must_exist=True)
        PosixPath('/home/user/data/genome.fna')

        >>> validate_path_for_subprocess(Path("; rm -rf /"))
        PathValidationError: Path contains unsafe characters
    """
    # Resolve to absolute path
    resolved = path.resolve()

    # Check existence
    if must_exist and not resolved.exists():
        raise FileNotFoundError(f"Path does not exist: {resolved}")

    # Check within base_dir if specified
    if base_dir is not None:
        base_resolved = base_dir.resolve()
        try:
            resolved.relative_to(base_resolved)
        except ValueError:
            raise PathValidationError(
                f"Path '{path}' escapes base directory '{base_dir}'"
            )

    # Check for dangerous characters in path string
    # These could be interpreted by shells if commands are misused
    path_str = str(resolved)
    dangerous_chars = set(";|&$`\\!#~{}[]<>'\"")
    found = dangerous_chars.intersection(path_str)
    if found:
        raise PathValidationError(
            f"Path contains potentially unsafe characters: {found}"
        )

    # Check for null bytes
    if "\0" in path_str:
        raise PathValidationError("Path contains null bytes")

    # Validate extension if specified
    if allowed_extensions is not None:
        ext = resolved.suffix.lower()
        if ext not in allowed_extensions:
            raise PathValidationError(
                f"Extension '{ext}' not allowed. Allowed: {allowed_extensions}"
            )

    # Check path length (filesystem limits)
    if len(path_str) > 4096:  # Linux PATH_MAX
        raise PathValidationError(
            f"Path exceeds maximum length: {len(path_str)} > 4096"
        )

    logger.debug(f"Path validated for subprocess: {resolved}")
    return resolved


def validate_identifier(
    value: str,
    *,
    pattern: str = r"^[a-zA-Z][a-zA-Z0-9_-]*$",
    max_length: int = 128,
    param_name: str = "identifier",
) -> str:
    """Validate a string identifier (model ID, run ID, etc.).

    Args:
        value: The identifier to validate.
        pattern: Regex pattern the identifier must match.
        max_length: Maximum allowed length.
        param_name: Parameter name for error messages.

    Returns:
        The validated identifier.

    Raises:
        InputValidationError: If validation fails.
    """
    if not value:
        raise InputValidationError(f"{param_name} cannot be empty")

    if len(value) > max_length:
        raise InputValidationError(
            f"{param_name} exceeds max length ({len(value)} > {max_length})"
        )

    if not re.match(pattern, value):
        raise InputValidationError(
            f"{param_name} contains invalid characters. "
            f"Must match pattern: {pattern}"
        )

    return value
