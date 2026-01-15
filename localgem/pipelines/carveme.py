"""CarveMe pipeline adapter."""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any

import cobra

from localgem.core.constants import REPRODUCIBILITY
from localgem.core.logging import get_logger
from localgem.core.subprocess_utils import (
    CommandExecutionError,
    CommandTimeoutError,
    check_command_available,
    get_command_version,
    run_command,
)
from localgem.pipelines.base import PipelineAdapter, PipelineResult
from localgem.pipelines.canonicalize import canonicalize_model

logger = get_logger(__name__)


class CarveMe(PipelineAdapter):
    """Adapter for the CarveMe metabolic model reconstruction tool.

    CarveMe uses a top-down approach based on a universal model and
    reaction scoring to build genome-scale metabolic models.

    Reference:
        Machado et al. (2018). Fast automated reconstruction of genome-scale
        metabolic models for microbial species and communities.
        Nucleic Acids Research. https://doi.org/10.1093/nar/gky537
    """

    @property
    def name(self) -> str:
        return "carveme"

    def run(
        self,
        fasta: Path,
        output_dir: Path,
        *,
        media: str | None = None,
        threads: int = 1,
        gram: str | None = None,
        taxonomy: str | None = None,
        universe: str | None = None,
        gapfill: bool = True,
        reproducible: bool = True,
        **kwargs: Any,
    ) -> PipelineResult:
        """Run CarveMe reconstruction.

        Args:
            fasta: Path to protein FASTA (.faa) or genome FASTA (.fna).
            output_dir: Directory for output files.
            media: Growth medium for gap-filling (e.g., 'M9', 'LB').
            threads: Number of threads for DIAMOND alignment.
            gram: Gram staining (positive/negative) - affects biomass.
            taxonomy: Not used by CarveMe directly.
            universe: Universe model to use (default: bacteria).
            gapfill: Whether to perform gap-filling.
            reproducible: If True, use single thread for deterministic DIAMOND
                alignment. This is slower but guarantees identical outputs.
            **kwargs: Additional options passed to carve command.

        Returns:
            PipelineResult with model path or error.

        Note:
            CarveMe's DIAMOND alignment step has inherent non-determinism when
            using multiple threads. Two runs with identical inputs may produce
            models with ~85% reaction overlap but identical FBA objective values.
            Set reproducible=True to force single-threaded execution for
            bit-identical outputs (significantly slower).
        """
        # Validate input
        errors = self.validate_input(fasta)
        if errors:
            return PipelineResult(success=False, error="; ".join(errors))

        # Check availability
        if not self.is_available():
            return PipelineResult(
                success=False,
                error="CarveMe is not installed or not in PATH"
            )

        self.prepare_output_dir(output_dir)

        # Determine output path
        model_path = output_dir / "model.xml"

        # Detect if input is DNA or protein
        is_dna = self._is_nucleotide_fasta(fasta)

        # Build command
        cmd = [
            "carve",
            str(fasta),
            "-o", str(model_path),
        ]

        # Add --dna flag for nucleotide FASTA
        if is_dna:
            cmd.append("--dna")
            logger.info("Detected nucleotide FASTA, using --dna flag")

        # Add media if specified
        if media:
            cmd.extend(["-g", media])
        elif gapfill:
            # Default to M9 minimal if gap-filling but no media specified
            cmd.extend(["-g", "M9"])

        # Add universe/solver options
        # Note: CarveMe uses 'bacteria' universe by default which works for both
        # gram-positive and gram-negative organisms. The gram parameter is stored
        # in the manifest for documentation but doesn't affect CarveMe directly.
        if universe:
            cmd.extend(["-u", universe])

        # Log gram status for reference (doesn't affect CarveMe command)
        if gram:
            logger.info(f"Organism gram status: {gram} (recorded in manifest)")

        # Threading for DIAMOND - use single thread for reproducibility
        if reproducible:
            actual_threads = REPRODUCIBILITY.REPRODUCIBLE_THREADS
            # Note: --seed is omitted as it is not supported by all DIAMOND versions
            # and single-threading is the primary requirement for determinism.
            diamond_args = f"--threads {actual_threads}"
            logger.info(
                "Using reproducible mode: single-threaded DIAMOND"
            )
        else:
            actual_threads = threads
            diamond_args = f"--threads {actual_threads}"
        cmd.extend(["--diamond-args", diamond_args])

        # Run CarveMe
        start_time = time.time()
        logger.info(f"Running CarveMe: {' '.join(cmd)}")

        # Set environment variables for reproducibility if requested
        run_env = {}
        if reproducible:
            run_env["PYTHONHASHSEED"] = "42"
            logger.info("Setting PYTHONHASHSEED=42 for determinism")

        try:
            result = run_command(
                cmd,
                timeout=3600,  # 1 hour timeout
                env=run_env if run_env else None,
            )

            duration = time.time() - start_time

            if result.success and model_path.exists():
                logger.info(f"CarveMe completed in {duration:.1f}s")

                # Canonicalize model for reproducible content hashing
                if reproducible:
                    try:
                        model = cobra.io.read_sbml_model(str(model_path))
                        canon_result = canonicalize_model(model, verbose=False)
                        if canon_result.changes_made > 0:
                            logger.info(
                                f"Canonicalized {canon_result.changes_made} GPR rules "
                                "for reproducibility"
                            )
                            cobra.io.write_sbml_model(model, str(model_path))
                    except Exception as e:
                        logger.warning(f"Canonicalization failed: {e}")

                return PipelineResult(
                    success=True,
                    model_path=model_path,
                    stdout=result.stdout,
                    stderr=result.stderr,
                    return_code=result.returncode,
                    duration_seconds=duration,
                    metadata={
                        "media": media,
                        "gapfill": gapfill,
                        "universe": universe or "bacteria",
                        "reproducible": reproducible,
                    },
                )
            else:
                error_msg = result.stderr or f"CarveMe failed with code {result.returncode}"
                logger.error(f"CarveMe failed: {error_msg}")
                return PipelineResult(
                    success=False,
                    error=error_msg,
                    stdout=result.stdout,
                    stderr=result.stderr,
                    return_code=result.returncode,
                    duration_seconds=duration,
                )

        except CommandTimeoutError:
            return PipelineResult(
                success=False,
                error="CarveMe timed out after 1 hour",
                duration_seconds=3600,
            )
        except CommandExecutionError as e:
            logger.error(f"CarveMe command error: {e}")
            return PipelineResult(
                success=False,
                error=str(e),
                stdout=e.stdout,
                stderr=e.stderr,
            )
        except Exception as e:
            logger.exception("CarveMe unexpected error")
            return PipelineResult(
                success=False,
                error=str(e),
            )

    def get_version(self) -> str:
        """Get CarveMe version."""
        return get_command_version(["carve", "--version"])

    def get_db_requirements(self) -> list[str]:
        """Get required databases."""
        return ["carveme_universal", "carveme_bigg_gprs"]

    def is_available(self) -> bool:
        """Check if CarveMe is installed."""
        return check_command_available("carve")

    def _is_nucleotide_fasta(self, fasta: Path) -> bool:
        """Detect if FASTA file contains nucleotide or protein sequences.

        Uses file extension and sequence content analysis.

        Args:
            fasta: Path to FASTA file.

        Returns:
            True if nucleotide (DNA/RNA), False if protein.
        """
        # Check extension first
        ext = fasta.suffix.lower()
        if ext in (".fna", ".fasta", ".fa", ".ffn", ".frn"):
            # Commonly nucleotide extensions
            # But .fasta and .fa can be either, so we verify
            if ext == ".fna" or ext == ".ffn" or ext == ".frn":
                return True
        elif ext == ".faa":
            # Protein FASTA
            return False

        # Analyze sequence content
        dna_chars = set("ATCGNatcgn")
        protein_chars = set("ACDEFGHIKLMNPQRSTVWYacdefghiklmnpqrstvwy*")

        try:
            with open(fasta) as f:
                sample_seq = ""
                for line in f:
                    if line.startswith(">"):
                        continue
                    sample_seq += line.strip()
                    if len(sample_seq) >= 1000:
                        break

            if not sample_seq:
                return True  # Default to DNA

            # Count non-ATCGN characters
            non_dna = sum(1 for c in sample_seq if c.upper() not in "ATCGN")
            non_dna_ratio = non_dna / len(sample_seq) if sample_seq else 0

            # If >5% non-DNA characters, likely protein
            return non_dna_ratio < 0.05

        except Exception:
            # Default to checking extension only
            return ext in (".fna", ".fa", ".fasta")


def check_carveme_installation() -> dict[str, Any]:
    """Check CarveMe installation status.

    Returns:
        Dictionary with installation details.
    """
    adapter = CarveMe()
    return {
        "available": adapter.is_available(),
        "version": adapter.get_version() if adapter.is_available() else None,
        "command": shutil.which("carve"),
        "databases_required": adapter.get_db_requirements(),
    }
