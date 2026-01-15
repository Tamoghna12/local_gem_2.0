"""gapseq pipeline adapter."""

from __future__ import annotations

import os
import shutil
import time
from pathlib import Path
from typing import Any

import cobra

from localgem.core.constants import REPRODUCIBILITY, TIMEOUTS
from localgem.core.logging import get_logger
from localgem.core.subprocess_utils import (
    CommandExecutionError,
    CommandTimeoutError,
    get_command_version,
    run_command,
)
from localgem.pipelines.base import PipelineAdapter, PipelineResult
from localgem.pipelines.canonicalize import canonicalize_model

logger = get_logger(__name__)


def find_gapseq_executable() -> str | None:
    """Find the gapseq executable path.

    Checks:
    1. PATH
    2. Common Conda environments (gapseq, gapseq_env)
    3. LOCALGEM_GAPSEQ_PATH environment variable
    """
    # 1. Check PATH
    if shutil.which("gapseq"):
        return "gapseq"

    # 2. Check environment variable
    env_path = os.environ.get("LOCALGEM_GAPSEQ_PATH")
    if env_path and Path(env_path).exists():
        return env_path

    # 3. Check common Conda locations
    # Assuming standard miniconda/anaconda install layout
    home = Path.home()
    conda_base_paths = [
        home / "miniconda3",
        home / "anaconda3",
        home / "opt" / "miniconda3",
        home / "opt" / "anaconda3",
        Path("/opt/anaconda"),
        Path("/opt/miniconda"),
    ]

    for base in conda_base_paths:
        for env_name in ["gapseq", "gapseq_env"]:
            candidate = base / "envs" / env_name / "bin" / "gapseq"
            if candidate.exists():
                return str(candidate)

    return None


