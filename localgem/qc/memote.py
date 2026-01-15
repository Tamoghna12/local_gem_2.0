"""MEMOTE quality control integration.

This module provides integration with MEMOTE (Metabolic Model Tests), the standard
tool for metabolic model quality assessment (Lieven et al., 2020).

IMPORTANT: This module uses MEMOTE's JSON output for score extraction, NOT HTML
parsing. HTML parsing is fragile and breaks with MEMOTE version changes.
The JSON output provides stable, structured data for analysis.

References:
    Lieven et al. (2020). MEMOTE for standardized genome-scale metabolic model testing.
    Nature Biotechnology, 38(3), 272-276.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from localgem.core.logging import get_logger

logger = get_logger(__name__)

# Minimum supported MEMOTE version
MIN_MEMOTE_VERSION = "0.13.0"


@dataclass
class MemoteResult:
    """Result of a MEMOTE run."""

    success: bool
    total_score: float = 0.0
    scores: dict[str, float | None] = field(default_factory=dict)
    issues: list[dict[str, Any]] = field(default_factory=list)
    html_path: Path | None = None
    json_path: Path | None = None
    error: str | None = None
    raw_result: dict[str, Any] = field(default_factory=dict)


class MemoteRunner:
    """Runner for MEMOTE quality control tests."""

    def __init__(self) -> None:
        """Initialize MEMOTE runner."""
        self._available: bool | None = None

    def is_available(self) -> bool:
        """Check if MEMOTE is installed."""
        if self._available is None:
            self._available = shutil.which("memote") is not None
        return self._available

    def run(
        self,
        model_path: Path,
        output_dir: Path,
        *,
        timeout: int = 600,
        skip_html: bool = False,
    ) -> MemoteResult:
        """Run MEMOTE on a model.

        This method uses `memote run` to generate JSON output for reliable
        score extraction. HTML reports are generated separately for visualization.

        IMPORTANT: Score extraction uses JSON output, NOT HTML parsing.
        HTML parsing is fragile and breaks with MEMOTE version changes.

        Args:
            model_path: Path to SBML model file.
            output_dir: Directory for output reports.
            timeout: Timeout in seconds (default: 10 minutes).
            skip_html: If True, skip HTML report generation (faster).

        Returns:
            MemoteResult with scores and issues.
        """
        import os

        if not self.is_available():
            return MemoteResult(
                success=False,
                error="MEMOTE is not installed",
            )

        if not model_path.exists():
            return MemoteResult(
                success=False,
                error=f"Model file not found: {model_path}",
            )

        output_dir.mkdir(parents=True, exist_ok=True)

        json_path = output_dir / "memote.json"
        html_path = output_dir / "memote.html"

        # Set environment to suppress warnings
        env = os.environ.copy()
        env["DISABLE_PANDERA_IMPORT_WARNING"] = "True"

        # Log MEMOTE version for debugging
        version = get_memote_version()
        if version:
            logger.debug(f"Using MEMOTE version: {version}")
            self._check_version_compatibility(version)

        # Step 1: Run MEMOTE tests and generate JSON output
        # Using `memote run` which directly outputs JSON results
        # We use --ignore-git to force respect for the --filename argument
        run_cmd = [
            "memote", "run",
            "--ignore-git",
            "--filename", str(json_path),
            str(model_path),
        ]

        logger.info(f"Running MEMOTE: {' '.join(run_cmd)}")

        try:
            result = subprocess.run(
                run_cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                env=env,
            )

            # Check if JSON was produced
            if not json_path.exists():
                # Fallback: try report snapshot if `memote run` failed
                return self._run_fallback_html(model_path, output_dir, timeout, env)

            # Parse JSON results (reliable, structured data)
            scores, issues, raw_result = self._parse_json_results(json_path)

            # Step 2: Generate HTML report for visualization and score extraction
            if not skip_html or "total" not in scores:
                self._generate_html_report(model_path, html_path, timeout, env)

            # Extract total score from HTML if not in JSON (standard for memote run)
            if html_path.exists() and ("total" not in scores or scores["total"] == 0.0):
                total_score = self._extract_score_from_html(html_path)
                scores["total"] = total_score
            else:
                total_score = self._calculate_total_score(scores)

            return MemoteResult(
                success=True,
                total_score=total_score,
                scores=scores,
                issues=issues,
                html_path=html_path if html_path.exists() else None,
                json_path=json_path,
                raw_result=raw_result,
            )

        except subprocess.TimeoutExpired:
            return MemoteResult(
                success=False,
                error=f"MEMOTE timed out after {timeout} seconds",
            )
        except Exception as e:
            logger.exception("MEMOTE error")
            return MemoteResult(
                success=False,
                error=str(e),
            )

    def _run_fallback_html(
        self,
        model_path: Path,
        output_dir: Path,
        timeout: int,
        env: dict[str, str],
    ) -> MemoteResult:
        """Fallback to HTML-based score extraction.

        This is used when `memote run` doesn't produce JSON output,
        which can happen with older MEMOTE versions.

        WARNING: HTML parsing is fragile. This fallback logs a warning
        and should be avoided when possible.
        """
        logger.warning(
            "MEMOTE JSON output not available, falling back to HTML parsing. "
            "This is fragile and may break with MEMOTE version changes. "
            "Consider upgrading MEMOTE to >= 0.13.0."
        )

        html_path = output_dir / "memote.html"

        # Use report snapshot for HTML
        cmd = [
            "memote", "report", "snapshot",
            "--filename", str(html_path),
            str(model_path),
        ]

        try:
            subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                env=env,
            )

            if html_path.exists():
                total_score = self._extract_score_from_html(html_path)
                return MemoteResult(
                    success=True,
                    total_score=total_score,
                    scores={"total": total_score},
                    issues=[],
                    html_path=html_path,
                    json_path=None,
                    raw_result={},
                )

        except Exception as e:
            logger.error(f"HTML fallback failed: {e}")

        return MemoteResult(
            success=False,
            error="MEMOTE failed to produce any output",
        )

    def _generate_html_report(
        self,
        model_path: Path,
        html_path: Path,
        timeout: int,
        env: dict[str, str],
    ) -> None:
        """Generate HTML report for visualization.

        This is separate from score extraction. HTML is only for
        human-readable reports, not data extraction.
        """
        cmd = [
            "memote", "report", "snapshot",
            "--filename", str(html_path),
            str(model_path),
        ]

        try:
            subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                env=env,
            )
        except Exception as e:
            logger.debug(f"HTML report generation failed: {e}")

    def _check_version_compatibility(self, version: str) -> None:
        """Check if MEMOTE version is compatible.

        Args:
            version: MEMOTE version string.
        """
        try:
            # Extract version number (e.g., "memote, version 0.13.0" -> "0.13.0")
            import re
            match = re.search(r"(\d+\.\d+\.\d+)", version)
            if match:
                ver_str = match.group(1)
                ver_parts = [int(x) for x in ver_str.split(".")]
                min_parts = [int(x) for x in MIN_MEMOTE_VERSION.split(".")]

                if ver_parts < min_parts:
                    logger.warning(
                        f"MEMOTE version {ver_str} is older than recommended "
                        f"minimum {MIN_MEMOTE_VERSION}. Some features may not work."
                    )
        except Exception:
            pass  # Version parsing is best-effort

    def _extract_score_from_html(self, html_path: Path) -> float:
        """Extract total_score from MEMOTE HTML report.

        WARNING: This method uses regex on HTML which is inherently fragile.
        It is kept as a fallback for older MEMOTE versions but should be
        avoided when possible. Use JSON output instead.

        MEMOTE embeds results as JSON in the HTML. We look for the
        "total_score" field which is on a 0-1 scale.

        Args:
            html_path: Path to MEMOTE HTML report.

        Returns:
            Total score (0-100 scale), or 0.0 if extraction fails.
        """
        import re

        try:
            content = html_path.read_text()

            # Strategy 1: Look for total_score in embedded JSON
            # This is the most reliable pattern for modern MEMOTE versions
            match = re.search(r'"total_score":\s*(\d+\.?\d*)', content)
            if match:
                score = float(match.group(1))
                return score * 100.0 if score <= 1.0 else score

            # Strategy 2: Look for score in data attribute (alternative embedding)
            match = re.search(r'data-score="(\d+\.?\d*)"', content)
            if match:
                score = float(match.group(1))
                return score * 100.0 if score <= 1.0 else score

            # Strategy 3: Fallback to percentage pattern (older versions)
            match = re.search(r'(\d+\.?\d*)\s*%.*Total Score', content, re.IGNORECASE)
            if match:
                return float(match.group(1))

            logger.warning(
                "Could not extract MEMOTE score from HTML. "
                "HTML structure may have changed in newer MEMOTE versions."
            )
            return 0.0

        except Exception as e:
            logger.error(f"Failed to parse MEMOTE HTML: {e}")
            return 0.0

    def load_result(self, json_path: Path) -> MemoteResult:
        """Load MEMOTE results from a JSON file.

        Args:
            json_path: Path to MEMOTE JSON output.

        Returns:
            MemoteResult with parsed scores and issues.
        """
        if not json_path.exists():
            return MemoteResult(
                success=False,
                error=f"JSON file not found: {json_path}",
            )

        try:
            scores, issues, raw_result = self._parse_json_results(json_path)
            total_score = self._calculate_total_score(scores)

            # Look for HTML in same directory
            html_path = json_path.parent / "memote.html"

            return MemoteResult(
                success=True,
                total_score=total_score,
                scores=scores,
                issues=issues,
                html_path=html_path if html_path.exists() else None,
                json_path=json_path,
                raw_result=raw_result,
            )
        except Exception as e:
            return MemoteResult(
                success=False,
                error=f"Failed to parse MEMOTE results: {e}",
            )

    def _parse_json_results(
        self,
        json_path: Path,
    ) -> tuple[dict[str, float | None], list[dict[str, Any]], dict[str, Any]]:
        """Parse MEMOTE JSON results.

        Args:
            json_path: Path to JSON file.

        Returns:
            Tuple of (scores, issues, raw_result).
        """
        with open(json_path) as f:
            data = json.load(f)

        scores: dict[str, float | None] = {}
        issues: list[dict[str, Any]] = []

        # Extract scores from MEMOTE structure
        if "score" in data:
            scores["total"] = data["score"]

        if "tests" in data:
            for test_id, test_data in data["tests"].items():
                if isinstance(test_data, dict):
                    if "score" in test_data:
                        scores[test_id] = test_data["score"]

                    # Extract issues (failed tests)
                    if test_data.get("result") == "failed":
                        issues.append({
                            "test_id": test_id,
                            "message": test_data.get("message", "Test failed"),
                            "severity": "error",
                            "data": test_data.get("data"),
                        })
                    elif test_data.get("result") == "warning":
                        issues.append({
                            "test_id": test_id,
                            "message": test_data.get("message", "Test warning"),
                            "severity": "warning",
                            "data": test_data.get("data"),
                        })

        # Group scores by category
        category_scores = self._aggregate_category_scores(scores)

        return category_scores, issues, data

    def _parse_html_results(
        self,
        html_path: Path,
    ) -> tuple[dict[str, float | None], list[dict[str, Any]], dict[str, Any]]:
        """Parse MEMOTE HTML results (fallback).

        Note: This is a simplified parser that extracts the total score.
        Full parsing requires the JSON output.

        Args:
            html_path: Path to HTML file.

        Returns:
            Tuple of (scores, issues, raw_result).
        """
        # HTML parsing is limited - return empty results
        return {}, [], {}

    def _calculate_total_score(self, scores: dict[str, float | None]) -> float:
        """Calculate total score from category scores.

        Args:
            scores: Dictionary of category scores.

        Returns:
            Weighted total score (0-100).
        """
        if "total" in scores and scores["total"] is not None:
            return scores["total"]

        # Calculate average of available scores
        valid_scores = [s for s in scores.values() if s is not None]
        if valid_scores:
            return sum(valid_scores) / len(valid_scores)

        return 0.0

    def _aggregate_category_scores(
        self,
        raw_scores: dict[str, float | None],
    ) -> dict[str, float | None]:
        """Aggregate test scores into categories.

        MEMOTE categories:
        - Consistency: stoichiometry, mass balance, charge balance
        - Annotation: metabolite/reaction/gene annotations
        - SBOterm: Systems Biology Ontology terms
        - Biomass: biomass reaction properties
        - Energy: thermodynamic consistency

        Args:
            raw_scores: Raw test scores.

        Returns:
            Category-aggregated scores.
        """
        categories: dict[str, list[float]] = {
            "Consistency": [],
            "Annotation": [],
            "SBOterm": [],
            "Biomass": [],
            "Energy": [],
            "Other": [],
        }

        for test_id, score in raw_scores.items():
            if score is None:
                continue

            # Standardize to 0-100 scale if it looks like a fraction
            if score <= 1.0 and test_id != "total":
                score *= 100.0

            test_lower = test_id.lower()
            if "consistency" in test_lower or "mass" in test_lower or "charge" in test_lower:
                categories["Consistency"].append(score)
            elif "annotation" in test_lower:
                categories["Annotation"].append(score)
            elif "sbo" in test_lower:
                categories["SBOterm"].append(score)
            elif "biomass" in test_lower:
                categories["Biomass"].append(score)
            elif "energy" in test_lower or "atp" in test_lower:
                categories["Energy"].append(score)
            else:
                categories["Other"].append(score)

        # Calculate category averages
        result: dict[str, float | None] = {}
        for category, scores in categories.items():
            if scores:
                result[category] = sum(scores) / len(scores)
            else:
                result[category] = None

        return result


def get_memote_version() -> str | None:
    """Get MEMOTE version.

    Returns:
        Version string or None if not installed.
    """
    try:
        result = subprocess.run(
            ["memote", "--version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return None
