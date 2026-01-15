"""Structured logging setup for LocalGEM."""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.logging import RichHandler

# Default console for Rich output
console = Console(stderr=True)


class JSONFormatter(logging.Formatter):
    """JSON log formatter for structured logging."""

    def format(self, record: logging.LogRecord) -> str:
        log_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Add extra fields
        if hasattr(record, "run_id"):
            log_entry["run_id"] = record.run_id
        if hasattr(record, "pipeline"):
            log_entry["pipeline"] = record.pipeline
        if hasattr(record, "step"):
            log_entry["step"] = record.step

        # Add exception info if present
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_entry)


class LocalGEMLogger:
    """Logger wrapper with context support."""

    def __init__(
        self,
        name: str = "localgem",
        *,
        run_id: str | None = None,
        pipeline: str | None = None,
    ):
        self.logger = logging.getLogger(name)
        self.run_id = run_id
        self.pipeline = pipeline

    def _log(
        self,
        level: int,
        msg: str,
        *args: Any,
        step: str | None = None,
        **kwargs: Any,
    ) -> None:
        extra = {
            "run_id": self.run_id,
            "pipeline": self.pipeline,
            "step": step,
        }
        self.logger.log(level, msg, *args, extra=extra, **kwargs)

    def debug(self, msg: str, *args: Any, **kwargs: Any) -> None:
        self._log(logging.DEBUG, msg, *args, **kwargs)

    def info(self, msg: str, *args: Any, **kwargs: Any) -> None:
        self._log(logging.INFO, msg, *args, **kwargs)

    def warning(self, msg: str, *args: Any, **kwargs: Any) -> None:
        self._log(logging.WARNING, msg, *args, **kwargs)

    def error(self, msg: str, *args: Any, **kwargs: Any) -> None:
        self._log(logging.ERROR, msg, *args, **kwargs)

    def exception(self, msg: str, *args: Any, **kwargs: Any) -> None:
        self._log(logging.ERROR, msg, *args, exc_info=True, **kwargs)

    def with_context(
        self,
        *,
        run_id: str | None = None,
        pipeline: str | None = None,
    ) -> LocalGEMLogger:
        """Create a new logger with additional context."""
        return LocalGEMLogger(
            self.logger.name,
            run_id=run_id or self.run_id,
            pipeline=pipeline or self.pipeline,
        )


def setup_logging(
    *,
    level: str = "INFO",
    log_format: str = "text",
    log_file: Path | None = None,
) -> None:
    """Set up logging for LocalGEM.

    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR).
        log_format: Output format ('text' for human-readable, 'json' for structured).
        log_file: Optional file path for log output.
    """
    root_logger = logging.getLogger("localgem")
    root_logger.setLevel(getattr(logging, level.upper()))

    # Remove existing handlers
    root_logger.handlers.clear()

    if log_format == "json":
        # JSON formatter for structured logs
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(JSONFormatter())
    else:
        # Rich handler for pretty console output
        handler = RichHandler(
            console=console,
            show_time=True,
            show_path=False,
            rich_tracebacks=True,
            tracebacks_show_locals=False,
        )

    root_logger.addHandler(handler)

    # Add file handler if specified
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(JSONFormatter())
        root_logger.addHandler(file_handler)


def get_logger(
    name: str = "localgem",
    *,
    run_id: str | None = None,
    pipeline: str | None = None,
) -> LocalGEMLogger:
    """Get a LocalGEM logger with optional context.

    Args:
        name: Logger name.
        run_id: Run ID for context.
        pipeline: Pipeline name for context.

    Returns:
        Configured LocalGEMLogger instance.
    """
    return LocalGEMLogger(name, run_id=run_id, pipeline=pipeline)


def setup_run_logging(run_dir: Path, run_id: str) -> Path:
    """Set up logging for a specific run.

    Creates a log directory and configures file logging.

    Args:
        run_dir: Path to the run directory.
        run_id: Run identifier.

    Returns:
        Path to the log file.
    """
    log_dir = run_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    log_file = log_dir / "localgem.log"

    logger = logging.getLogger("localgem")

    file_handler = logging.FileHandler(log_file)
    file_handler.setFormatter(JSONFormatter())
    logger.addHandler(file_handler)

    return log_file