class Gapseq(PipelineAdapter):
    """Adapter for the gapseq metabolic model reconstruction tool.

    gapseq uses a bottom-up approach based on pathway prediction and
    reaction sequence homology to build genome-scale metabolic models.

    Reference:
        Zimmermann et al. (2021). gapseq: informed prediction of bacterial
        metabolic pathways and reconstruction of accurate metabolic models.
        Genome Biology. https://doi.org/10.1186/s13059-021-02295-1
    """

    @property
    def name(self) -> str:
        return "gapseq"

    def run(
        self,
        fasta: Path,
        output_dir: Path,
        *,
        media: str | None = None,
        threads: int = 1,
        gram: str | None = None,
        taxonomy: str | None = None,
        biomass: str | None = None,
        reproducible: bool = True,
        **kwargs: Any,
    ) -> PipelineResult:
        """Run gapseq reconstruction.

        gapseq runs in multiple steps:
        1. Find reactions (gapseq find)
        2. Find transporters (gapseq find -t)
        3. Draft model (gapseq draft)
        4. Gap-fill (gapseq fill)

        Args:
            fasta: Path to genome FASTA (.fna).
            output_dir: Directory for output files.
            media: Growth medium for gap-filling.
            threads: Number of threads.
            gram: Gram staining (positive/negative).
            taxonomy: Taxonomy string.
            biomass: Biomass type (auto/bac/archaea).
            **kwargs: Additional options.

        Returns:
            PipelineResult with model path or error.
        """
        # Validate input
        errors = self.validate_input(fasta)
        if errors:
            return PipelineResult(success=False, error="; ".join(errors))

        # Check availability
        gapseq_exe = find_gapseq_executable()
        if not gapseq_exe:
            return PipelineResult(
                success=False,
                error="gapseq is not installed or not in PATH"
            )

        self.prepare_output_dir(output_dir)

        # Determine file prefix for gapseq outputs
        prefix = fasta.stem
        start_time = time.time()

        try:
            # Step 1: Find reactions
            logger.info("Running gapseq find (reactions)...")
            find_cmd = [
                gapseq_exe, "find",
                "-p", "all",
                "-t", str(threads),
                "-b", str(REPRODUCIBILITY.BLAST_BIT_SCORE),
                str(fasta),
            ]

            result = run_command(
                find_cmd,
                cwd=output_dir,
                timeout=TIMEOUTS.GAPSEQ_FIND,
            )

            if not result.success:
                return PipelineResult(
                    success=False,
                    error=f"gapseq find failed: {result.stderr}",
                    stdout=result.stdout,
                    stderr=result.stderr,
                    return_code=result.returncode,
                )

            # Step 2: Find transporters
            logger.info("Running gapseq find-transport...")
            transport_cmd = [
                gapseq_exe, "find-transport",
                "-b", str(REPRODUCIBILITY.BLAST_BIT_SCORE),
                str(fasta),
            ]

            result = run_command(
                transport_cmd,
                cwd=output_dir,
                timeout=TIMEOUTS.GAPSEQ_TRANSPORT,
            )

            if not result.success:
                logger.warning(f"gapseq find-transport warning: {result.stderr}")
                # Continue anyway - transporters are optional

            # Step 3: Draft model
            logger.info("Running gapseq draft...")

            # Find the reaction file from step 1
            rxn_file = output_dir / f"{prefix}-all-Reactions.tbl"
            if not rxn_file.exists():
                # Try alternate naming
                rxn_files = list(output_dir.glob("*-Reactions.tbl"))
                if rxn_files:
                    rxn_file = rxn_files[0]
                else:
                    return PipelineResult(
                        success=False,
                        error="No reaction file found from gapseq find",
                    )

            # Find transporter file
            trans_file = output_dir / f"{prefix}-Transporter.tbl"
            if not trans_file.exists():
                trans_files = list(output_dir.glob("*-Transporter.tbl"))
                if trans_files:
                    trans_file = trans_files[0]
                else:
                    trans_file = None

            draft_cmd = [
                gapseq_exe, "draft",
                "-r", str(rxn_file),
                "-c", str(fasta),
                "-u", str(REPRODUCIBILITY.BLAST_BIT_SCORE),
            ]

            if trans_file and trans_file.exists():
                draft_cmd.extend(["-t", str(trans_file)])

            # Add biomass type if specified
            if biomass:
                draft_cmd.extend(["-b", biomass])
            elif gram:
                # Infer biomass from gram staining
                if gram.lower() == "positive":
                    draft_cmd.extend(["-b", "grampos"])
                elif gram.lower() == "negative":
                    draft_cmd.extend(["-b", "gramneg"])

            result = run_command(
                draft_cmd,
                cwd=output_dir,
                timeout=TIMEOUTS.GAPSEQ_DRAFT,
            )

            if not result.success:
                return PipelineResult(
                    success=False,
                    error=f"gapseq draft failed: {result.stderr}",
                    stdout=result.stdout,
                    stderr=result.stderr,
                    return_code=result.returncode,
                )

            # Find the draft model
            draft_model = output_dir / f"{prefix}-draft.xml"
            if not draft_model.exists():
                draft_models = list(output_dir.glob("*-draft.xml"))
                if draft_models:
                    draft_model = draft_models[0]
                else:
                    return PipelineResult(
                        success=False,
                        error="No draft model found from gapseq draft",
                    )

            # Step 4: Gap-fill
            logger.info("Running gapseq fill...")
            fill_cmd = [
                gapseq_exe, "fill",
                "-m", str(draft_model),
                "-c", str(fasta),
            ]

            if media:
                fill_cmd.extend(["-n", media])

            result = run_command(
                fill_cmd,
                cwd=output_dir,
                timeout=TIMEOUTS.GAPSEQ_FILL,
            )

            if not result.success:
                logger.warning(f"gapseq fill warning: {result.stderr}")
                # Use draft model if fill fails

            # Find the final model
            final_model = output_dir / f"{prefix}.xml"
            if not final_model.exists():
                # Try to find any filled model
                filled_models = list(output_dir.glob("*-filled.xml"))
                if filled_models:
                    final_model = filled_models[0]
                elif draft_model.exists():
                    # Use draft as fallback
                    final_model = draft_model
                else:
                    return PipelineResult(
                        success=False,
                        error="No model file found after gapseq pipeline",
                    )

            # Rename to standard name
            model_path = output_dir / "model.xml"
            if final_model != model_path:
                shutil.copy(final_model, model_path)

            duration = time.time() - start_time
            logger.info(f"gapseq completed in {duration:.1f}s")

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
                duration_seconds=duration,
                metadata={
                    "media": media,
                    "biomass": biomass,
                    "draft_model": str(draft_model),
                    "reproducible": reproducible,
                },
            )

        except CommandTimeoutError:
            return PipelineResult(
                success=False,
                error="gapseq timed out",
                duration_seconds=time.time() - start_time,
            )
        except CommandExecutionError as e:
            logger.error(f"gapseq command error: {e}")
            return PipelineResult(
                success=False,
                error=str(e),
                stdout=e.stdout,
                stderr=e.stderr,
            )
        except Exception as e:
            logger.exception("gapseq unexpected error")
            return PipelineResult(
                success=False,
                error=str(e),
            )

    def get_version(self) -> str:
        """Get gapseq version."""
        exe = find_gapseq_executable() or "gapseq"
        return get_command_version([exe, "--version"])

    def get_db_requirements(self) -> list[str]:
        """Get required databases."""
        return ["gapseq_reactions", "gapseq_pathways"]

    def is_available(self) -> bool:
        """Check if gapseq is installed."""
        return find_gapseq_executable() is not None


def check_gapseq_installation() -> dict[str, Any]:
    """Check gapseq installation status.

    Returns:
        Dictionary with installation details.
    """
    adapter = Gapseq()
    return {
        "available": adapter.is_available(),
        "version": adapter.get_version() if adapter.is_available() else None,
        "command": find_gapseq_executable(),
        "databases_required": adapter.get_db_requirements(),
    }
