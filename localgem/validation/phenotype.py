"""Phenotype prediction validation for GEM reconstructions.

This module implements the accepted validation approach for metabolic models:
testing growth/no-growth predictions against experimental data.

This is the PRIMARY validation metric for publication-grade assessment.

References:
- Machado D, et al. (2018). Fast automated reconstruction of genome-scale
  metabolic models for microbial species and communities. Nucleic Acids Res.
  (CarveMe phenotype validation)
- Zimmermann J, et al. (2021). gapseq: informed prediction of bacterial
  metabolic pathways and reconstruction of accurate metabolic models.
  Genome Biol. (gapseq phenotype benchmarking)
- Orth JD, et al. (2010). A comprehensive genome-scale reconstruction of
  Escherichia coli metabolism—2011. Mol Syst Biol.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cobra
from cobra import Model

from localgem.core.logging import get_logger

logger = get_logger(__name__)


# Carbon source exchange reactions (BiGG IDs)
# These are commonly used for phenotype validation
CARBON_SOURCES: dict[str, str] = {
    # Sugars
    "glucose": "EX_glc__D_e",
    "fructose": "EX_fru_e",
    "galactose": "EX_gal_e",
    "mannose": "EX_man_e",
    "xylose": "EX_xyl__D_e",
    "arabinose": "EX_arab__L_e",
    "ribose": "EX_rib__D_e",
    "sucrose": "EX_sucr_e",
    "maltose": "EX_malt_e",
    "lactose": "EX_lcts_e",
    "trehalose": "EX_tre_e",
    # Sugar alcohols
    "glycerol": "EX_glyc_e",
    "mannitol": "EX_mnl_e",
    "sorbitol": "EX_sbt__D_e",
    # Organic acids
    "acetate": "EX_ac_e",
    "pyruvate": "EX_pyr_e",
    "lactate": "EX_lac__D_e",
    "succinate": "EX_succ_e",
    "fumarate": "EX_fum_e",
    "malate": "EX_mal__L_e",
    "citrate": "EX_cit_e",
    # Amino acids
    "glutamate": "EX_glu__L_e",
    "glutamine": "EX_gln__L_e",
    "aspartate": "EX_asp__L_e",
    "alanine": "EX_ala__L_e",
    "serine": "EX_ser__L_e",
    "proline": "EX_pro__L_e",
    # Other
    "gluconate": "EX_glcn_e",
    "ethanol": "EX_etoh_e",
}


# Minimal medium base (M9-like)
# All exchange reactions should be closed except these
MINIMAL_MEDIUM_BASE: dict[str, float] = {
    "EX_o2_e": -20.0,  # Oxygen
    "EX_h2o_e": -1000.0,  # Water
    "EX_h_e": -1000.0,  # Protons
    "EX_nh4_e": -10.0,  # Ammonium
    "EX_pi_e": -10.0,  # Phosphate
    "EX_so4_e": -10.0,  # Sulfate
    "EX_k_e": -10.0,  # Potassium
    "EX_mg2_e": -10.0,  # Magnesium
    "EX_ca2_e": -1.0,  # Calcium
    "EX_fe2_e": -1.0,  # Iron
    "EX_fe3_e": -1.0,  # Iron(III)
    "EX_mn2_e": -1.0,  # Manganese
    "EX_zn2_e": -1.0,  # Zinc
    "EX_cu2_e": -1.0,  # Copper
    "EX_co2_e": -1000.0,  # CO2
    "EX_cl_e": -10.0,  # Chloride
    "EX_mobd_e": -0.1,  # Molybdate
    "EX_cobalt2_e": -0.1,  # Cobalt
    "EX_ni2_e": -0.1,  # Nickel
}


@dataclass
class PhenotypeResult:
    """Result of a single phenotype prediction test."""

    carbon_source: str
    exchange_reaction: str
    predicted_growth: bool
    objective_value: float
    experimental_growth: bool | None = None  # If ground truth available
    correct: bool | None = None  # If ground truth available


@dataclass
class PhenotypeValidationResult:
    """Results of phenotype validation for a model."""

    model_id: str
    organism: str
    validated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    # Overall metrics
    total_tests: int = 0
    growth_positive: int = 0
    growth_negative: int = 0

    # If ground truth available
    true_positives: int = 0
    true_negatives: int = 0
    false_positives: int = 0
    false_negatives: int = 0
    accuracy: float | None = None
    sensitivity: float | None = None  # True positive rate
    specificity: float | None = None  # True negative rate
    mcc: float | None = None  # Matthews correlation coefficient

    # Individual results
    predictions: list[PhenotypeResult] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        result = {
            "metadata": {
                "model_id": self.model_id,
                "organism": self.organism,
                "validated_at": self.validated_at,
            },
            "summary": {
                "total_tests": self.total_tests,
                "growth_positive": self.growth_positive,
                "growth_negative": self.growth_negative,
            },
            "predictions": [
                {
                    "carbon_source": p.carbon_source,
                    "exchange_reaction": p.exchange_reaction,
                    "predicted_growth": p.predicted_growth,
                    "objective_value": round(p.objective_value, 6),
                    "experimental_growth": p.experimental_growth,
                    "correct": p.correct,
                }
                for p in self.predictions
            ],
        }

        if self.accuracy is not None:
            result["performance"] = {
                "true_positives": self.true_positives,
                "true_negatives": self.true_negatives,
                "false_positives": self.false_positives,
                "false_negatives": self.false_negatives,
                "accuracy": round(self.accuracy, 4),
                "sensitivity": round(self.sensitivity, 4) if self.sensitivity else None,
                "specificity": round(self.specificity, 4) if self.specificity else None,
                "mcc": round(self.mcc, 4) if self.mcc else None,
            }

        return result

    def to_csv_row(self) -> dict[str, Any]:
        """Convert to flat row for CSV output."""
        return {
            "model_id": self.model_id,
            "total_tests": self.total_tests,
            "growth_positive": self.growth_positive,
            "growth_negative": self.growth_negative,
            "accuracy": self.accuracy,
            "sensitivity": self.sensitivity,
            "specificity": self.specificity,
            "mcc": self.mcc,
        }

    def save(self, path: Path) -> None:
        """Save result to JSON."""
        path.write_text(json.dumps(self.to_dict(), indent=2))


def predict_carbon_source_utilization(
    model: Model | Path,
    *,
    carbon_sources: list[str] | None = None,
    uptake_rate: float = -10.0,
    growth_threshold: float = 1e-6,
    organism: str = "",
    ground_truth: dict[str, bool] | None = None,
) -> PhenotypeValidationResult:
    """Predict model growth on different carbon sources.

    This is the standard phenotype validation approach used by CarveMe
    and gapseq for publication-grade model assessment.

    Args:
        model: COBRApy model or path to SBML file.
        carbon_sources: List of carbon source names to test.
                       Defaults to common sugars and organic acids.
        uptake_rate: Carbon source uptake rate (negative).
        growth_threshold: Minimum objective value for growth.
        organism: Organism name for reporting.
        ground_truth: Optional dict mapping carbon source -> expected growth.

    Returns:
        PhenotypeValidationResult with predictions and optional accuracy.
    """
    # Load model
    if isinstance(model, Path):
        m = cobra.io.read_sbml_model(str(model))
    else:
        m = model.copy()  # Work on a copy

    # Select carbon sources to test
    if carbon_sources is None:
        carbon_sources = list(CARBON_SOURCES.keys())

    # Initialize result
    result = PhenotypeValidationResult(
        model_id=m.id or "unknown",
        organism=organism,
    )

    # Get exchange reactions in model
    model_exchange_ids = {r.id for r in m.exchanges}

    # Set up minimal medium (close all carbon sources)
    with m:
        # Close all exchange reactions first
        for rxn in m.exchanges:
            rxn.lower_bound = 0.0

        # Open minimal medium base
        for ex_id, bound in MINIMAL_MEDIUM_BASE.items():
            if ex_id in model_exchange_ids:
                try:
                    m.reactions.get_by_id(ex_id).lower_bound = bound
                except KeyError:
                    pass

        # Test each carbon source
        for source_name in carbon_sources:
            ex_id = CARBON_SOURCES.get(source_name)
            if not ex_id:
                logger.warning(f"Unknown carbon source: {source_name}")
                continue

            if ex_id not in model_exchange_ids:
                logger.debug(f"Carbon source not in model: {source_name} ({ex_id})")
                continue

            # Open this carbon source
            with m:
                try:
                    m.reactions.get_by_id(ex_id).lower_bound = uptake_rate
                except KeyError:
                    continue

                # Run FBA
                try:
                    solution = m.optimize()
                    obj_value = (
                        solution.objective_value
                        if solution.status == "optimal"
                        else 0.0
                    )
                    predicted_growth = obj_value > growth_threshold
                except Exception:
                    obj_value = 0.0
                    predicted_growth = False

                # Check against ground truth if available
                experimental = None
                correct = None
                if ground_truth is not None and source_name in ground_truth:
                    experimental = ground_truth[source_name]
                    correct = predicted_growth == experimental

                    if predicted_growth and experimental:
                        result.true_positives += 1
                    elif not predicted_growth and not experimental:
                        result.true_negatives += 1
                    elif predicted_growth and not experimental:
                        result.false_positives += 1
                    else:
                        result.false_negatives += 1

                # Record result
                prediction = PhenotypeResult(
                    carbon_source=source_name,
                    exchange_reaction=ex_id,
                    predicted_growth=predicted_growth,
                    objective_value=obj_value,
                    experimental_growth=experimental,
                    correct=correct,
                )
                result.predictions.append(prediction)

                if predicted_growth:
                    result.growth_positive += 1
                else:
                    result.growth_negative += 1

    result.total_tests = len(result.predictions)

    # Compute performance metrics if ground truth available
    if ground_truth is not None:
        total_with_truth = (
            result.true_positives
            + result.true_negatives
            + result.false_positives
            + result.false_negatives
        )
        if total_with_truth > 0:
            result.accuracy = (
                result.true_positives + result.true_negatives
            ) / total_with_truth

            # Sensitivity (true positive rate)
            if result.true_positives + result.false_negatives > 0:
                result.sensitivity = result.true_positives / (
                    result.true_positives + result.false_negatives
                )

            # Specificity (true negative rate)
            if result.true_negatives + result.false_positives > 0:
                result.specificity = result.true_negatives / (
                    result.true_negatives + result.false_positives
                )

            # Matthews correlation coefficient
            tp, tn = result.true_positives, result.true_negatives
            fp, fn = result.false_positives, result.false_negatives
            denom = (
                (tp + fp) * (tp + fn) * (tn + fp) * (tn + fn)
            ) ** 0.5
            if denom > 0:
                result.mcc = (tp * tn - fp * fn) / denom

    return result


def generate_phenotype_report(
    results: list[PhenotypeValidationResult],
    output_path: Path,
) -> None:
    """Generate a markdown report for phenotype validation.

    Args:
        results: List of phenotype validation results.
        output_path: Path to save the report.
    """
    lines = [
        "# Phenotype Validation Report",
        "",
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        "",
        "## Summary",
        "",
        "This report shows carbon source utilization predictions, which is the",
        "accepted validation approach for genome-scale metabolic models.",
        "",
        "| Model | Organism | Tests | Growth+ | Growth- | Accuracy | MCC |",
        "|-------|----------|-------|---------|---------|----------|-----|",
    ]

    for r in results:
        acc = f"{r.accuracy:.1%}" if r.accuracy is not None else "N/A"
        mcc = f"{r.mcc:.3f}" if r.mcc is not None else "N/A"
        lines.append(
            f"| {r.model_id} | {r.organism} | {r.total_tests} | "
            f"{r.growth_positive} | {r.growth_negative} | {acc} | {mcc} |"
        )

    lines.extend([
        "",
        "## Carbon Source Predictions",
        "",
    ])

    for r in results:
        lines.extend([
            f"### {r.model_id}",
            "",
            "| Carbon Source | Exchange | Predicted | Objective | Correct |",
            "|---------------|----------|-----------|-----------|---------|",
        ])

        for p in r.predictions:
            growth = "+" if p.predicted_growth else "-"
            correct = (
                "Yes" if p.correct is True
                else ("No" if p.correct is False else "N/A")
            )
            lines.append(
                f"| {p.carbon_source} | {p.exchange_reaction} | {growth} | "
                f"{p.objective_value:.4f} | {correct} |"
            )

        lines.append("")

    output_path.write_text("\n".join(lines))
    logger.info(f"Phenotype report saved to {output_path}")
