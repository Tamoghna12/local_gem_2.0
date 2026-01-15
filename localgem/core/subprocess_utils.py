"""Subprocess utilities for safe command execution.

This module provides utilities for safely executing external commands
with consistent error handling, timeouts, and logging.

Security considerations:
- Always uses list-based command arguments (no shell=True)
- Validates command arguments before execution
- Provides consistent timeout handling
- Logs command execution for audit trails

References:
    CWE-78 (OS Command Injection): https://cwe.mitre.org/data/definitions/78.html
    Python subprocess security: https://docs.python.org/3/library/subprocess.html#security-considerations
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from localgem.core.logging import get_logger

logger = get_logger(__name__)


class CommandExecutionError(Exception):
    """Raised when command execution fails."""

    def __init__(
        self,
        message: str,
        returncode: int | None = None,
        stdout: str = "",
        stderr: str = "",
    ):
        super().__init__(message)
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class CommandTimeoutError(CommandExecutionError):
    """Raised when command execution times out."""

    pass


class CommandNotFoundError(CommandExecutionError):
    """Raised when command is not found."""

    pass


@dataclass
class CommandResult:
    """Result of a command execution."""

    success: bool
    returncode: int
    stdout: str = ""
    stderr: str = ""
    command: list[str] = field(default_factory=list)
    duration_seconds: float = 0.0


def run_command(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    timeout: int = 120,
    env: dict[str, str] | None = None,
    capture_output: bool = True,
    check: bool = False,
) -> CommandResult:
    """Execute a command safely with list-based arguments.

    Args:
        cmd: Command and arguments as a list (NEVER use shell=True).
        cwd: Working directory for command execution.
        timeout: Timeout in seconds.
        env: Environment variables (merged with current environment).
        capture_output: Whether to capture stdout/stderr.
        check: If True, raise CommandExecutionError on non-zero exit.

    Returns:
        CommandResult with execution details.

    Raises:
        CommandTimeoutError: If command exceeds timeout.
        CommandExecutionError: If check=True and command fails.
        CommandNotFoundError: If command is not found.

    Example:
        >>> result = run_command(["gapseq", "--version"], timeout=10)
        >>> if result.success:
        ...     print(result.stdout)
    """
    import os
    import time

    # Validate command is a list (critical security check)
    if not isinstance(cmd, list):
        raise TypeError(
            "Command must be a list of strings, not a string. "
            "Never use shell=True for security reasons."
        )

    if not cmd:
        raise ValueError("Command list cannot be empty")

    # Merge environment if provided
    run_env = None
    if env:
        run_env = os.environ.copy()
        run_env.update(env)

    start_time = time.time()

    logger.debug(f"Executing command: {' '.join(cmd)}")

    try:
        result = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=capture_output,
            text=True,
            timeout=timeout,
            env=run_env,
            # CRITICAL: Never use shell=True
        )

        duration = time.time() - start_time

        cmd_result = CommandResult(
            success=result.returncode == 0,
            returncode=result.returncode,
            stdout=result.stdout if capture_output else "",
            stderr=result.stderr if capture_output else "",
            command=cmd,
            duration_seconds=duration,
        )

        if check and not cmd_result.success:
            raise CommandExecutionError(
                f"Command failed with exit code {result.returncode}: {cmd[0]}",
                returncode=result.returncode,
                stdout=cmd_result.stdout,
                stderr=cmd_result.stderr,
            )

        return cmd_result

    except subprocess.TimeoutExpired as e:
        raise CommandTimeoutError(
            f"Command timed out after {timeout}s: {cmd[0]}",
            stdout=e.stdout or "" if hasattr(e, "stdout") else "",
            stderr=e.stderr or "" if hasattr(e, "stderr") else "",
        )

    except FileNotFoundError:
        raise CommandNotFoundError(
            f"Command not found: {cmd[0]}"
        )


def get_command_version(
    cmd: list[str],
    *,
    timeout: int = 10,
    version_pattern: str | None = None,
) -> str:
    """Get version string from a command.

    This is a utility function to reduce duplication across pipelines.

    Args:
        cmd: Command to run (e.g., ["gapseq", "--version"]).
        timeout: Timeout in seconds.
        version_pattern: Regex pattern to extract version (optional).

    Returns:
        Version string, or "unknown" if not available.

    Example:
        >>> get_command_version(["carve", "--version"])
        'carve 1.5.1'

        >>> get_command_version(["gapseq", "--version"])
        'gapseq version 1.2'
    """
    import re

    try:
        result = run_command(cmd, timeout=timeout)

        # Get output from stdout or stderr
        output = (result.stdout or result.stderr).strip()

        if not output:
            return "unknown"

        # Extract version using pattern if provided
        if version_pattern:
            match = re.search(version_pattern, output)
            if match:
                return match.group(1) if match.groups() else match.group(0)

        # Take first line, truncated
        first_line = output.split("\n")[0]
        return first_line[:60]

    except (CommandExecutionError, CommandTimeoutError, CommandNotFoundError):
        return "unknown"


def check_command_available(command: str) -> bool:
    """Check if a command is available in PATH.

    Args:
        command: Command name to check.

    Returns:
        True if command is found in PATH.
    """
    return shutil.which(command) is not None


def get_command_path(command: str) -> Path | None:
    """Get the full path to a command.

    Args:
        command: Command name to find.

    Returns:
        Path to command, or None if not found.
    """
    path = shutil.which(command)
    return Path(path) if path else None


def validate_command_exists(command: str) -> Path:
    """Validate that a command exists and return its path.

    Args:
        command: Command name to validate.

    Returns:
        Path to command.

    Raises:
        CommandNotFoundError: If command is not found.
    """
    path = get_command_path(command)
    if path is None:
        raise CommandNotFoundError(f"Command not found: {command}")
    return path
